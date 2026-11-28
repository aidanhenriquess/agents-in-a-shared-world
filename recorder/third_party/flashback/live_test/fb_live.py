#!/usr/bin/env python3
"""Flashback Server A/B live test on the recorder's test servers (recorder/test/harness.py, used unchanged).

  live_test/run_ab.sh [out.json] [--seconds 420] [--segment 120] [--variants off,on]   (takes the lock)

Variants: off = McRec only; on = McRec + the pinned Flashback jar with the runner's config (stage_w/run_world.py
FLASHBACK_CONFIG), the bots start/stop recordings from the console; idle = the jar installed and configured, no
recording started; offcmd = no plugin, but the bots send the same `replay` console commands (the server answers
"Unknown command"), which separates the bot script's own timing from the plugin. The same two plain mineflayer
bots (fb_bots.mjs) run in every variant. The caller holds BENCH/.paper_lock.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(BENCH / "recorder" / "test"))
import harness as H  # noqa: E402

FBDIR = BENCH / "recorder" / "third_party" / "flashback"
JAR = sorted(FBDIR.glob("*.jar"))[0]
JCMD = "/opt/homebrew/opt/openjdk@21/bin/jcmd"


def flashback_config() -> str:
    tree = ast.parse((BENCH / "stage_w" / "run_world.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "FLASHBACK_CONFIG":
            return ast.literal_eval(node.value)
    raise SystemExit("FLASHBACK_CONFIG not found in run_world.py")


def heap(pid: int) -> dict:
    """Full GC, then the used heap (jcmd GC.heap_info)."""
    subprocess.run([JCMD, str(pid), "GC.run"], capture_output=True, text=True, timeout=60)
    out = subprocess.run([JCMD, str(pid), "GC.heap_info"], capture_output=True, text=True, timeout=60).stdout
    m = re.search(r"total (\d+)K, used (\d+)K", out)
    return {"used_mb": round(int(m.group(2)) / 1024, 1), "total_mb": round(int(m.group(1)) / 1024, 1)} if m else {"raw": out[-400:]}


def run_bots(paper: H.Paper, run: Path, fb: bool, seconds: int, segment: int, events: list) -> int:
    """fb: the bots drive `replay start/stop` (only when the plugin is installed)."""
    env = dict(os.environ, NODE_PATH=str(H.NODE_MODULES), MCREC_BENCH=str(BENCH))
    proc = subprocess.Popen(["node", str(HERE / "fb_bots.mjs"), "--out", str(run), "--seconds", str(seconds),
                             "--segment", str(segment), "--flashback", "1" if fb else "0"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            bufsize=1, env=env, cwd=H.HERE)
    lock = threading.Lock()

    def reply(s: str) -> None:
        with lock:
            try:
                proc.stdin.write(s + "\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass

    def await_line(rid: str, tmo: float, rx: str, idx: int) -> None:
        line = paper.wait(rx, tmo, idx)
        reply(f"@ok {rid} {line}" if line is not None else f"@timeout {rid}")

    for line in proc.stdout:
        line = line.rstrip("\n")
        if line.startswith("@console "):
            paper.cmd(line[len("@console "):])
        elif line.startswith("@await "):
            _, rid, tmo, rx = line.split(" ", 3)
            threading.Thread(target=await_line, args=(rid, float(tmo), rx, paper.mark()), daemon=True).start()
        elif line.startswith("@heap "):
            events.append({"t": time.time(), "heap": line.split(" ", 1)[1], **heap(paper.proc.pid)})
        elif line.startswith("@restart ") or line.startswith("@phase "):
            events.append({"t": time.time(), "event": line[1:]})
        else:
            print(f"  [bots] {line}", flush=True)
    return proc.wait()


def spark_poller(paper: H.Paper, halt: threading.Event) -> None:
    while not halt.is_set():
        paper.cmd("spark tps")
        halt.wait(5)


def parse_spark(log: Path) -> list[dict]:
    rows, expect = [], None
    for raw in log.read_text(errors="replace").splitlines():
        t, _, line = raw.partition(" ")
        p = line.rsplit("]", 1)[-1]
        if "Tick durations" in line and "from last" in line:
            expect = "mspt"
            continue
        if expect == "mspt":
            nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)", p.split(";")[0])]
            if len(nums) >= 4:
                rows.append({"t": float(t), "min": nums[0], "med": nums[1], "p95": nums[2], "max": nums[3]})
            expect = None
    return rows


def mcrec_stats(run: Path) -> dict:
    ev = [json.loads(x) for x in (run / "recorder" / "events.jsonl").read_text().splitlines() if x.strip()]
    marks = {e["label"]: e["t"] for e in ev if e["type"] == "mark"}
    t0, t1 = marks.get("moving_start", 0), marks.get("moving_end", 1 << 62)
    st = [e for e in ev if e["type"] == "stats" and e["t"] - e["interval_s"] * 1000 >= t0 - 2000 and e["t"] <= t1 + 2000]
    ticks = sum(s.get("ticks", 0) for s in st)
    fam: dict[str, int] = {}
    for s in st:
        for k, v in s["listener_ns"].items():
            fam[k] = fam.get(k, 0) + v
    return {"intervals": len(st), "ticks": ticks, "tps": [s["tps"] for s in st], "mspt": [s["mspt"] for s in st],
            "mcrec_main_ms_per_tick": round(sum(v for k, v in fam.items() if k not in ("chat", "spawn")) / max(1, ticks) / 1e6, 4),
            "records": len(ev), "types": sorted({e["type"] for e in ev}),
            "dropped": st[-1].get("dropped") if st else None, "marks": sorted(marks)}


def variant(fb: bool, seconds: int, segment: int, record: bool = True) -> dict:
    """fb: install the plugin; record: the bots send `replay start/stop` (variants: off = neither, on = both,
    idle = installed but never started, offcmd = the same console commands to a server without the plugin)."""
    name = {(False, False): "off", (True, True): "on", (True, False): "idle", (False, True): "offcmd"}[(fb, record)]
    run = H.make_run("flashback_" + name)
    cfg = H.default_config(run, sampling={"stats_s": 30, "pos_ticks": 5, "vitals_ticks": 20, "mobs_ticks": 20,
                                          "mob_radius": 32, "items_on_ground": True, "inv_keyframe_s": 60})
    cfg["setup"]["border"] = {"size": 4096, "center": "spawn"}
    if fb:
        (run / "plugins" / JAR.name).write_bytes(JAR.read_bytes())
        (run / "plugins" / "FlashbackServer").mkdir()
        (run / "plugins" / "FlashbackServer" / "config.yml").write_text(flashback_config())
    paper = H.boot(run, cfg)
    events: list = [{"t": time.time(), "heap": "after_boot", **heap(paper.proc.pid)}]
    paper.cmd("spark tickmonitor --threshold-tick 30")   # logs every tick over 30 ms (and GC pauses) with its time
    halt = threading.Event()
    th = threading.Thread(target=spark_poller, args=(paper, halt), daemon=True)
    th.start()
    rc = 1
    try:
        rc = run_bots(paper, run, record, seconds, segment, events)
        if fb and record:  # decode-check every file with the plugin's own verifier while the server runs
            for f in sorted((run / "plugins" / "FlashbackServer" / "replays").glob("*.flashback")):
                idx = paper.mark()
                paper.cmd(f"replay verify {f.name}")
                line = paper.wait(r"Verify " + re.escape(f.name) + r": decoded=", 60, idx)
                events.append({"t": time.time(), "verify": f.name, "line": line})
    finally:
        halt.set()
        paper.stop()
    log = run / "server_console.log"
    text = log.read_text(errors="replace")
    res = {"variant": name, "run": str(run), "bots_rc": rc, "events": events,
           "spark": parse_spark(log), "mcrec": mcrec_stats(run),
           "fb_console": [ln.split(" ", 1)[1] for ln in text.splitlines() if "FlashbackServer" in ln or "[Flashback" in ln],
           "long_ticks": [ln for ln in text.splitlines() if "⚡" in ln and ("lasted" in ln or "GC" in ln or "monitor" in ln.lower())],
           "warn_error_lines": [ln.split(" ", 1)[1] for ln in text.splitlines() if re.search(r" (WARN|ERROR)\]", ln)][:60]}
    obs = run / "bots_observed.json"
    res["bots"] = json.loads(obs.read_text()) if obs.exists() else None
    if fb and record:
        rp = run / "plugins" / "FlashbackServer" / "replays"
        chk = subprocess.run([sys.executable, str(FBDIR / "check_replay.py"), str(rp), "--json", str(run / "check_replay.json")],
                             capture_output=True, text=True)
        res["check_replay_rc"] = chk.returncode
        res["check_replay_out"] = chk.stdout
        res["check_replay"] = json.loads((run / "check_replay.json").read_text()) if (run / "check_replay.json").exists() else None
        res["config_after"] = (run / "plugins" / "FlashbackServer" / "config.yml").read_text()
        res["plugin_dir"] = sorted(str(p.relative_to(run / "plugins")) for p in (run / "plugins").rglob("*") if p.is_file())
    return res


def main() -> int:
    if os.environ.get("MCREC_LOCK_HELD") != "1":
        raise SystemExit("hold BENCH/.paper_lock and set MCREC_LOCK_HELD=1")
    out = Path(sys.argv[1])
    args = sys.argv[2:]
    seconds = int(args[args.index("--seconds") + 1]) if "--seconds" in args else 420
    segment = int(args[args.index("--segment") + 1]) if "--segment" in args else 120
    variants = (args[args.index("--variants") + 1] if "--variants" in args else "off,on").split(",")
    results = {}
    for v in variants:
        print(f"=== variant {v} ({time.strftime('%T')})", flush=True)
        results[v] = variant(v in ("on", "idle"), seconds, segment, record=v in ("on", "offcmd"))
        out.write_text(json.dumps(results, indent=1, default=str) + "\n")
    print(f"=== done {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
