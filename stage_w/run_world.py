"""World runner: K Mindcraft agents in a fresh copy of one pool world, until every agent has made N decisions.

  python stage_w/run_world.py --model haiku55_high_cache_noex --k 6 --world server/world_pool/p1/w0003 \
      --label base --stop-decisions 500 --server-dir <a Paper working copy, never server/live> [--dry-run]

Normally started by the overnight kit's campaign mode (research/optimization/overnight, `--plan campaign`) through
bench_wrappers.py `world`, which swaps the same module globals as for stage_b/run_stage_b.py (load_config, RAW,
LIVE_DIR, PROFILES_DIR, CLEAN_WORLD_DIR, the lms helpers, lmstudio_models, write_json, subprocess, conditions).
Mindcraft is started with exactly subprocess.Popen(["node", "main.js"], ...), which is how bench_wrappers hands
the API key to Mindcraft only.

Per run (one world x one condition = one cell; layout in recorder/INTERFACES.md section 1):
  preflight -> copy the pool world into the Paper folder (its sha256 is checked against world_meta.json) ->
  write recorder/mcrec_config.yml (JSON) -> start Paper with -Dmcrec.config=<that file> -> wait for "Done" and
  "[McRec] READY" (SETUP_ERROR, or no READY within --ready-timeout-s, ends the run as an error before any agent
  starts) -> compare the seed of the pool, of Paper's `seed` reply and of the recorder's stream_start (a mismatch is
  an error, also before any agent starts) -> `mcrec mark agents_start` -> start Mindcraft -> every 2 s: count
  decisions (common/decisions.py) and check Mindcraft, Paper, the recorder, STOP_REQUEST and --max-wall-s.
Stop: every agent has >= N decisions -> a normal loop exit, status "ok", stop.reason "decisions_reached". A
STOP_REQUEST file in the run folder (the kit's budget guard writes one; its text is the reason) or --max-wall-s ->
status "stopped: <reason>". Ctrl-C (SIGINT) -> "interrupted by user". The same `finally` block marks the stop in
the recorder, stops Mindcraft, ends the Flashback recordings, flushes the recorder, saves and stops Paper, and moves
world_final/, bots/ and the Flashback files into the run folder (moves, never deletes).

run_meta.json: everything run_stage_b.py records (conditions, condition_id, code, profiles, ...), "status":
"running" from the first write, plus the INTERFACES.md section 8 fields: world {pool_id, world_id, seed,
seed_reported, world_sha256} (seeds as strings), world_setup {requested, applied}, spawn_layout, recorder
{jar_sha256, config, counters}, stop {rule, count, n, reason, decisions_at_stop, t_decision_n}, campaign {...},
flashback {enabled, jar_sha256}. t_measure_start = t_mindcraft_start and t_measure_end = t_stop_begin, so
common/run_health.py and the kit's API ledger work unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import (CLEAN_WORLD_DIR, LIVE_DIR, PROFILES_DIR, RAW, ROOT, WORLD_DIRS, git_commit,  # noqa: E402,F401
                      git_short_patch_hash, java_major, lms_ps, lms_ps_json, lms_run, lmstudio_models, load_config,
                      node_version, now_stamp, on_ac_power, resolve_java, sha256_file, start_caffeinate, unique_dir,
                      write_json)
import conditions  # noqa: E402  (common/conditions.py: run_meta condition record)
import worldpool  # noqa: E402  (common/worldpool.py: seeds, world hashes, McRec console lines)
from decisions import RULES, DecisionTailer  # noqa: E402
from paper import PaperServer, TpsSampler  # noqa: E402
from sysmon import SysMon  # noqa: E402

RECORDS_CONDITIONS = True  # the overnight kit checks this before adding its own run_meta fields
STALL_S = 600   # an agent with no counted decision for this long (while the run goes on) is flagged in run_meta
DEFAULT_RECORDER_JAR = ROOT / "recorder" / "build" / "McRec.jar"
FLASHBACK_PLUGIN_DIR = "FlashbackServer"   # plugins/<this>/ (Zeffut/FlashbackServer: replays/, clips/, config.yml)
# Flashback Server config written before its first start: telemetry off (and no PostHog key or host, so nothing
# could be sent even if the flag were ignored), no automatic clips.
FLASHBACK_CONFIG = """# written by mc-capacity-bench stage_w/run_world.py: telemetry OFF, no clips
clips:
  window-seconds: 30
  auto-clip-on-death: false
telemetry:
  enabled: false
  posthog:
    host: "http://127.0.0.1:9"
    project-key: ""
