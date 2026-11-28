"""Paper server process control + TPS/MSPT sampling via spark (bundled with Paper 1.21+).

Commands go to the server console over stdin (no RCON port is opened). Console output is mirrored to a log file
and parsed for: readiness ("Done (…)!"), save completion, and `spark tps` / `tps` / `mspt` results.
"""
from __future__ import annotations

import csv
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from benchlib import strip_ansi

try:
    from relpaths import scrub_text   # the console log shows the home folder as ~ (listeners get the raw line)
except ImportError:  # noqa: SIM105
    def scrub_text(s: str) -> str:
        return s

DONE_RE = re.compile(r'Done \(\d+[.,]\d+s\)! For help, type "help"')
SAVED_RE = re.compile(r"Saved the game|Saving chunks for level .* all chunks are saved", re.I)
NUM_RE = re.compile(r"\*?(\d+(?:\.\d+)?)")
TPS_FIELDS = ["t_wall", "source", "tps_5s", "tps_10s", "tps_1m", "mspt_min_10s", "mspt_med_10s", "mspt_p95_10s", "mspt_max_10s", "mspt_avg_5s"]


def _payload(line: str) -> str:
    """Text after the log prefix and the spark tag, e.g. '[12:00:00 INFO]: [⚡]  20.0, 20.0' -> '  20.0, 20.0'."""
    return line.rsplit("]", 1)[-1] if "]" in line else line


class PaperServer:
    def __init__(self, workdir: Path, java_bin: str, jar: str, xms: str, xmx: str, console_log: Path,
                 extra_jvm: list[str] | None = None):
        self.workdir = Path(workdir)
        self.cmd = [java_bin, f"-Xms{xms}", f"-Xmx{xmx}", *(extra_jvm or []), "-jar", jar, "--nogui"]
        self.console_log = Path(console_log)
        self.proc: subprocess.Popen | None = None
        self.ready = threading.Event()
        self.saved = threading.Event()
        self.recent = deque(maxlen=500)
        self._listeners: list = []
        self._reader: threading.Thread | None = None

    # ---- lifecycle -------------------------------------------------------------------------------------------
    def start(self) -> None:
        self.console_log.parent.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(self.cmd, cwd=self.workdir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        assert self.proc and self.proc.stdout
        with open(self.console_log, "a", encoding="utf-8") as log:
            for raw in self.proc.stdout:
                line = strip_ansi(raw.rstrip("\n"))
                log.write(f"{time.time():.3f} {scrub_text(line)}\n")
                log.flush()
                self.recent.append(line)
                if DONE_RE.search(line):
                    self.ready.set()
                if SAVED_RE.search(line):
                    self.saved.set()
                for fn in list(self._listeners):
                    try:
                        fn(line)
                    except Exception:  # noqa: BLE001
                        pass

    def add_listener(self, fn) -> None:
        self._listeners.append(fn)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def wait_ready(self, timeout: float) -> bool:
        t_end = time.time() + timeout
        while time.time() < t_end:
            if self.ready.wait(1.0):
                return True
            if not self.alive():
                return False
        return False

    def command(self, cmd: str) -> None:
        if not self.alive():
            return
        try:
            assert self.proc and self.proc.stdin
            self.proc.stdin.write(cmd.strip() + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def save_and_stop(self, timeout: float = 120) -> int | None:
        """save-all flush -> wait for 'Saved the game' -> stop -> wait for exit. Escalates only if it hangs."""
        if not self.alive():
            return self.proc.returncode if self.proc else None
        self.saved.clear()
        self.command("save-all flush")
        self.saved.wait(min(60, timeout))
        self.command("stop")
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            print("[paper] stop timed out, sending SIGTERM (world may be missing the last few seconds)")
            self.proc.terminate()
            try:
                return self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                return self.proc.wait()


class TpsSampler(threading.Thread):
    """Every `interval` s sends `spark tps`; falls back to Paper's `tps` + `mspt` if spark output never parses."""

    def __init__(self, server: PaperServer, out_csv: Path, interval: float = 5.0):
        super().__init__(daemon=True)
        self.server = server
        self.out_csv = Path(out_csv)
        self.interval = interval
        self._halt = threading.Event()
        self._expect: str | None = None   # which multi-line block we are inside
        self._row: dict = {}
        self._rows_written = 0
        self.mode = "spark"
        self._lock = threading.Lock()
        self._f = None
        self._w = None
        server.add_listener(self._on_line)

    def _emit(self, row: dict) -> None:
        with self._lock:
            if self._w is None:
                return
            row = {"t_wall": round(time.time(), 3), "source": self.mode, **row}
            self._w.writerow({k: row.get(k) for k in TPS_FIELDS})
            self._f.flush()
            self._rows_written += 1

    def _on_line(self, line: str) -> None:
        p = _payload(line)
        # ---- spark: header lines, numbers on the following line
        if "TPS from last 5s" in line:
            self._expect, self._row = "spark_tps", {}
            return
        if "Tick durations" in line and "from last" in line:
            self._expect = "spark_mspt"
            return
        if self._expect == "spark_tps":
            nums = [float(x) for x in NUM_RE.findall(p)]
            if len(nums) >= 3:
                self._row.update(tps_5s=nums[0], tps_10s=nums[1], tps_1m=nums[2])
                self._expect = None
            return
        if self._expect == "spark_mspt":
            first = p.split(";")[0]
            nums = [float(x) for x in NUM_RE.findall(first)]
            if len(nums) >= 4:
                self._row.update(mspt_min_10s=nums[0], mspt_med_10s=nums[1], mspt_p95_10s=nums[2], mspt_max_10s=nums[3])
                self._emit(self._row)
                self._row = {}
                self._expect = None
            return
        # ---- Paper fallback: "TPS from last 1m, 5m, 15m: 20.0, 20.0, 20.0"
        if self.mode == "paper" and "TPS from last 1m" in line and ":" in p:
            nums = [float(x) for x in NUM_RE.findall(p.split(":", 1)[-1])]
            if nums:
                self._row = {"tps_1m": nums[0]}
            return
        if self.mode == "paper" and "Server tick times" in line:
            self._expect = "paper_mspt"
            return
        if self._expect == "paper_mspt":
            nums = [float(x) for x in NUM_RE.findall(p)]
            if len(nums) >= 3:  # avg/min/max for 5s first
                self._row.update(mspt_avg_5s=nums[0], mspt_min_10s=None)
                self._emit(self._row)
                self._row = {}
                self._expect = None

    def run(self) -> None:
        new = not self.out_csv.exists()
        self._f = open(self.out_csv, "a", newline="")
        self._w = csv.DictWriter(self._f, fieldnames=TPS_FIELDS)
        if new:
            self._w.writeheader()
        polls = 0
        while not self._halt.is_set():
            if self.mode == "spark":
                self.server.command("spark tps")
            else:
                self.server.command("tps")
                self.server.command("mspt")
            polls += 1
            if self.mode == "spark" and polls >= 4 and self._rows_written == 0:
                print("[tps] no parsable spark output after 4 polls; falling back to Paper's tps/mspt")
                self.mode = "paper"
            self._halt.wait(self.interval)
        with self._lock:
            self._w = None
            self._f.close()

    def stop(self) -> None:
        self._halt.set()
