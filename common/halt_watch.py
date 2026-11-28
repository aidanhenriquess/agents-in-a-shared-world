"""Game clock and error detectors for a world run (stage_w/run_world.py), pure enough to unit-test with a fake clock.

STUDY_DESIGN.md section 7: any crash or error stops the world (and the campaign); the world is excluded. The runner
feeds this module what it sees and asks it every poll whether something tripped. Nothing here starts or stops a
process.

- TimeProbe: asks Paper's console `time query day`, `time query daytime`, `time query gametime`, one at a time (the
  next query only after the reply to the previous one, so a reply can never be credited to the wrong query), every
  `poll_s` seconds. absolute day time = day x 24000 + daytime. The last reply time and the game time feed the freeze
  and TPS detectors; the day time feeds the game-day stop.
- JsonlTail: the new complete lines of a set of growing JSONL files (agent logs, the recorder's events.jsonl), with a
  byte filter, so a 50-day run is never read from the start again.
- HaltWatch: one verdict per detector (ok | tripped | not_checked | exempt), the first trip, thresholds from the
  campaign file's `halt` block (DEFAULTS below).

Detectors (name: what trips it):
  paper_exit         the Paper process is gone
  paper_freeze       no reply to a time query, or no game-time progress, for freeze_s (60 s)
  low_tps            ticks per second below tps_min (15) over every probe interval for tps_low_s (5 min)
  mindcraft_exit     the Mindcraft main process exited
  agent_exit         an agent process exited or was restarted (mindcraft_main.jsonl agent_process_exit /
                     agent_process_restart), unless the agent's clean_kill reason starts with one of
                     agent_exit_exempt (default none: every exit trips)
  agent_quit         an agent left the server (recorder quit record) with no exempt exit of that agent within 30 s
  recorder_write_error  [McRec] WRITE_ERROR
  recorder_dropped   a recorder stats record (or the final counters) with dropped > 0
  llm_failing        one agent's model calls all failed (not aborted) for llm_fail_s (5 min), at least
                     llm_fail_min_calls of them, with no successful call in between
  api_credit         a failed model call whose error mentions the credit balance
  power              the battery below battery_min_pct (10%) while not on AC power (pmset -g batt; checked every
                     power_every_s). Running on battery is NOT an error (QUESTIONS.md Q71, 2026-11-28): the verdict
                     stays ok and the time on battery and the lowest charge are recorded (counts on_battery_checks,
                     battery_min_seen_pct)
  slept              the poll loop's wall clock jumped by more than wall_jump_s (the Mac slept or the process stalled)
  disk               free disk below min_free_gb (checked every disk_every_s)
Not errors (no detector): deaths, failed commands, stuck reports, watchdog-stopped actions, a single failed call
that is retried.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

TICKS_PER_DAY = 24000
TIME_REPLY_RE = re.compile(r"\]: The time is (-?\d+)\s*$")
QUERIES = ("day", "daytime", "gametime")

DEFAULTS = {
    "freeze_s": 60.0,
    "tps_min": 15.0,
    "tps_low_s": 300.0,
    "llm_fail_s": 300.0,
    "llm_fail_min_calls": 2,
    "wall_jump_s": 60.0,
    "power_every_s": 60.0,
    "battery_min_pct": 10.0,
    "disk_every_s": 60.0,
    "min_free_gb": 5.0,
    "quit_grace_s": 30.0,
    "agent_exit_exempt": [],
}
DETECTORS = ("paper_exit", "paper_freeze", "low_tps", "mindcraft_exit", "agent_exit", "agent_quit",
             "recorder_write_error", "recorder_dropped", "llm_failing", "api_credit", "power", "slept", "disk")
CREDIT_RE = re.compile(r"credit balance", re.I)


def config(over: dict | None) -> dict:
    """DEFAULTS with the known keys of `over` (unknown keys are ignored here; the campaign validator refuses them)."""
    c = json.loads(json.dumps(DEFAULTS))
    for k, v in (over or {}).items():
        if k in c:
            c[k] = list(v) if isinstance(c[k], list) else v
    return c


def parse_time_reply(line: str) -> int | None:
    m = TIME_REPLY_RE.search(line or "")
    return int(m.group(1)) if m else None


def abs_day_time(day: int, daytime: int) -> int:
    return int(day) * TICKS_PER_DAY + int(daytime)


def game_days_reached(start_abs: int | None, now_abs: int | None, n_days: float) -> bool:
    if start_abs is None or now_abs is None:
        return False
    return now_abs - start_abs >= n_days * TICKS_PER_DAY


# --------------------------------------------------------------------------------------------- the console clock
class TimeProbe:
    """Paper's clock over the console. `send(cmd)` writes a console command; feed every console line to on_line()."""

    def __init__(self, send, poll_s: float = 10.0, clock=time.time):
        self.send = send
        self.poll_s = float(poll_s)
        self.clock = clock
        self._cv = threading.Condition()
        self._pending: str | None = None
        self._reply: int | None = None
        self.last_reply_wall: float | None = None
        self.started_wall: float | None = None
        self.samples: list[dict] = []     # every complete probe: {wall, day, daytime, gametime, abs}
        self.stray = 0                    # "The time is" lines that arrived with no query outstanding
        self.queries = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def on_line(self, line: str) -> None:
        v = parse_time_reply(line)
        if v is None:
            return
        with self._cv:
            if self._pending is None:
                self.stray += 1
                return
            self._reply = v
            self._pending = None
            self.last_reply_wall = self.clock()
            self._cv.notify_all()

    def _ask(self, q: str, timeout: float | None) -> int | None:
        with self._cv:
            self._pending, self._reply = q, None
        self.queries += 1
        self.send(f"time query {q}")
        t_end = None if timeout is None else time.monotonic() + timeout
        with self._cv:
            while self._pending is not None:
                if self._stop.is_set() or (t_end is not None and time.monotonic() >= t_end):
                    return None
                self._cv.wait(0.5)
            return self._reply

    def probe(self, timeout: float | None = None) -> dict | None:
        """One sample (the three queries in turn). None if stopped or a reply did not come within `timeout` (then the
        probe must not be used again: a late reply could be credited to the next query)."""
        vals = {}
        for q in QUERIES:
            v = self._ask(q, timeout)
            if v is None:
                return None
            vals[q] = v
        s = {"wall": self.clock(), "day": vals["day"], "daytime": vals["daytime"], "gametime": vals["gametime"],
             "abs": abs_day_time(vals["day"], vals["daytime"])}
        self.samples.append(s)
        if len(self.samples) > 2000:   # keep the head (start) and a long tail
            del self.samples[1:1000]
        return s

    def latest(self) -> dict | None:
        return self.samples[-1] if self.samples else None

    def start(self) -> None:
        self.started_wall = self.clock()
        self._thread = threading.Thread(target=self._run, daemon=True, name="time-probe")
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            self.probe(None)   # waits as long as Paper takes; the freeze detector watches last_reply_wall
            self._stop.wait(self.poll_s)

    def stop(self) -> None:
        self._stop.set()
        with self._cv:
            self._cv.notify_all()
        if self._thread:
            self._thread.join(timeout=5)