"""


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def count_events(log_dir: Path, event: str) -> int:
    n = 0
    for f in Path(log_dir).glob("*.jsonl"):
        with open(f, "rb") as fh:
            for line in fh:
                if f'"event":"{event}"'.encode() in line or f'"event": "{event}"'.encode() in line:
                    n += 1
    return n


def stop_mindcraft(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:  # main.js spawns one child per agent; signal the whole process group
        os.killpg(proc.pid, signal.SIGINT)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=20)
        return
    except subprocess.TimeoutExpired:
        pass
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def load_json_arg(v: str | None):
    """A JSON value given inline or as a path to a JSON file (None stays None)."""
    if v is None or v == "":
        return None
    s = v.strip()
    if s.startswith(("{", "[")):
        return json.loads(s)
    return json.loads(Path(v).read_text())


def deep_merge(a: dict, b: dict) -> dict:
    out = json.loads(json.dumps(a or {}))
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = json.loads(json.dumps(v))
    return out


DEFAULT_SETUP = {"difficulty": "easy", "time_of_day": 0, "border": {"size": 512, "center": "spawn"},
                 "gamerules": {}, "spawn": {"layout": "ring", "radius": 30, "angle0_deg": 0, "respawn": "layout",
                                             "method": "spawn_event"}}


def recorder_config(run_id: str, seed: int, out_dir: Path, agents: list[str], setup: dict,
                    overrides: dict | None = None, observers: list[str] | None = None) -> dict:
    """The mcrec_config.yml of a run (INTERFACES.md section 2; JSON, which is valid YAML). expect_seed is a string."""
    cfg = {
        "enabled": True, "mode": "record", "run_id": run_id, "expect_seed": worldpool.seed_str(seed),
        "output": {"dir": str(Path(out_dir).resolve()), "flush_ms": 250, "queue_capacity": 200000},
        "players": {"agents": list(agents), "allow_regex": "^agent_\\d{2}$"},
        "observers": {"names": [], "spy_whispers": True, "allowed_commands": ["tp", "gamemode", "spectate"]},
        "sampling": {"pos_ticks": 5, "vitals_ticks": 20, "mobs_ticks": 20, "mob_radius": 32,
                     "items_on_ground": True, "inv_keyframe_s": 60, "stats_s": 60},
        "record": {"blocks": True, "containers": True, "items": True, "combat": True, "chat": True, "commands": True,
                   "inventory": True, "crafting": True, "explosions": True, "signs": True, "text_max": 2000},
        "map": {"enabled": True, "radius_blocks": 320, "max_snapshots_per_tick": 4, "min_tick_remaining_ms": 10,
                "refresh_dirty_s": 60},
        "setup": json.loads(json.dumps(setup)),
    }
    ov = dict(overrides or {})
    for k in ("enabled", "mode", "run_id", "expect_seed", "output", "setup"):
        ov.pop(k, None)   # the runner owns these
    if "players" in ov:   # the agent list is the run's; only allow_regex may be overridden
        ov["players"] = {k: v for k, v in ov["players"].items() if k == "allow_regex"}
    cfg = deep_merge(cfg, ov)
    if observers:
        cfg["observers"]["names"] = list(dict.fromkeys([*cfg["observers"].get("names", []), *observers]))
    return cfg


def first_records(events: Path, types: set[str], timeout_s: float = 5.0, max_lines: int = 2000) -> dict:
    """The first record of each type in `types` from the recorder's events.jsonl (waits for the writer)."""
    found: dict = {}
    t_end = time.time() + timeout_s
    while True:
        if events.exists():
            with open(events, "rb") as fh:
                for i, raw in enumerate(fh):
                    if i >= max_lines or not raw.endswith(b"\n"):
                        break
                    try:
                        rec = json.loads(raw)
                    except ValueError:
                        continue
                    if rec.get("type") in types and rec["type"] not in found:
                        found[rec["type"]] = rec
        if set(found) >= types or time.time() >= t_end:
            return found
        time.sleep(0.25)


