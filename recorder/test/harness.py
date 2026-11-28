#!/usr/bin/env python3
"""Live Paper tests for McRec (stdlib only). Always run through test/run_live.sh, which holds BENCH/.paper_lock.

    test/run_live.sh scripted     # mineflayer script + check_completeness.py
    test/run_live.sh observer     # hidden-observer probes
    test/run_live.sh tickcost     # 4 moving bots for 2 min -> stats (ms/tick, TPS)
    test/run_live.sh tools        # fresh world: mcrec pregen 64 / screen 64, no forced chunks, seed matches
    test/run_live.sh fireguard    # fire_max_per_s=0: natural fire only counted (fire_dropped), the player's always written
    test/run_live.sh all

Each run gets its own folder test/_server/runs/<scenario>_<stamp>/ (nothing is deleted): symlinks to a one-time copy of
the Paper jar + libraries (test/_server/shared/), copies of the live configs, and a copy of clean_world (or a fresh
world for the tools test). Paper is started like common/paper.py does: Java 21, -Xms/-Xmx from bench.config.json,
--nogui, commands on stdin.

A node test script talks to the harness over stdout/stdin:
    @console <cmd>                 -> sent to the Paper console
    @await <id> <timeout_s> <regex> -> harness replies "@ok <id> <line>" (or "@timeout <id>") on the script's stdin
                                       when a console line *after* the request matches
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REC = HERE.parent
BENCH = REC.parent
LIVE = BENCH / "server" / "live"
CLEAN = BENCH / "server" / "clean_world"
SRV = HERE / "_server"
SHARED = SRV / "shared"
JAVA = "/opt/homebrew/opt/openjdk@21/bin/java"
NODE_MODULES = BENCH / "mindcraft-ce" / "node_modules"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def bench_cfg() -> dict:
    return json.loads((BENCH / "bench.config.json").read_text())


def port_free(port: int = 25565) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def ensure_shared() -> None:
    """One-time copy (read-only use of server/live) of the Paper jar + unpacked libraries."""
    SHARED.mkdir(parents=True, exist_ok=True)
    jar = bench_cfg()["server"]["paper_jar"]
    for name in (jar, "libraries", "versions", "cache"):
        src, dst = LIVE / name, SHARED / name
        if dst.exists():
            continue
        print(f"[harness] copying {src} -> {dst}")
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)


def make_run(scenario: str, fresh_world: bool = False, seed: str | None = None) -> Path:
    ensure_shared()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run = SRV / "runs" / f"{scenario}_{stamp}"
    run.mkdir(parents=True)
    jar = bench_cfg()["server"]["paper_jar"]
    for name in (jar, "libraries", "versions", "cache"):
        (run / name).symlink_to(SHARED / name)
    for name in ("server.properties", "bukkit.yml", "spigot.yml", "eula.txt", "commands.yml", "help.yml"):
        if (LIVE / name).exists():
            shutil.copy2(LIVE / name, run / name)
    shutil.copytree(LIVE / "config", run / "config")
    for f in ("ops.json", "whitelist.json", "banned-players.json", "banned-ips.json"):
        (run / f).write_text("[]\n")
    props = (run / "server.properties").read_text().splitlines()
    out = []
    for line in props:
        if line.startswith("online-mode="):
            line = "online-mode=false"
        elif line.startswith("server-port="):
            line = "server-port=25565"
        elif line.startswith("level-seed=") and seed is not None:
            line = f"level-seed={seed}"
        out.append(line)
    (run / "server.properties").write_text("\n".join(out) + "\n")
    if not fresh_world:
        for w in ("world", "world_nether", "world_the_end"):
            shutil.copytree(CLEAN / w, run / w, ignore=shutil.ignore_patterns("session.lock"))
    (run / "plugins").mkdir()
    shutil.copy2(REC / "build" / "McRec.jar", run / "plugins" / "McRec.jar")
    (run / "recorder").mkdir()
    return run


def default_config(run: Path, **over) -> dict:
    cfg = {
        "enabled": True, "mode": "record", "run_id": run.name, "expect_seed": "8675309",  # clean_world seed
        "output": {"dir": str(run / "recorder"), "flush_ms": 250, "queue_capacity": 200000},
        "players": {"agents": ["agent_01", "agent_02"], "allow_regex": "^agent_\\d{2}$"},
        "observers": {"names": [], "spy_whispers": True, "allowed_commands": ["tp", "gamemode", "spectate"]},
        "sampling": {"pos_ticks": 5, "vitals_ticks": 20, "mobs_ticks": 20, "mob_radius": 32,
                     "items_on_ground": True, "inv_keyframe_s": 60, "stats_s": 60},
        "record": {"blocks": True, "containers": True, "items": True, "combat": True, "chat": True, "commands": True,
                   "inventory": True, "crafting": True, "explosions": True, "signs": True, "text_max": 2000},
        "map": {"enabled": True, "radius_blocks": 320, "max_snapshots_per_tick": 4, "min_tick_remaining_ms": 10,
                "refresh_dirty_s": 60},
        "setup": {"difficulty": "peaceful", "time_of_day": 1000,
                  "border": {"size": 512, "center": "spawn"},
                  "gamerules": {"pvp": True, "keep_inventory": False, "advance_time": False,
                                "advance_weather": False, "spawn_mobs": False},
                  "spawn": {"layout": "ring", "radius": 4, "angle0_deg": 0, "respawn": "layout",
                            "method": "spawn_event"}},
    }
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


class Paper:
    def __init__(self, run: Path, config: dict | None):
        self.run = run
        self.lines: list[tuple[float, str]] = []
        self.cv = threading.Condition()
        self.log = open(run / "server_console.log", "a", encoding="utf-8")
        c = bench_cfg()["server"]
        extra = []
        if config is not None:
            cpath = run / "recorder" / "mcrec_config.yml"
            cpath.write_text(json.dumps(config, indent=1) + "\n")
            extra = [f"-Dmcrec.config={cpath}"]
        self.cmdline = [JAVA, f"-Xms{c['xms']}", f"-Xmx{c['xmx']}", *extra, "-jar", c["paper_jar"], "--nogui"]
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        if not port_free():
            raise SystemExit("port 25565 is in use; refusing to start (is another server running?)")
        self.proc = subprocess.Popen(self.cmdline, cwd=self.run, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.proc and self.proc.stdout
        for raw in self.proc.stdout:
            line = ANSI.sub("", raw.rstrip("\n"))
            t = time.time()
            self.log.write(f"{t:.3f} {line}\n")
            self.log.flush()
            with self.cv:
                self.lines.append((t, line))
                self.cv.notify_all()

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def cmd(self, s: str) -> None:
        if self.alive():
            assert self.proc and self.proc.stdin
            self.proc.stdin.write(s.strip() + "\n")
            self.proc.stdin.flush()

    def wait(self, pattern: str, timeout: float, start_idx: int = 0) -> str | None:
        rx = re.compile(pattern)
        end = time.time() + timeout
        i = start_idx
        with self.cv:
            while True:
                while i < len(self.lines):
                    if rx.search(self.lines[i][1]):
                        return self.lines[i][1]
                    i += 1
                left = end - time.time()
                if left <= 0 or not self.alive():
                    return None
                self.cv.wait(min(left, 1.0))

    def mark(self) -> int:
        with self.cv:
            return len(self.lines)

    def stop(self, timeout: float = 120) -> int | None:
        if not self.alive():
            return self.proc.returncode if self.proc else None
        self.cmd("mcrec flush")
        time.sleep(1)
        self.cmd("stop")
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                return self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                return self.proc.wait()

    def kill(self) -> None:
        if self.alive():
            assert self.proc
            self.proc.kill()


def boot(run: Path, config: dict | None, ready_re: str = r"\[McRec\] READY") -> Paper:
    p = Paper(run, config)
    p.start()
    if not p.wait(r'Done \(\d+[.,]\d+s\)!', 300):
        p.kill()
        raise SystemExit("Paper did not start; see " + str(run / "server_console.log"))
    if ready_re and not p.wait(ready_re, 5):
        err = p.wait(r"\[McRec\] (SETUP_ERROR|WRITE_ERROR)", 1)
        p.stop()
        raise SystemExit(f"no McRec READY ({err})")
    return p


def run_node(script: Path, paper: Paper, args: list[str], timeout: float) -> int:
    env = dict(os.environ, NODE_PATH=str(NODE_MODULES), MCREC_BENCH=str(BENCH))
    proc = subprocess.Popen(["node", str(script), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, bufsize=1, env=env, cwd=HERE)
    deadline = time.time() + timeout
    out_lock = threading.Lock()

    def reply(s: str) -> None:
        with out_lock:
            try:
                assert proc.stdin
                proc.stdin.write(s + "\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass

    def await_line(req_id: str, tmo: float, rx: str, idx: int) -> None:
        line = paper.wait(rx, tmo, idx)
        reply(f"@ok {req_id} {line}" if line is not None else f"@timeout {req_id}")

    assert proc.stdout
    for line in proc.stdout:
        line = line.rstrip("\n")
        if line.startswith("@console "):
            paper.cmd(line[len("@console "):])
        elif line.startswith("@await "):
            _, rid, tmo, rx = line.split(" ", 3)
            idx = paper.mark()
            threading.Thread(target=await_line, args=(rid, float(tmo), rx, idx), daemon=True).start()
        else:
            print(f"  [{script.stem}] {line}", flush=True)
        if time.time() > deadline:
            print("[harness] node script timed out")
            proc.kill()
            break
    return proc.wait()


# ---------------------------------------------------------------------- region helpers (observer test)
def generated_chunks(world_dir: Path) -> set[tuple[int, int]]:
    out = set()
    reg = world_dir / "region"
    if not reg.is_dir():
        return out
    for f in reg.glob("r.*.*.mca"):
        _, rx, rz, _ = f.name.split(".")
        b = f.read_bytes()[:4096]
        if len(b) < 4096:
            continue
        for i in range(1024):
            if b[4 * i:4 * i + 4] != b"\0\0\0\0":
                out.add((int(rx) * 32 + i % 32, int(rz) * 32 + i // 32))
    return out


# ---------------------------------------------------------------------- scenarios
def scenario_scripted() -> int:
    run = make_run("scripted")
    cfg = default_config(run)
    paper = boot(run, cfg)
    rc = 1
    try:
        rc = run_node(HERE / "scripted.mjs", paper, ["--out", str(run)], 600)
    finally:
        paper.stop()
    print(f"[harness] scripted.mjs exit {rc}; run dir {run}")
    chk = subprocess.run([sys.executable, str(HERE / "check_completeness.py"), str(run)])
    fmt = subprocess.run([sys.executable, str(HERE / "check_format.py"), str(run / "recorder")])
    return rc or chk.returncode or fmt.returncode


def scenario_observer() -> int:
    run = make_run("observer")
    cfg = default_config(run, observers={"names": ["Watcher"], "spy_whispers": True,
                                         "allowed_commands": ["tp", "gamemode", "spectate"]})
    paper = boot(run, cfg)
    rc = 1
    try:
        rc = run_node(HERE / "observer.mjs", paper, ["--out", str(run), "--observer", "Watcher"], 900)
        # chunk generation check: the node script parks the observer 300 blocks away and asks us to compare
    finally:
        paper.stop()
    res_p = run / "observer_result.json"
    res = json.loads(res_p.read_text()) if res_p.exists() else {"ok": False, "error": "no result file"}
    # no pos samples for the observer
    ev = [json.loads(x) for x in (run / "recorder" / "events.jsonl").read_text().splitlines() if x.strip()]
    pos_obs = sum(1 for e in ev if e["type"] == "pos" and "Watcher" in e["players"])
    joins = [e for e in ev if e["type"] == "join" and e["player"]["name"] == "Watcher"]
    res["recorder_pos_samples_with_observer"] = pos_obs
    res["recorder_observer_joins"] = len(joins)
    res["recorder_observer_join_flags"] = sorted({(j["observer"], j["gamemode"]) for j in joins})
    ok = res.get("ok") and pos_obs == 0 and joins and all(j["observer"] for j in joins)
    res["ok_all"] = bool(ok)
    (run / "observer_result.json").write_text(json.dumps(res, indent=1, default=list) + "\n")
    print(json.dumps(res, indent=1, default=list))
    return 0 if ok else 1


def scenario_tickcost() -> int:
    run = make_run("tickcost")
    cfg = default_config(run, players={"agents": ["agent_01", "agent_02", "agent_03", "agent_04"],
                                       "allow_regex": "^agent_\\d{2}$"},
                         sampling={"stats_s": 30})
    cfg["setup"]["difficulty"] = "easy"
    cfg["setup"]["gamerules"] = {"pvp": True, "advance_time": True, "spawn_mobs": True}
    cfg["setup"]["spawn"]["radius"] = 30
    paper = boot(run, cfg)
    rc = 1
    try:
        rc = run_node(HERE / "tickcost.mjs", paper, ["--out", str(run), "--bots", "4", "--seconds", "150"], 400)
    finally:
        paper.stop()
    ev = [json.loads(x) for x in (run / "recorder" / "events.jsonl").read_text().splitlines() if x.strip()]
    stats = [e for e in ev if e["type"] == "stats"]
    marks = {e["label"]: e["t"] for e in ev if e["type"] == "mark"}
    t0, t1 = marks.get("moving_start", 0), marks.get("moving_end", 1 << 62)
    # stats intervals that lie entirely inside the moving period
    window = [s for s in stats if s["t"] - s["interval_s"] * 1000 >= t0 - 2000 and s["t"] <= t1 + 2000]
    def summarize(rows):
        ticks = sum(r.get("ticks", 0) for r in rows)
        fams: dict[str, int] = {}
        for r in rows:
            for k, v in r["listener_ns"].items():
                fams[k] = fams.get(k, 0) + v
        main_ns = sum(v for k, v in fams.items() if k not in ("chat", "spawn"))
        no_map = main_ns - fams.get("map", 0)
        return {"intervals": len(rows), "ticks": ticks,
                "main_ms_per_tick": round(main_ns / max(1, ticks) / 1e6, 4),
                "main_ms_per_tick_excl_map": round(no_map / max(1, ticks) / 1e6, 4),
                "tps": [r["tps"] for r in rows], "mspt": [r["mspt"] for r in rows],
                "listener_ms_per_tick": {k: round(v / max(1, ticks) / 1e6, 4) for k, v in sorted(fams.items())},
                "queue_hwm": max([r["queue_hwm"] for r in rows] or [0]), "dropped": rows[-1]["dropped"] if rows else None}
    res = {"window": summarize(window), "all": summarize(stats), "marks_found": sorted(marks)}
    (run / "tickcost_result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    w = res["window"]
    return 0 if (rc == 0 and len(marks) == 2 and w["intervals"] and w["main_ms_per_tick"] < 0.5) else 1


def scenario_fireguard() -> int:
    run = make_run("fireguard")
    cfg = default_config(run, record={"fire_max_per_s": 0})
    paper = boot(run, cfg)
    rc = 1
    try:
        rc = run_node(HERE / "fireguard.mjs", paper, ["--out", str(run)], 400)
    finally:
        paper.stop()
    exp_p = run / "expected.json"
    exp = json.loads(exp_p.read_text()) if exp_p.exists() else {}
    ev = [json.loads(x) for x in (run / "recorder" / "events.jsonl").read_text().splitlines() if x.strip()]
    status = json.loads((run / "recorder" / "recorder_status.json").read_text())
    name = exp.get("player")
    who = lambda v: v.get("name") if isinstance(v, dict) else v
    fire = [e for e in ev if e["type"] in ("ignite", "block_burn")]
    summaries = [e for e in ev if e["type"] == "fire_dropped"]
    dropped = sum(e["dropped"] for e in summaries)
    by_kind: dict[str, int] = {}
    for e in summaries:
        for k, v in e["by_kind"].items():
            by_kind[k] = by_kind.get(k, 0) + v
    consistent = all(e["dropped"] == sum(e["by_kind"].values()) == sum(c[3] for c in e["chunks"]) + e["unlisted"]
                     and e["max_per_s"] == 0 and len(e["chunks"]) <= 64 for e in summaries)
    player_ignite = [e for e in ev if e["type"] == "ignite" and who(e["player"]) == name]
    plank_burn = [e for e in ev if e["type"] == "block_burn" and e["block"] == exp.get("plank")]
    res = {
        "written_fire_records": len(fire),
        "written_by_kind": {k: sum(1 for e in fire if (e["type"] if e["type"] == "block_burn" else "ignite:" + e["cause"]) == k)
                            for k in sorted({e["type"] if e["type"] == "block_burn" else "ignite:" + e["cause"] for e in fire})},
        "fire_dropped_records": len(summaries), "dropped_total": dropped, "dropped_by_kind": by_kind,
        "window_s": [e["window_s"] for e in summaries],
        "player_ignite": [{k: e.get(k) for k in ("player", "origin", "cause", "block")} for e in player_ignite],
        "plank_burn": [{k: e.get(k) for k in ("origin", "block", "mat", "source_block")} for e in plank_burn],
        "status": status,
    }
    checks = {
        "node_ok": rc == 0,
        "no_natural_record_written": all(e.get("origin") is not None for e in fire),
        "natural_fire_counted": dropped >= 10 and by_kind.get("block_burn", 0) >= 5 and by_kind.get("ignite:spread", 0) >= 5,
        "summaries_consistent": bool(summaries) and consistent,
        "player_ignite_written": len(player_ignite) == 1 and player_ignite[0]["block"] == exp.get("fire")
                                 and who(player_ignite[0]["origin"]) == name and player_ignite[0]["cause"] == "flint_and_steel",
        "player_plank_burn_written": len(plank_burn) == 1 and who(plank_burn[0]["origin"]) == name,
        "no_drops_or_errors": status.get("dropped") == 0 and status.get("errors") == 0,
    }
    res["checks"] = checks
    res["ok"] = all(checks.values())
    (run / "fireguard_result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    fmt = subprocess.run([sys.executable, str(HERE / "check_format.py"), str(run / "recorder")])
    return 0 if res["ok"] and fmt.returncode == 0 else 1


def scenario_tools() -> int:
    seed = "-3141592653589793238"
    run = make_run("tools", fresh_world=True, seed=seed)
    cfg = {"enabled": True, "mode": "tools", "run_id": run.name, "expect_seed": seed}  # string, as in the spec
    paper = boot(run, cfg)
    res: dict = {"seed_config": int(seed)}
    try:
        idx = paper.mark()
        paper.cmd("mcrec pregen 64")
        line = paper.wait(r"\[McRec\] PREGEN_DONE ", 600, idx)
        res["pregen"] = json.loads(line.split("PREGEN_DONE ", 1)[1]) if line else None
        idx = paper.mark()
        paper.cmd("mcrec screen 64")
        line = paper.wait(r"\[McRec\] SCREEN ", 120, idx)
        res["screen"] = json.loads(line.split("SCREEN ", 1)[1]) if line else None
        idx = paper.mark()
        paper.cmd("seed")
        line = paper.wait(r"Seed: \[", 10, idx)
        res["seed_cmd"] = line
        ready = paper.wait(r"\[McRec\] READY", 1, 0)
        res["ready_line"] = ready
        # forced chunks after a short settle (vanilla command as an independent check)
        time.sleep(5)
        idx = paper.mark()
        paper.cmd("forceload query")
        res["forceload_query"] = paper.wait(r"(No force loaded chunks|force loaded)", 10, idx)
        idx = paper.mark()
        paper.cmd("mcrec screen 16")
        line = paper.wait(r"\[McRec\] SCREEN ", 60, idx)
        res["after"] = json.loads(line.split("SCREEN ", 1)[1]) if line else None
    finally:
        paper.stop()
    p, s, a = res.get("pregen") or {}, res.get("screen") or {}, res.get("after") or {}
    checks = {
        "pregen_done": bool(p) and p.get("chunks") == p.get("total"),
        "no_force_loaded_after_pregen": p.get("force_loaded") == 0 and p.get("plugin_tickets") == 0,
        "screen_ok": bool(s) and "spawn_biome" in s and "land_frac_r64" in s,
        "no_force_loaded_after_screen": s.get("force_loaded") == 0 and a.get("force_loaded") == 0,
        "vanilla_forceload_query_none": bool(res.get("forceload_query")) and "No force loaded chunks" in res["forceload_query"],
        "seed_matches": str(seed) in (res.get("seed_cmd") or "") and f"seed={seed}" in (res.get("ready_line") or "")
                        and s.get("seed") == str(seed) and p.get("seed") == str(seed),
    }
    res["checks"] = checks
    res["ok"] = all(checks.values())
    (run / "tools_result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


def main() -> int:
    if os.environ.get("MCREC_LOCK_HELD") != "1":
        raise SystemExit("run me via test/run_live.sh (it takes BENCH/.paper_lock)")
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=["scripted", "observer", "tickcost", "tools", "fireguard", "all"])
    a = ap.parse_args()
    if not (REC / "build" / "McRec.jar").exists():
        raise SystemExit("build first: recorder/build.sh")
    todo = ["scripted", "observer", "tickcost", "tools", "fireguard"] if a.scenario == "all" else [a.scenario]
    rcs = {}
    for s in todo:
        print(f"===== {s}", flush=True)
        rcs[s] = globals()[f"scenario_{s}"]()
        print(f"===== {s}: {'PASS' if rcs[s] == 0 else 'FAIL'}", flush=True)
    return 0 if all(v == 0 for v in rcs.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