# --------------------------------------------------------------------------------------------- growing JSONL files
class JsonlTail:
    """New complete lines of the files matching `pattern` under `folder` (or one file), parsed when `needles` (bytes)
    appear in the line. A file that shrank is read again from the start."""

    def __init__(self, folder: Path, pattern: str = "*.jsonl", needles: tuple[bytes, ...] = ()):
        self.folder = Path(folder)
        self.pattern = pattern
        self.needles = tuple(needles)
        self._off: dict[str, int] = {}
        self._part: dict[str, bytes] = {}
        self.bad_lines = 0

    def _files(self) -> list[Path]:
        if self.folder.is_file():
            return [self.folder]
        if not self.folder.is_dir():
            return []
        return sorted(p for p in self.folder.glob(self.pattern) if p.is_file())

    def poll(self) -> list[tuple[Path, dict]]:
        out: list[tuple[Path, dict]] = []
        for f in self._files():
            key = str(f)
            try:
                size = f.stat().st_size
            except OSError:
                continue
            off = self._off.get(key, 0)
            if size < off:
                off = 0
                self._part.pop(key, None)
            if size == off:
                continue
            try:
                with open(f, "rb") as fh:
                    fh.seek(off)
                    data = fh.read(size - off)
            except OSError:
                continue
            self._off[key] = off + len(data)
            lines = (self._part.pop(key, b"") + data).split(b"\n")
            tail = lines.pop()
            if tail:
                self._part[key] = tail
            for raw in lines:
                if not raw.strip() or (self.needles and not any(n in raw for n in self.needles)):
                    continue
                try:
                    out.append((f, json.loads(raw)))
                except ValueError:
                    self.bad_lines += 1
        return out