class ConsoleWatch:
    """McRec lines, Paper's seed reply, agent joins and Flashback saves, from the Paper console."""

    def __init__(self):
        self.lock = threading.Lock()
        self.ready: dict | None = None
        self.setup_error = None
        self.write_error = None
        self.seed_reply: int | None = None
        self.status: dict | None = None
        self.joins: list[str] = []
        self.fb_saved: list[str] = []
        self.fb_other: list[str] = []
        self.ev_ready = threading.Event()
        self.ev_setup_error = threading.Event()
        self.ev_seed = threading.Event()
        self.ev_status = threading.Event()

    def __call__(self, line: str) -> None:
        p = worldpool.parse_mcrec(line)
        with self.lock:
            if p:
                kind, payload = p
                if kind == "READY":
                    self.ready = payload
                    self.ev_ready.set()
                elif kind == "SETUP_ERROR":
                    self.setup_error = payload
                    self.ev_setup_error.set()
                elif kind == "WRITE_ERROR" and self.write_error is None:
                    self.write_error = payload or "WRITE_ERROR"
                elif kind == "STATUS":
                    self.status = payload
                    self.ev_status.set()
            m = worldpool.SEED_REPLY_RE.search(line)
            if m and "[McRec]" not in line:
                self.seed_reply = int(m.group(1))
                self.ev_seed.set()
            j = worldpool.JOIN_RE.search(line)
            if j:
                self.joins.append(j.group(1))
            if "Saved replay" in line and FLASHBACK_PLUGIN_DIR in line or "Saved replay on disable" in line:
                self.fb_saved.append(line)
            # the plugin's replies to a `replay stop` that saves nothing, and its failed writes
            if " was not being recorded" in line or "Unknown player: " in line or "Failed to write replay" in line:
                self.fb_other.append(line)

    def take_joins(self) -> list[str]:
        with self.lock:
            out, self.joins = self.joins, []
            return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--world", required=True, help="pool world folder (server/world_pool/<pool>/wNNNN)")
    ap.add_argument("--label", default="", help="condition name (the cell is <world_id>__<label>)")
    ap.add_argument("--cell", default=None, help="run folder name (default <world_id>__<label>)")
    ap.add_argument("--condition", default=None, help="free-text condition label for run_meta (default --label)")
    ap.add_argument("--setup", default=None, help="world setup JSON (inline or file), INTERFACES.md section 2 'setup'")
    ap.add_argument("--recorder-jar", default=str(DEFAULT_RECORDER_JAR))
    ap.add_argument("--recorder-config", default=None, help="JSON (inline or file) merged into mcrec_config.yml "
                    "(sampling, record, map, observers, players.allow_regex); the runner owns run_id, seed, output, "
                    "agents and setup")
    ap.add_argument("--observers", default="", help="comma list of hidden observer names")
    ap.add_argument("--no-recorder", action="store_true", help="testing only: start Paper without -Dmcrec.config")
    ap.add_argument("--stop-decisions", type=int, default=None, help="N decisions per agent (default: bench.config "
                    "targets.decisions_per_agent_per_world)")
    ap.add_argument("--count", default="non_empty", choices=list(RULES))
    ap.add_argument("--max-wall-s", type=float, default=9000, help="stop after this many seconds of agent time")
    ap.add_argument("--campaign-meta", default=None, help="JSON (inline or file): campaign_id, condition, batch, attempt")
    ap.add_argument("--flashback-jar", default=None, help="Flashback Server plugin jar (records every agent)")
    ap.add_argument("--flashback-segment-min", type=float, default=15, help="restart each Flashback recording this "
                    "often (the plugin keeps a whole recording in memory until it stops)")
    ap.add_argument("--ready-timeout-s", type=float, default=60, help="wait this long after Done for [McRec] READY")
    ap.add_argument("--server-dir", default=None, help="Paper working directory (standalone use; the kit sets it)")
    ap.add_argument("--out-root", default=None, help="parent of worlds/<cell>/ (standalone use; the kit sets it)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    global LIVE_DIR, RAW
    if a.server_dir:
        LIVE_DIR = Path(a.server_dir).resolve()
    if a.out_root:
        RAW = Path(a.out_root).resolve()

    cfg = load_config()
    mc, srv_cfg, lm = cfg["mindcraft"], cfg["server"], cfg["lmstudio"]
    mcfg = cfg["models"][a.model]
    world_src = Path(a.world).resolve()
    try:
        wmeta = worldpool.read_world_meta(world_src)
    except (OSError, ValueError) as e:
        wmeta = {"error": f"{type(e).__name__}: {e}"}
    world_id = wmeta.get("world_id") or world_src.name
    pool_seed = worldpool.seed_int(wmeta.get("seed"))
    # conditions.world.seed comes from cfg.server.seed: the pool world's seed (the kit sets the same)
    if pool_seed is not None:
        cfg["server"]["seed"] = worldpool.seed_str(pool_seed)
    label = a.label or "run"
    cell = a.cell or f"{world_id}__{label}"
    n_stop = a.stop_decisions if a.stop_decisions is not None else int(cfg["targets"]["decisions_per_agent_per_world"])
    setup = deep_merge(DEFAULT_SETUP, load_json_arg(a.setup) or {})
    rec_over = load_json_arg(a.recorder_config) or {}
    observers = [x.strip() for x in a.observers.split(",") if x.strip()]
    campaign_meta = load_json_arg(a.campaign_meta)
    use_rec = not a.no_recorder
    rec_jar = Path(a.recorder_jar).resolve() if use_rec else None
    fb_jar = Path(a.flashback_jar).resolve() if a.flashback_jar else None

    mc_dir = ROOT / mc["dir"]
    prof_dir = PROFILES_DIR / a.model
    profiles = [str(prof_dir / f"{mc['agent_name_prefix']}{i:02d}.json") for i in range(1, a.k + 1)]
    agent_names = [Path(p).stem for p in profiles]
    plan = {"run": cell, "model": a.model, "identifier": mcfg["identifier"], "k": a.k, "world": str(world_src),
            "world_id": world_id, "pool_id": wmeta.get("pool_id"), "label": label, "stop_decisions": n_stop,
            "count": a.count, "max_wall_s": a.max_wall_s, "recorder": use_rec, "flashback": bool(fb_jar),
            "profiles": profiles}

    # ---------------- preflight ----------------
    problems = []
    java = resolve_java(cfg)
    if not java:
        problems.append(f"no Java >= {srv_cfg['java_min']}")
    nv = node_version()
    if not nv or not nv.startswith("22."):
        problems.append(f"node {nv} (need Node 22 >= {mc['node_min']})")
    if not (mc_dir / "src" / "bench" / "bench_log.js").exists():
        problems.append(f"{mc_dir} missing or bench patch not applied (run setup/install_mindcraft.sh)")
    if not (LIVE_DIR / srv_cfg["paper_jar"]).exists():
        problems.append(f"Paper jar missing in {LIVE_DIR}")
    if "error" in wmeta:
        problems.append(f"{world_src}/world_meta.json: {wmeta['error']}")
    elif not (wmeta.get("screen") or {}).get("pass"):
        problems.append(f"{world_src} did not pass the pool screening")
    if not (world_src / "world").is_dir():
        problems.append(f"no world/ in {world_src}")
    if pool_seed is None:
        problems.append(f"{world_src}/world_meta.json has no seed")
    if n_stop < 1:
        problems.append("--stop-decisions must be >= 1")
    if not 1 <= a.k <= int(mc.get("max_agents", 10)):
        problems.append(f"--k must be 1..{mc.get('max_agents', 10)}")
    for p in profiles:
        if not Path(p).exists():
            problems.append(f"profile missing: {p}")
    for d in WORLD_DIRS:
        if (LIVE_DIR / d).exists():
            problems.append(f"leftover world in {LIVE_DIR / d} (previous run crashed?) - move it aside")
    if LIVE_DIR.resolve() == (ROOT / "server" / "live").resolve() and (use_rec or fb_jar):
        problems.append("the world runner installs plugins into its Paper folder; give it a copy with --server-dir "
                        "(never server/live)")
    if use_rec and not rec_jar.exists():
        problems.append(f"recorder jar missing: {rec_jar} (or --no-recorder for testing)")
    if fb_jar and not fb_jar.exists():
        problems.append(f"Flashback jar missing: {fb_jar}")
    for port in (int(srv_cfg["properties"]["server-port"]), int(mc["mindserver_port"])):
        if not port_free(port):
            problems.append(f"port {port} busy")
    snap = lmstudio_models(lm["base_url"])
    ids = [m.get("id") for m in (snap.get("openai_models") or {}).get("data", [])] \
        if isinstance(snap.get("openai_models"), dict) else []
    if mcfg["identifier"] not in ids:
        problems.append(f"LM Studio does not list '{mcfg['identifier']}' at {lm['base_url']}")
    other = [k for k, m in cfg["models"].items() if k != a.model and m.get("identifier") in ids]
    if other:
        problems.append(f"another bench model is also loaded ({other}); unload it so only one model is resident")
    if on_ac_power() is False:
        problems.append("running on battery - plug in power")
    if all(Path(p).exists() for p in profiles) and (mc_dir / "profiles" / "defaults" / "_default.json").exists():
        problems += conditions.profile_problems(cfg, a.model, mc_dir, profiles)

    settings = dict(mc["settings_overrides"])
    settings["port"] = int(srv_cfg["properties"]["server-port"])
    settings["mindserver_port"] = int(mc["mindserver_port"])
    record_env = {**os.environ, "PROFILES": json.dumps(profiles)}
    print(json.dumps({**plan, "setup": setup, "observers": observers}, indent=2))
    if problems:
        print("\nPREFLIGHT PROBLEMS:\n  - " + "\n  - ".join(problems))
        if not a.dry_run:
            return 1
    if a.dry_run:
        print("\n(dry run: nothing started)")
        return 0

    caff = start_caffeinate()
    run_dir = unique_dir(RAW / "worlds" / cell)
    mc_log_dir = run_dir / "mindcraft"
    mc_log_dir.mkdir()
    rec_dir = run_dir / "recorder"
    rec_dir.mkdir()
    print(f"run folder: {run_dir}")

    for nm in agent_names:   # leftover bot memory from an earlier crash -> archive, never reuse
        bd = mc_dir / "bots" / nm
        if bd.exists():
            dest = RAW / "_orphaned_bots" / now_stamp() / nm
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(bd), str(dest))
            print(f"  moved leftover {bd} -> {dest}")

    # fresh copy of the pool world (the pool itself is never written to)
    for d in WORLD_DIRS:
        if (world_src / d).exists():
            shutil.copytree(world_src / d, LIVE_DIR / d, ignore=shutil.ignore_patterns("session.lock"))
    world_sha = worldpool.tree_sha256(LIVE_DIR)

    # plugins: the recorder (and Flashback) jars in the Paper folder must be the ones given
    plugins = LIVE_DIR / "plugins"
    plugins.mkdir(exist_ok=True)
    rec_sha = None
    if use_rec:
        rec_sha = sha256_file(rec_jar)
        inst = plugins / "McRec.jar"
        if not inst.exists() or sha256_file(inst) != rec_sha:
            if inst.exists():
                shutil.move(str(inst), str(run_dir / f"McRec.jar.replaced_{now_stamp()}"))
            shutil.copy2(rec_jar, inst)
    fb_sha = None
    fb_dir = plugins / FLASHBACK_PLUGIN_DIR
    fb_before: set[str] = set()
    if fb_jar:
        fb_sha = sha256_file(fb_jar)
        inst = plugins / fb_jar.name
        if not inst.exists() or sha256_file(inst) != fb_sha:
            shutil.copy2(fb_jar, inst)
        fb_dir.mkdir(exist_ok=True)
        cfgp = fb_dir / "config.yml"
        if not cfgp.exists() or cfgp.read_text() != FLASHBACK_CONFIG:
            if cfgp.exists():
                shutil.move(str(cfgp), str(fb_dir / f"config.yml.replaced_{now_stamp()}"))
            cfgp.write_text(FLASHBACK_CONFIG)
        fb_before = {str(p) for p in fb_dir.rglob("*.flashback")}

    rcfg = None
    rcfg_path = rec_dir / "mcrec_config.yml"
    if use_rec:
        rcfg = recorder_config(cell, pool_seed, rec_dir, agent_names, setup, rec_over, observers)
        rcfg_path.write_text(json.dumps(rcfg, indent=1) + "\n")

    meta = {
        "plan": plan, "run_name": cell, "k": a.k, "model": a.model, "status": "running", "started": time.time(),
        "config_snapshot": cfg, "mindcraft_commit": git_commit(mc_dir), "bench_patch_sha256_16": git_short_patch_hash(),
        "node": nv, "java": java, "java_major": java_major(java), "settings_json": settings,
        "self_prompt": mc["self_prompt"], "keep_alive": mc["keep_alive"],
        "lmstudio_models": snap, "lms_ps": lms_ps(), "concurrency_setting_as_recorded": lm.get("concurrency_setting_as_recorded"),
        "world": {"pool_id": wmeta.get("pool_id"), "world_id": world_id, "seed": worldpool.seed_str(pool_seed),
                  "seed_reported": None, "world_sha256": world_sha, "pool_tree_sha256": wmeta.get("tree_sha256"),
                  "sha_matches_pool": world_sha == wmeta.get("tree_sha256"), "source": str(world_src),
                  "screen": wmeta.get("screen")},
        "world_setup": {"requested": setup, "applied": None},
        "spawn_layout": None,
        "recorder": {"enabled": use_rec, "jar_sha256": rec_sha, "config": rcfg,
                     "config_path": str(rcfg_path) if use_rec else None, "counters": None},
        "stop": {"rule": "decisions_per_agent", "count": a.count, "n": n_stop, "max_wall_s": a.max_wall_s,
                 "reason": None, "decisions_at_stop": None, "t_decision_n": None},
        "campaign": campaign_meta,
        "flashback": {"enabled": bool(fb_jar), "jar_sha256": fb_sha, "jar": str(fb_jar) if fb_jar else None,
                      "segment_min": a.flashback_segment_min if fb_jar else None},
    }
    try:  # every condition of the run (recording must never stop a run)
        meta.update(conditions.collect_conditions(
            cfg, a.model, mc_dir, settings, profiles, label=a.condition or label, bench_root=ROOT,
            tick_rate=20, env=record_env, lms_ps_json=lms_ps_json, lms_run=lms_run))
        meta["profiles_used"] = conditions.keep_profile_copies(profiles, run_dir / "profiles_used")
    except Exception as e:  # noqa: BLE001
        meta["conditions_error"] = f"{type(e).__name__}: {e}"
    meta["status"] = "running"
    write_json(run_dir / "run_meta.json", meta)

    extra_jvm = [f"-Dmcrec.config={rcfg_path.resolve()}"] if use_rec else []
    server = PaperServer(LIVE_DIR, java, srv_cfg["paper_jar"], srv_cfg["xms"], srv_cfg["xmx"],
                         run_dir / "server_console.log", extra_jvm=extra_jvm)
    watch = ConsoleWatch()
    server.add_listener(watch)
    sysmon = SysMon(run_dir / "sys_stats.csv", cfg["sysmon_interval_s"])
    sysmon.start()
    tps = None
    mind = None
    tailer = DecisionTailer(mc_log_dir, a.count)
    status, stop_reason = "running", None
    at_stop: dict | None = None
    fb_recording: dict[str, float] = {}   # agent -> time its current Flashback recording started
    fb_log: list[dict] = []

    def fb_start(name: str) -> None:
        server.command(f"replay start players {name}")
        fb_recording[name] = time.time()
        fb_log.append({"t": time.time(), "agent": name, "action": "start"})

    def fb_stop(name: str) -> None:
        server.command(f"replay stop players {name}")
        fb_recording.pop(name, None)
        fb_log.append({"t": time.time(), "agent": name, "action": "stop"})

    try:
        server.start()
        if not server.wait_ready(srv_cfg["ready_timeout_s"]):
            raise RuntimeError("Paper did not report Done in time (see server_console.log)")
        if use_rec:
            t_end = time.time() + a.ready_timeout_s
            while not watch.ev_ready.is_set() and not watch.ev_setup_error.is_set() and time.time() < t_end:
                time.sleep(0.2)
            if watch.setup_error is not None:
                raise RuntimeError(f"recorder SETUP_ERROR {json.dumps(watch.setup_error)[:600]}")
            if not watch.ev_ready.is_set():
                raise RuntimeError(f"recorder did not print READY within {a.ready_timeout_s:g} s after Done")
        print("server ready" + (f"; recorder READY (setup_sha {watch.ready.get('setup_sha')})" if use_rec else ""))
        server.command("seed")
        watch.ev_seed.wait(15)
        firsts = first_records(rec_dir / "events.jsonl", {"stream_start", "setup_applied"}) if use_rec else {}
        plugin_seed = worldpool.seed_int((firsts.get("stream_start") or {}).get("seed")) if use_rec else None
        ready_seed = worldpool.seed_int((watch.ready or {}).get("seed")) if use_rec else None
        seeds = {"pool": worldpool.seed_str(pool_seed), "paper": worldpool.seed_str(watch.seed_reply),
                 "plugin_stream_start": worldpool.seed_str(plugin_seed), "plugin_ready": worldpool.seed_str(ready_seed)}
        reported = watch.seed_reply if watch.seed_reply is not None else plugin_seed
        meta["world"]["seed_reported"] = worldpool.seed_str(reported)
        meta["world"]["seed_check"] = seeds
        others = [v for k, v in seeds.items() if k != "pool" and v is not None]
        meta["world"]["seeds_agree"] = bool(others) and all(v == seeds["pool"] for v in others) \
            and (not use_rec or (seeds["plugin_stream_start"] is not None and seeds["paper"] is not None))
        if use_rec:
            sa = firsts.get("setup_applied")
            applied = {k: v for k, v in (sa or {}).items() if k not in ("t", "tick", "seq", "type")} if sa else None
            meta["world_setup"]["applied"] = applied
            meta["spawn_layout"] = (applied or {}).get("spawn")
            meta["recorder"]["stream_start"] = {k: v for k, v in (firsts.get("stream_start") or {}).items()
                                                if k not in ("t", "tick", "seq", "type")}
            meta["recorder"]["ready"] = watch.ready
        else:
            meta["spawn_layout"] = {"requested": setup.get("spawn"), "note": "no recorder: the setup was not applied "
                                    "(vanilla spawn, server.properties difficulty, no border)"}
        write_json(run_dir / "run_meta.json", meta)
        if not meta["world"]["seeds_agree"]:
            raise RuntimeError(f"seed mismatch or unreadable: {json.dumps(seeds)} (pool world {world_id})")
        if use_rec and meta["world_setup"]["applied"] is None:
            raise RuntimeError("recorder printed READY but events.jsonl has no setup_applied record")

        tps = TpsSampler(server, run_dir / "server_tps.csv", cfg["tps_interval_s"])
        tps.start()

        env = dict(os.environ)
        env.update({
            "SETTINGS_JSON": json.dumps(settings),
            "PROFILES": json.dumps(profiles),
            "BENCH_LOG_DIR": str(mc_log_dir),
            "BENCH_SELF_PROMPT": mc["self_prompt"],
            "BENCH_KEEP_ALIVE": "1" if mc["keep_alive"] else "0",
            "BENCH_CAPTURE_PROMPTS": "0",
            "BENCH_CONTEXT_TOKENS": str(lm["context_length"]) if lm.get("enforce_context_limit") else "0",
            "BENCH_CHARS_PER_TOKEN_FLOOR": str(lm.get("prompt_chars_per_token_floor", 3.0)),
            "MINDCRAFT_BIND_HOST": "127.0.0.1",
        })
        if use_rec:
            server.command("mcrec mark agents_start " + json.dumps({"k": a.k, "agents": agent_names, "cell": cell},
                                                                   separators=(",", ":")))
        mc_console = open(run_dir / "mindcraft_console.log", "a")
        mind = subprocess.Popen(["node", "main.js"], cwd=mc_dir, env=env, stdout=mc_console, stderr=subprocess.STDOUT,
                                start_new_session=True)
        t0 = time.time()
        meta.update({"t_mindcraft_start": t0, "t_measure_start": t0})
        write_json(run_dir / "run_meta.json", meta)
        print(f"mindcraft started with {a.k} agents; stop when each has {n_stop} decisions ({a.count}) or after "
              f"{a.max_wall_s:g} s (by ~{time.strftime('%H:%M', time.localtime(t0 + a.max_wall_s))})")

        last_print = 0.0
        stalled: dict[str, float] = {}
        while True:
            time.sleep(2)
            if mind.poll() is not None:
                status, stop_reason = f"mindcraft exited early (code {mind.returncode})", "mindcraft_exited"
                break
            if not server.alive():
                status, stop_reason = "server exited early", "server_exited"
                break
            if watch.write_error is not None:
                status, stop_reason = f"error: recorder WRITE_ERROR {str(watch.write_error)[:300]}", "recorder_write_error"
                break
            if fb_jar:
                for nm in watch.take_joins():
                    if nm in agent_names:
                        if nm in fb_recording:
                            fb_recording.pop(nm, None)   # the old recording ended with the quit
                        fb_start(nm)
                for nm, ts in list(fb_recording.items()):
                    if time.time() - ts >= a.flashback_segment_min * 60:
                        fb_stop(nm)
                        fb_start(nm)
                        break   # one restart per 2 s pass: each start encodes a snapshot on the server thread
                                # (a tick spike of tens of ms), so the agents' restarts are spread out
            tailer.poll()
            if tailer.all_reached(agent_names, n_stop):
                status, stop_reason = "ok", "decisions_reached"
                break
            sr = run_dir / "STOP_REQUEST"
            if sr.exists():
                why = (sr.read_text(errors="replace").strip().splitlines() or ["stop_request"])[0][:80] or "stop_request"
                why = re.sub(r"[^A-Za-z0-9_.:-]+", "_", why)
                status, stop_reason = f"stopped: {why}", why
                break
            if time.time() - t0 >= a.max_wall_s:
                status, stop_reason = "stopped: max_wall", "max_wall"
                break
            if time.time() - last_print >= 60:
                last_print = time.time()
                for nm in agent_names:   # an agent Mindcraft did not restart (two exits within 10 s, or exit code 0)
                    ts = tailer.times.get(nm) or []
                    last = max(ts[-1] if ts else t0, t0)
                    if time.time() - last > STALL_S and nm not in stalled:
                        stalled[nm] = time.time()
                        print(f"  ! {nm}: no decision for {STALL_S // 60} min (lost agent?); the run goes on until "
                              f"--max-wall-s")
                    elif time.time() - last <= STALL_S:
                        stalled.pop(nm, None)
                meta["stop"]["stalled_agents"] = sorted(stalled)
                c = {nm: tailer.count(nm) for nm in agent_names}
                print(f"  [{time.strftime('%H:%M:%S')}] decisions ({a.count}) {c}; min {min(c.values())}/{n_stop}; "
                      f"{count_events(mc_log_dir, 'llm_call')} LLM calls so far")
    except KeyboardInterrupt:
        status, stop_reason = "interrupted by user", "sigint"
        print("\ninterrupted - shutting down cleanly...")
    except Exception as e:  # noqa: BLE001
        status, stop_reason = f"error: {e}", "error"
        print(f"✗ {status}")
    finally:
        t_stop = time.time()
        meta["t_stop_begin"] = t_stop
        if "t_mindcraft_start" in meta:
            meta["t_measure_end"] = t_stop
        try:
            tailer.poll()
        except Exception:  # noqa: BLE001
            pass
        at_stop = {nm: tailer.count(nm) for nm in agent_names}
        t_n = tailer.t_reached(n_stop)
        if use_rec and server.alive():
            server.command("mcrec mark stop " + json.dumps({"reason": stop_reason, "status": status,
                                                            "decisions": at_stop}, separators=(",", ":")))
        if fb_jar and server.alive():
            # the plugin writes a stopped recording on an async thread: wait (up to 120 s) until every agent's stop
            # has an answer (its "Saved replay" line, or "not being recorded" / "Unknown player" / "Failed to write")
            # before Mindcraft and Paper stop, so no replay is cut off by the shutdown
            stopping = list(fb_recording)
            seen0 = (len(watch.fb_saved), len(watch.fb_other))
            t_w = time.time()
            for nm in stopping:
                fb_stop(nm)

            def fb_answered() -> set[str]:
                with watch.lock:
                    new = watch.fb_saved[seen0[0]:] + watch.fb_other[seen0[1]:]
                return {nm for nm in stopping if any(f"/{nm}-" in ln or f" {nm} " in f"{ln} " for ln in new)}
            while set(stopping) - fb_answered() and time.time() - t_w < 120 and server.alive():
                time.sleep(0.5)
            meta["flashback"]["final_stop"] = {"agents": stopping, "wait_s": round(time.time() - t_w, 1),
                                               "unanswered": sorted(set(stopping) - fb_answered())}
        if mind is not None:
            stop_mindcraft(mind)
        if tps is not None:
            tps.stop()
        if use_rec and server.alive():
            server.command("mcrec mark agents_stopped")
            watch.ev_status.clear()
            server.command("mcrec flush")
            watch.ev_status.wait(5)
        rc = server.save_and_stop(srv_cfg["stop_timeout_s"]) if server.proc else None
        sysmon.stop()
        wf = run_dir / "world_final"      # archive final world + bot memory (moves, never deletes)
        wf.mkdir(exist_ok=True)
        for d in WORLD_DIRS:
            if (LIVE_DIR / d).exists():
                shutil.move(str(LIVE_DIR / d), str(wf / d))
        bots_out = run_dir / "bots"
        for nm in agent_names:
            bd = mc_dir / "bots" / nm
            if bd.exists():
                bots_out.mkdir(exist_ok=True)
                shutil.move(str(bd), str(bots_out / nm))
        fb_files = []
        if fb_jar and fb_dir.is_dir():
            dest = run_dir / "flashback"
            for p in sorted(fb_dir.rglob("*.flashback")):
                if str(p) in fb_before:
                    continue
                dest.mkdir(exist_ok=True)
                tgt = dest / p.relative_to(fb_dir)
                tgt.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(tgt))
                fb_files.append(str(tgt.relative_to(run_dir)))
        if fb_jar:
            meta["flashback"].update({"files": fb_files, "log": fb_log, "saved_lines": len(watch.fb_saved)})
        counters = None
        st = rec_dir / "recorder_status.json"
        if st.exists():
            try:
                counters = json.loads(st.read_text())
            except ValueError:
                counters = {"error": "recorder_status.json does not parse"}
        meta["recorder"]["counters"] = counters
        meta["stop"]["last_decision_t"] = {nm: (tailer.times.get(nm) or [None])[-1] for nm in agent_names}
        meta["stop"].update({"reason": stop_reason, "decisions_at_stop": at_stop, "t_decision_n": t_n,
                             "agents_reached": sorted(t_n), "decisions_final": {nm: tailer.count(nm) for nm in agent_names},
                             "bad_lines": tailer.bad_lines})
        meta.update({"t_end": time.time(), "status": status, "server_exit_code": rc})
        try:  # other work may edit the tree while a run is going: record whether the code changed under the run
            meta.update(conditions.code_at_end(meta, mc_dir))
            meta["embedding_cache_at_end"] = conditions.embedding_cache_state(mc_dir, record_env)
        except Exception as e:  # noqa: BLE001
            meta["code_at_end"] = {"error": f"{type(e).__name__}: {e}"}
        write_json(run_dir / "run_meta.json", meta)
        if caff:
            caff.terminate()
    print(f"done: {status} (stop reason {stop_reason}; decisions at stop {at_stop}). results in {run_dir}")
    return 0 if status == "ok" else (3 if status.startswith("stopped:") else 1)


if __name__ == "__main__":
    sys.exit(main())
