"""Stage B runner: K real Mindcraft agents in a fresh copy of the seeded world.

  python stage_b/run_stage_b.py --model qwen36 --k 3                       # 5 min warm-up + 30 min measured
  python stage_b/run_stage_b.py --model qwen36 --k 10 --tick-rate 5        # Stage C
  python stage_b/run_stage_b.py --model qwen36 --k 1 --warmup 0 --measure 300 --capture-prompts 5 --label capture
  python stage_b/run_stage_b.py --model qwen36 --k 3 --dry-run             # print the plan, start nothing

Per run it: checks LM Studio + ports, copies the clean world into server/live, starts Paper, waits for "Done",
optionally sets /tick rate, starts sysmon + spark TPS sampling, starts Mindcraft with K profiles (bench hooks on),
runs warm-up + measure, stops Mindcraft, then `save-all flush` + `stop`, and MOVES the final world and the bots'
memory folders into the run folder. Output: results/raw/stageB/<model>_K<k>[_tick<r>][_<label>]/
Nothing is deleted.

run_meta.json records every condition of the run (common/conditions.py; QUESTIONS.md Q20): the effective Mindcraft
settings (settings.js defaults + bench overrides) with the effective value of every extended_commands sub-setting and
of the tree's gate functions, the prompts/examples/modes the profiles give, the model and its LM Studio load flags,
the world, a condition_id, the code (git state, a content hash of the Mindcraft tree at start and at end, dependency
versions, bench file hashes) with a code_id, the profiles' sha256 (copies in profiles_used/), and the shared
embedding cache before and after. --condition adds a free-text label. Preflight refuses profiles that no longer match
what setup/gen_profiles.py would write (e.g. a stale static_first prompt copy), and a --capture-prompts run while
stage_a/templates/<model>/ still holds templates (move them to stage_a/templates_archive/ first).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import (CLEAN_WORLD_DIR, LIVE_DIR, PROFILES_DIR, RAW, ROOT, WORLD_DIRS, git_commit,  # noqa: E402
                      git_short_patch_hash, java_major, lms_ps, lms_ps_json, lms_run, lmstudio_models, load_config,
                      node_version, now_stamp, on_ac_power, resolve_java, start_caffeinate, unique_dir, write_json)
import conditions  # noqa: E402  (common/conditions.py: run_meta condition record)
from paper import PaperServer, TpsSampler  # noqa: E402
from sysmon import SysMon  # noqa: E402

RECORDS_CONDITIONS = True  # the overnight kit checks this before adding its own run_meta fields


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def count_events(log_dir: Path, event: str, purpose: str | None = None) -> int:
    n = 0
    for f in log_dir.glob("*.jsonl"):
        with open(f) as fh:
            for line in fh:
                if f'"event": "{event}"' not in line and f'"event":"{event}"' not in line:
                    continue
                if purpose and f'"purpose":"{purpose}"' not in line and f'"purpose": "{purpose}"' not in line:
                    continue
                n += 1
    return n


def stop_mindcraft(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    # main.js spawns one child per agent; signal the whole process group
    try:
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--warmup", type=int, default=None, help="seconds (default from config)")
    ap.add_argument("--measure", type=int, default=None, help="seconds (default from config)")
    ap.add_argument("--tick-rate", type=float, default=None)
    ap.add_argument("--capture-prompts", type=int, default=0, help="dump first N full prompts per agent (for Stage A templates)")
    ap.add_argument("--label", default="")
    ap.add_argument("--condition", default="", help="free-text label of the experimental condition (run_meta condition_label)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    cfg = load_config()
    mc, sb, srv_cfg, lm = cfg["mindcraft"], cfg["stage_b"], cfg["server"], cfg["lmstudio"]
    mcfg = cfg["models"][a.model]
    warmup = sb["warmup_s"] if a.warmup is None else a.warmup
    measure = sb["measure_s"] if a.measure is None else a.measure
    tick_rate = sb["tick_rate"] if a.tick_rate is None else a.tick_rate
    mc_dir = ROOT / mc["dir"]
    prof_dir = PROFILES_DIR / a.model
    profiles = [str(prof_dir / f"{mc['agent_name_prefix']}{i:02d}.json") for i in range(1, a.k + 1)]
    agent_names = [Path(p).stem for p in profiles]

    name = f"{a.model}_K{a.k}" + (f"_tick{int(tick_rate)}" if tick_rate != 20 else "") + (f"_{a.label}" if a.label else "")
    plan = {"run": name, "model": a.model, "identifier": mcfg["identifier"], "k": a.k, "warmup_s": warmup,
            "measure_s": measure, "tick_rate": tick_rate, "profiles": profiles}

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
        problems.append("Paper jar missing (setup/prepare_server.py --download)")
    if not (CLEAN_WORLD_DIR / "world").exists():
        problems.append("clean world missing (setup/prepare_server.py --generate-world)")
    for p in profiles:
        if not Path(p).exists():
            problems.append(f"profile missing: {p} (setup/gen_profiles.py)")
    for d in WORLD_DIRS:
        if (LIVE_DIR / d).exists():
            problems.append(f"leftover world in {LIVE_DIR / d} (previous run crashed?) — move it aside")
    for port in (int(srv_cfg["properties"]["server-port"]), int(mc["mindserver_port"])):
        if not port_free(port):
            problems.append(f"port {port} busy")
    snap = lmstudio_models(lm["base_url"])
    ids = [m.get("id") for m in (snap.get("openai_models") or {}).get("data", [])] if isinstance(snap.get("openai_models"), dict) else []
    if mcfg["identifier"] not in ids:
        problems.append(f"LM Studio does not list '{mcfg['identifier']}' at {lm['base_url']} (load it with that --identifier)")
    other = [k for k, m in cfg["models"].items() if k != a.model and m["identifier"] in ids]
    if other:
        problems.append(f"another bench model is also loaded ({other}); unload it so only one model is resident")
    if on_ac_power() is False:
        problems.append("running on battery — plug in power")
    # static_first profiles carry a frozen copy of the conversing prompt, default-order ones inherit the tree's
    # _default.json: a prompt edit (or a modes change in bench.config.json) reaches them only after gen_profiles.py
    if all(Path(p).exists() for p in profiles) and (mc_dir / "profiles" / "defaults" / "_default.json").exists():
        problems += conditions.profile_problems(cfg, a.model, mc_dir, profiles)
    # a capture adds files to stage_a/templates/<model>/; templates already there may come from another setup (those
    # from before 2026-11-25 are the old setup), and Stage A would then mix both
    tpl_dest = ROOT / "stage_a" / "templates" / a.model
    old_tpl = sorted(tpl_dest.glob("*.json")) if a.capture_prompts and tpl_dest.is_dir() else []
    if old_tpl:
        problems.append(f"{tpl_dest} already has {len(old_tpl)} templates; move them to "
                        f"stage_a/templates_archive/<a new folder>/ before capturing (never delete them), so Stage A "
                        "does not mix prompts of different setups")

    settings = dict(mc["settings_overrides"])
    settings["port"] = int(srv_cfg["properties"]["server-port"])
    settings["mindserver_port"] = int(mc["mindserver_port"])
    # the environment Mindcraft gets (main.js also reads PROFILES etc. from it), for the run record
    record_env = {**os.environ, "PROFILES": json.dumps(profiles)}
    print(json.dumps(plan, indent=2))
    if a.dry_run and (mc_dir / "settings.js").exists():
        eff = conditions.effective_settings(mc_dir, settings, record_env)
        print("effective sub-settings: " + json.dumps(eff.get("sub_settings") or eff.get("error")))
        print("gates on: " + json.dumps(eff.get("gates_on")))
    if problems:
        print("\nPREFLIGHT PROBLEMS:\n  - " + "\n  - ".join(problems))
        if not a.dry_run:
            return 1
    if a.dry_run:
        print("\n(dry run: nothing started)")
        return 0

    caff = start_caffeinate()
    run_dir = unique_dir(RAW / "stageB" / name)
    mc_log_dir = run_dir / "mindcraft"
    mc_log_dir.mkdir()
    print(f"run folder: {run_dir}")

    # leftover bot memory from an earlier crash -> archive, never reuse
    for nm in agent_names:
        bd = mc_dir / "bots" / nm
        if bd.exists():
            dest = RAW / "_orphaned_bots" / now_stamp() / nm
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(bd), str(dest))
            print(f"  moved leftover {bd} -> {dest}")

    # fresh world copy
    for d in WORLD_DIRS:
        if (CLEAN_WORLD_DIR / d).exists():
            shutil.copytree(CLEAN_WORLD_DIR / d, LIVE_DIR / d)

    meta = {
        "plan": plan, "started": time.time(), "config_snapshot": cfg,
        "mindcraft_commit": git_commit(mc_dir), "bench_patch_sha256_16": git_short_patch_hash(),
        "node": nv, "java": java, "java_major": java_major(java), "settings_json": settings,
        "self_prompt": mc["self_prompt"], "keep_alive": mc["keep_alive"],
        "lmstudio_models": snap, "lms_ps": lms_ps(), "concurrency_setting_as_recorded": lm.get("concurrency_setting_as_recorded"),
    }
    try:  # every condition of the run (recording must never stop a run)
        meta.update(conditions.collect_conditions(
            cfg, a.model, mc_dir, settings, profiles, label=a.condition, bench_root=ROOT, tick_rate=tick_rate,
            env=record_env, lms_ps_json=lms_ps_json, lms_run=lms_run))
        meta["profiles_used"] = conditions.keep_profile_copies(profiles, run_dir / "profiles_used")
    except Exception as e:  # noqa: BLE001
        meta["conditions_error"] = f"{type(e).__name__}: {e}"
    write_json(run_dir / "run_meta.json", meta)

    server = PaperServer(LIVE_DIR, java, srv_cfg["paper_jar"], srv_cfg["xms"], srv_cfg["xmx"], run_dir / "server_console.log")
    sysmon = SysMon(run_dir / "sys_stats.csv", cfg["sysmon_interval_s"])
    sysmon.start()
    tps = None
    mind = None
    status = "ok"
    try:
        server.start()
        if not server.wait_ready(srv_cfg["ready_timeout_s"]):
            raise RuntimeError("Paper did not report Done in time (see server_console.log)")
        print("server ready")
        if tick_rate != 20:
            server.command(f"tick rate {tick_rate:g}")
            time.sleep(1)
        tps = TpsSampler(server, run_dir / "server_tps.csv", cfg["tps_interval_s"])
        tps.start()

        env = dict(os.environ)
        env.update({
            "SETTINGS_JSON": json.dumps(settings),
            "PROFILES": json.dumps(profiles),
            "BENCH_LOG_DIR": str(mc_log_dir),
            "BENCH_SELF_PROMPT": mc["self_prompt"],
            "BENCH_KEEP_ALIVE": "1" if mc["keep_alive"] else "0",
            "BENCH_CAPTURE_PROMPTS": str(a.capture_prompts),
            # max_tokens = context_length - ceil(prompt_chars / floor) on every LM Studio call (see lmstudio.enforce_context_limit)
            "BENCH_CONTEXT_TOKENS": str(lm["context_length"]) if lm.get("enforce_context_limit") else "0",
            "BENCH_CHARS_PER_TOKEN_FLOOR": str(lm.get("prompt_chars_per_token_floor", 3.0)),
            "MINDCRAFT_BIND_HOST": "127.0.0.1",
        })
        mc_console = open(run_dir / "mindcraft_console.log", "a")
        mind = subprocess.Popen(["node", "main.js"], cwd=mc_dir, env=env, stdout=mc_console, stderr=subprocess.STDOUT,
                                start_new_session=True)
        t0 = time.time()
        t_measure0, t_measure1 = t0 + warmup, t0 + warmup + measure
        meta.update({"t_mindcraft_start": t0, "t_measure_start": t_measure0, "t_measure_end": t_measure1})
        write_json(run_dir / "run_meta.json", meta)
        print(f"mindcraft started with {a.k} agents; warm-up {warmup}s, measure {measure}s "
              f"(ends ~{time.strftime('%H:%M', time.localtime(t_measure1))})")

        last_print = 0.0
        while time.time() < t_measure1:
            time.sleep(2)
            if mind.poll() is not None:
                status = f"mindcraft exited early (code {mind.returncode})"
                print("✗ " + status)
                break
            if not server.alive():
                status = "server exited early"
                print("✗ " + status)
                break
            if time.time() - last_print >= 60:
                last_print = time.time()
                phase = "warm-up" if time.time() < t_measure0 else "measure"
                n_calls = count_events(mc_log_dir, "llm_call")
                print(f"  [{time.strftime('%H:%M:%S')}] {phase}: {n_calls} LLM calls so far")
    except KeyboardInterrupt:
        status = "interrupted by user"
        print("\ninterrupted — shutting down cleanly…")
    except Exception as e:  # noqa: BLE001
        status = f"error: {e}"
        print(f"✗ {status}")
    finally:
        meta["t_stop_begin"] = time.time()
        if mind is not None:
            stop_mindcraft(mind)
        if tps is not None:
            tps.stop()
        rc = server.save_and_stop(srv_cfg["stop_timeout_s"]) if server.proc else None
        sysmon.stop()
        # archive final world + bot memory (moves, never deletes)
        wf = run_dir / "world_final"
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
        meta.update({"t_end": time.time(), "status": status, "server_exit_code": rc})
        try:  # other work may edit the tree while a run is going: record whether the code changed under the run
            meta.update(conditions.code_at_end(meta, mc_dir))
            meta["embedding_cache_at_end"] = conditions.embedding_cache_state(mc_dir, record_env)
        except Exception as e:  # noqa: BLE001
            meta["code_at_end"] = {"error": f"{type(e).__name__}: {e}"}
        write_json(run_dir / "run_meta.json", meta)
        if caff:
            caff.terminate()
    print(f"done: {status}. results in {run_dir}")

    if a.capture_prompts:
        cap = mc_log_dir / "captured_prompts"
        dest = ROOT / "stage_a" / "templates" / a.model
        dest.mkdir(parents=True, exist_ok=True)
        n = 0
        for f in sorted(cap.glob("*.json")):
            d = json.loads(f.read_text())
            if d.get("purpose") != "conversation":
                continue
            shutil.copy2(f, dest / f.name)
            n += 1
            print(f"  template {f.name}: prompt_tokens={(d.get('usage') or {}).get('prompt_tokens')}")
        print(f"copied {n} conversation prompts to {dest}")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