# --------------------------------------------------------------------------------------------- the detectors
class HaltWatch:
    def __init__(self, cfg: dict | None, agents: list[str], observers: list[str] | None = None, clock=time.time):
        self.cfg = config(cfg)
        self.agents = list(agents)
        self.agents_lc = {a.lower(): a for a in self.agents}
        self.observers_lc = {o.lower() for o in (observers or [])}
        self.clock = clock
        self.v: dict[str, dict] = {d: {"verdict": "not_checked", "detail": None, "t": None, "checks": 0} for d in DETECTORS}
        self.first: tuple[str, str] | None = None
        self.counts = {"agent_exits": 0, "agent_restarts": 0, "agent_exits_exempt": 0, "agent_quits": 0,
                       "llm_calls": 0, "llm_failed": 0, "recorder_stats": 0, "stray_time_replies": 0,
                       "on_battery_checks": 0}
        self.battery_min_seen_pct: int | None = None
        self._last_poll: tuple[float, float] | None = None
        self._llm: dict[str, dict] = {}
        self._clean_kill: dict[str, tuple[float, str]] = {}
        self._exempt_exits: dict[str, list[float]] = {}
        self._pending_quits: list[tuple[str, float]] = []
        self._low_since: float | None = None
        self._last_progress: tuple[float, int] | None = None
        self._tps_last: dict | None = None
        self._next_power = 0.0
        self._next_disk = 0.0
        self.tps_min_seen: float | None = None

    # ---- bookkeeping
    def _ok(self, name: str) -> None:
        r = self.v[name]
        r["checks"] += 1
        if r["verdict"] == "not_checked":
            r["verdict"] = "ok"

    def trip(self, name: str, detail: str) -> None:
        r = self.v[name]
        r["checks"] += 1
        if r["verdict"] != "tripped":
            r.update(verdict="tripped", detail=str(detail)[:500], t=round(self.clock(), 3))
        if self.first is None:
            self.first = (name, str(detail)[:500])

    def mark(self, name: str, verdict: str, detail: str | None = None) -> None:
        """A verdict set from outside (not_checked with a reason, or exempt)."""
        r = self.v[name]
        if r["verdict"] != "tripped":
            r.update(verdict=verdict, detail=detail)

    def verdicts(self) -> dict:
        out = json.loads(json.dumps(self.v))
        q = out["agent_quit"]
        if self._pending_quits and q["verdict"] != "tripped":   # the run ended inside a quit's grace window
            q["detail"] = (f"{len(self._pending_quits)} agent quit(s) still inside the {self.cfg['quit_grace_s']:g} s "
                           f"grace window when the run ended: {sorted({a for a, _ in self._pending_quits})}")
        return out

    # ---- inputs
    def poll_tick(self, wall: float, mono: float) -> None:
        """Once per poll-loop pass: a wall-clock jump (sleep, suspended process) trips `slept`."""
        if self._last_poll is not None:
            w0, m0 = self._last_poll
            dw, dm = wall - w0, mono - m0
            if dw > self.cfg["wall_jump_s"] or dw - dm > self.cfg["wall_jump_s"]:
                self.trip("slept", f"the wall clock moved {dw:.0f} s between two polls (monotonic {dm:.0f} s): the "
                                   "Mac slept or this process was stopped")
            else:
                self._ok("slept")
        self._last_poll = (wall, mono)

    def server(self, alive: bool) -> None:
        if alive:
            self._ok("paper_exit")
        else:
            self.trip("paper_exit", "the Paper process exited")

    def mindcraft(self, returncode: int | None) -> None:
        if returncode is None:
            self._ok("mindcraft_exit")
        else:
            self.trip("mindcraft_exit", f"the Mindcraft main process exited (code {returncode})")

    def write_error(self, msg) -> None:
        if msg is None:
            self._ok("recorder_write_error")
        else:
            self.trip("recorder_write_error", f"[McRec] WRITE_ERROR {str(msg)[:300]}")

    def clock_probe(self, probe: TimeProbe | None, now: float) -> None:
        """Freeze (no reply / no game-time progress for freeze_s) and low TPS (ticks per second between consecutive
        samples below tps_min for tps_low_s)."""
        if probe is None:
            return
        self.counts["stray_time_replies"] = probe.stray
        ref = probe.last_reply_wall or probe.started_wall
        fz = self.cfg["freeze_s"]
        if ref is not None and now - ref >= fz:
            self.trip("paper_freeze", f"no console reply to `time query` for {now - ref:.0f} s (>= {fz:g} s)")
            return
        s = probe.samples
        if not s:
            return
        last = s[-1]
        if self._last_progress is None or last["gametime"] > self._last_progress[1]:
            self._last_progress = (last["wall"], last["gametime"])
        elif now - self._last_progress[0] >= fz:
            self.trip("paper_freeze", f"game time stuck at {last['gametime']} for {now - self._last_progress[0]:.0f} s")
            return
        self._ok("paper_freeze")
        if len(s) >= 2:
            a, b = s[-2], s[-1]
            dt = b["wall"] - a["wall"]
            if dt > 0 and b is not self._tps_last:
                self._tps_last = b
                tps = (b["gametime"] - a["gametime"]) / dt
                self.tps_min_seen = tps if self.tps_min_seen is None else min(self.tps_min_seen, tps)
                if tps < self.cfg["tps_min"]:
                    if self._low_since is None:
                        self._low_since = a["wall"]
                else:
                    self._low_since = None
            if self._low_since is not None and now - self._low_since >= self.cfg["tps_low_s"]:
                self.trip("low_tps", f"ticks per second below {self.cfg['tps_min']:g} for {now - self._low_since:.0f} s "
                                     f"(lowest {self.tps_min_seen:.1f})")
            else:
                self._ok("low_tps")

    def agent_records(self, recs: list[dict]) -> None:
        """Records from the agents' own logs (mindcraft/<name>.jsonl): llm_call and clean_kill."""
        for r in recs:
            ev = r.get("event")
            a = r.get("agent")
            t = float(r.get("t_wall") or self.clock())
            if ev == "llm_call":
                self.counts["llm_calls"] += 1
                st = self._llm.setdefault(a, {"since": None, "n": 0, "last": None})
                if r.get("ok"):
                    st.update(since=None, n=0)
                    self._ok("llm_failing")
                    self._ok("api_credit")
                elif not r.get("aborted"):
                    self.counts["llm_failed"] += 1
                    if CREDIT_RE.search(str(r.get("error") or "")):
                        self.trip("api_credit", f"{a}: {str(r.get('error'))[:240]}")
                    if st["since"] is None:
                        st["since"] = t
                    st["n"] += 1
                    st["last"] = str(r.get("error") or r.get("status"))[:200]
            elif ev == "clean_kill":
                self._clean_kill[a] = (t, str(r.get("msg") or ""))

    def _exempt(self, agent: str, t: float) -> str | None:
        ex = self.cfg.get("agent_exit_exempt") or []
        ck = self._clean_kill.get(agent)
        if not ex or not ck or not -1 <= t - ck[0] <= 15:
            return None
        return next((p for p in ex if ck[1].startswith(p)), None)

    def main_records(self, recs: list[dict]) -> None:
        """Records from mindcraft/mindcraft_main.jsonl: agent_process_exit / agent_process_restart."""
        for r in recs:
            ev = r.get("event")
            if ev not in ("agent_process_exit", "agent_process_restart"):
                continue
            a = r.get("agent")
            t = float(r.get("t_wall") or self.clock())
            self.counts["agent_exits" if ev == "agent_process_exit" else "agent_restarts"] += 1
            why = self._exempt(a, t)
            if why is not None:
                self.counts["agent_exits_exempt"] += 1
                self._exempt_exits.setdefault(a, []).append(t)
                if self.v["agent_exit"]["verdict"] in ("not_checked", "ok"):
                    self.v["agent_exit"].update(verdict="exempt", detail=f"{a}: clean_kill '{why}...' (agent_exit_exempt)")
                continue
            what = (f"exited (code {r.get('code')}, signal {r.get('signal')})" if ev == "agent_process_exit"
                    else "was restarted by Mindcraft")
            ck = self._clean_kill.get(a)
            self.trip("agent_exit", f"agent {a} {what}" + (f"; its last clean_kill: {ck[1][:160]}" if ck and t - ck[0] <= 15 else ""))

    def recorder_records(self, recs: list[dict]) -> None:
        """Records from recorder/events.jsonl: stats (dropped) and quit (an agent left)."""
        for r in recs:
            ty = r.get("type")
            if ty == "stats":
                self.counts["recorder_stats"] += 1
                if int(r.get("dropped") or 0) > 0:
                    self.trip("recorder_dropped", f"recorder stats: dropped {r.get('dropped')} (written {r.get('written')})")
                else:
                    self._ok("recorder_dropped")
            elif ty == "quit" and not r.get("observer"):
                p = r.get("player")
                name = p.get("name") if isinstance(p, dict) else p
                if name and name.lower() in self.agents_lc and name.lower() not in self.observers_lc:
                    self.counts["agent_quits"] += 1
                    self._pending_quits.append((self.agents_lc[name.lower()], float(r.get("t") or 0) / 1000.0))

    def recorder_counters(self, counters: dict | None) -> None:
        if isinstance(counters, dict) and int(counters.get("dropped") or 0) > 0:
            self.trip("recorder_dropped", f"recorder_status.json: dropped {counters.get('dropped')}")

    def power(self, now: float, state_fn) -> None:
        """state_fn: a function returning {"ac": True|False|None, "pct": int|None} (benchlib.battery_state), or, as
        before 2026-11-28, True / False / None (AC / battery with an unknown charge / unknown); called at most every
        power_every_s. Trips only for a battery below battery_min_pct while not on AC (Q71); on battery above it the
        verdict is ok, with the detail naming the time on battery."""
        if now < self._next_power:
            return
        self._next_power = now + self.cfg["power_every_s"]
        st = state_fn()
        if isinstance(st, bool) or st is None:
            st = {"ac": st, "pct": None}
        ac, pct = st.get("ac"), st.get("pct")
        if isinstance(pct, (int, float)) and ac is not True:
            self.battery_min_seen_pct = int(pct) if self.battery_min_seen_pct is None else min(self.battery_min_seen_pct, int(pct))
        lim = float(self.cfg.get("battery_min_pct", 10.0))
        if ac is True:
            self._ok("power")
        elif ac is False:
            self.counts["on_battery_checks"] += 1
            if isinstance(pct, (int, float)) and pct < lim:
                self.trip("power", f"battery at {pct:g}% (< {lim:g}%) on battery power (pmset -g batt)")
            else:
                self._ok("power")
                if self.v["power"]["verdict"] == "ok":
                    self.v["power"]["detail"] = (f"ran on battery ({self.counts['on_battery_checks']} check(s), lowest "
                                                 f"{self.battery_min_seen_pct if self.battery_min_seen_pct is not None else '?'}%"
                                                 "; not an error above " f"{lim:g}%)")
        else:
            self.mark("power", "not_checked", "power state unknown (pmset gave nothing, or --allow-battery)")

    def disk(self, now: float, free_gb_fn) -> None:
        if now < self._next_disk:
            return
        self._next_disk = now + self.cfg["disk_every_s"]
        free = free_gb_fn()
        if free < float(self.cfg["min_free_gb"]):
            self.trip("disk", f"{free:.1f} GB free < min_free_gb {self.cfg['min_free_gb']:g}")
        else:
            self._ok("disk")

    def check(self, now: float) -> tuple[str, str] | None:
        """Per-agent timers (failing model calls, agent quits) at `now`; returns the first trip so far, or None."""
        fs, mn = self.cfg["llm_fail_s"], int(self.cfg["llm_fail_min_calls"])
        for a, st in self._llm.items():
            if st["since"] is not None and now - st["since"] >= fs and st["n"] >= mn:
                self.trip("llm_failing", f"{a}: {st['n']} model calls failed over {now - st['since']:.0f} s with no "
                                         f"success (last: {st['last']})")
        keep = []
        g = self.cfg["quit_grace_s"]
        for a, tq in self._pending_quits:
            if any(abs(te - tq) <= g for te in self._exempt_exits.get(a, [])):
                continue
            if now - tq >= g:
                self.trip("agent_quit", f"agent {a} left the server (recorder quit at {time.strftime('%H:%M:%S', time.localtime(tq))})")
            else:
                keep.append((a, tq))
        self._pending_quits = keep
        if self.v["agent_quit"]["verdict"] == "not_checked" and not keep:
            self._ok("agent_quit")
        if self.v["agent_exit"]["verdict"] == "not_checked":
            self._ok("agent_exit")
        if self.v["llm_failing"]["verdict"] == "not_checked" and self.counts["llm_calls"]:
            self._ok("llm_failing")
        return self.first
