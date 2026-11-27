"""Did a run finish, and did it have a model the whole time?

  python common/run_health.py <run_dir> [<run_dir> ...]

Exit 0: every run finished and no request in its measured window failed because LM Studio had no model.
Exit 1: some run had such failures (the model crashed or was unloaded mid-run, so its numbers are not valid).
Exit 2: some run is missing or did not finish (Stage B status != ok, Stage A without t_finished).
Prints one line per run. Added 2026-11-10 after LM Studio's MLX engine crashed during a run that still reported "ok".
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

DEAD_RE = re.compile(r"No models loaded|model has crashed|model (is )?not loaded|Model unloaded|Channel Error", re.I)


def hm(t: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t))


def check(d: Path) -> tuple[int, str]:
    if (d / "run_meta.json").exists():  # Stage B / C
        meta = json.loads((d / "run_meta.json").read_text())
        if meta.get("status") != "ok" or "t_measure_start" not in meta:
            return 2, f"unfinished (status: {meta.get('status')})"
        t0 = meta["t_measure_start"]
        t1 = min(meta["t_measure_end"], meta.get("t_stop_begin", meta["t_measure_end"]))
        n_ok, dead = 0, []
        for f in (d / "mindcraft").glob("*.jsonl"):
            for line in open(f):
                e = json.loads(line)
                if e.get("event") != "llm_call" or not t0 <= e.get("t_wall", 0) <= t1:
                    continue
                if e.get("ok"):
                    n_ok += 1
                elif not e.get("aborted") and DEAD_RE.search(e.get("error") or ""):
                    dead.append(e["t_wall"])
    elif (d / "meta.json").exists():  # Stage A
        meta = json.loads((d / "meta.json").read_text())
        if "t_finished" not in meta or not (d / "requests.jsonl").exists():
            return 2, "unfinished"
        t0, t1 = meta["t_measure_start"], meta["t_measure_end"]
        n_ok, dead = 0, []
        for line in open(d / "requests.jsonl"):
            r = json.loads(line)
            if not t0 <= r.get("t_start", 0) <= t1:
                continue
            if r.get("ok"):
                n_ok += 1
            elif DEAD_RE.search(r.get("error") or ""):
                dead.append(r["t_start"])
    else:
        return 2, "missing"
    if dead:
        return 1, f"MODEL DIED: {len(dead)} requests failed with no model loaded, first at {hm(min(dead))} ({n_ok} ok)"
    return 0, f"ok ({n_ok} ok requests in the measured window, none without a model)"


def main() -> int:
    worst = 0
    for a in sys.argv[1:]:
        rc, msg = check(Path(a))
        print(f"health {Path(a).name}: {msg}")
        worst = max(worst, rc)
    return worst


if __name__ == "__main__":
    sys.exit(main())
