#!/usr/bin/env python3
"""Run the benchmark's own scripts with the kit's settings, without editing any bench file.

  bench_wrappers.py stage_b --cfg CFG.json --out-root OUT --server-dir DIR --profiles-dir DIR --lms-bin LMS \
                            [--clean-world DIR] [--allow-battery] -- --model qwen36 --k 10 --label on [...]
  bench_wrappers.py world   --cfg CFG.json --out-root OUT --server-dir DIR --profiles-dir DIR --lms-bin LMS \
                            [--allow-battery] [--key-stdin] -- --model M --k 6 --world <pool world> [...]
  bench_wrappers.py lmstudio_check --cfg CFG.json --out-root OUT --lms-bin LMS -- --model qwen36

How: the bench module (stage_b/run_stage_b.py, stage_w/run_world.py for the campaign mode's cells, or
common/lmstudio_check.py) is imported as it is, and only the names
it looks up in its own module globals are replaced in memory: load_config (-> the kit's config with the
extended_commands setting, ports, tree path, LM Studio URL), RAW (-> the kit's output folder instead of
results/raw), LIVE_DIR (-> the kit's own Paper working directory instead of server/live), PROFILES_DIR,
CLEAN_WORLD_DIR (only if given), and lms_ps / lms_ps_json (-> the --lms-bin CLI, so mock mode never calls the
real lms). Everything else (preflight checks, world copy, Paper start/stop, env passed to Mindcraft, bench hooks,
run_meta.json, sysmon, spark TPS sampling, archiving) is the bench code itself.

run_meta.json: since 2026-11-25 the bench runner records every condition itself (common/conditions.py, QUESTIONS.md
Q20): effective_settings (with the effective value of every sub-setting and the tree's gates), conditions,
condition_id, code, profiles_sha256, embedding_cache_at_start / _at_end and lmstudio_load. The kit then only swaps
lms_ps_json and lms_run for the --lms-bin CLI (so mock mode never calls the real lms) and does not touch run_meta.json.
For an older run_stage_b.py without that record (no RECORDS_CONDITIONS), write_json is wrapped as before so the record
still holds mindcraft_effective_settings and the embedding cache state (merge-followups.md).

Anthropic API models (the config's _kit.api is set; see api_models.json and overnight.py), still in memory only:
- The API key arrives on stdin (--key-stdin: one line, written by overnight.py and closed), so it is in no process's
  environment or command line. Since 2026-11-28 (night; QUESTIONS.md Q76a) it never reaches Mindcraft at all: the
  runner's subprocess module is swapped for a shim whose Popen(["node", "main.js"]) first starts the run's API relay
  (api_relay.py, in this process, on 127.0.0.1:<free port>, upstream https://api.anthropic.com or in mock mode the fake
  server), which holds the key, and gives Mindcraft only ANTHROPIC_API_KEY = a dummy, ANTHROPIC_BASE_URL and
  BENCH_RELAY_URL = the relay, and BENCH_RELAY_TOKENS = {agent name: its relay token} (agent_process.js hands each agent
  only its own token). The agent profiles have no model url (mock mode too), so every API request goes through the
  relay, which logs it to <run>/relay.jsonl. Popen refuses to start Mindcraft when the tree has a keys.json, or when the
  key is in its environment or in a profile it gets. Every other ANTHROPIC_* variable, NODE_OPTIONS and NODE_DEBUG (a
  Node crash report or debug output could write the env into the frozen tree) are dropped from this process and from
  that child. The relay stops when the runner returns.
- run_stage_b's LM Studio preflight check "LM Studio does not list '<identifier>'" is bypassed: lmstudio_models() adds
  an entry for the API identifier to the listing the preflight reads. run_meta.json gets the real listing (write_json
  is wrapped). The check that no other bench model is loaded stays (an API trial has no LLM in LM Studio).
- LM Studio-only records say N/A instead of misleading: lms_ps, lmstudio_load, conditions.model.load_flags and
  conditions.max_tokens_rule (claude.js, not the LM Studio context cap, sets max_tokens); condition_id is recomputed
  from the corrected record. run_meta.json gets an api_model block (provider, model, params, base URL, the embedding
  server state, where the key came from; never the key).
- When LM Studio is not reachable (no embedding model; Mindcraft falls back to word overlap) no `lms` command runs.

Paths (2026-11-28, research/PUBLIC_RELEASE.md audit): the innermost write_json of both runners is wrapped with
common/relpaths.relativizing, so every record they write (run_meta.json with the kit's api_model block included) has
its paths relative to BENCH and no home folder. --allow-battery (validation only) also swaps battery_state, so the
battery rule (Q71: a battery below 10% is an error, battery itself is not) is not checked.
- A model with no embedding model configured (api_models.json "embedding": null; _kit.api.embedding.configured false):
  LM Studio is not used at all. run_stage_b's LM Studio listing is not fetched (no request to its URL), no `lms`
  command runs, and the records say N/A; conditions.model gets embedding_available false and embedding_configured false.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent.parent
sys.path.insert(0, str(BENCH / "common"))
sys.path.insert(0, str(BENCH / "stage_b"))
sys.path.insert(0, str(BENCH / "stage_w"))
sys.path.insert(0, str(HERE))
import api_kit  # noqa: E402  (this kit)
import api_relay  # noqa: E402  (this kit: the local API relay)
import relpaths  # noqa: E402  (BENCH/common/relpaths.py)


def lms_ps_with(lms_bin: str):
    def _ps() -> str | None:
        try:
            return subprocess.run([lms_bin, "ps"], capture_output=True, text=True, timeout=20).stdout
        except Exception:  # noqa: BLE001
            return None
    return _ps


def lms_run_with(lms_bin: str):
    def _run(args: list[str]) -> str | None:
        try:
            return subprocess.run([lms_bin, *args], capture_output=True, text=True, timeout=30).stdout
        except Exception:  # noqa: BLE001
            return None
    return _run


def lms_ps_json_with(lms_bin: str):
    def _ps_json(ident: str) -> dict | None:
        try:
            out = subprocess.run([lms_bin, "ps", "--json"], capture_output=True, text=True, timeout=20).stdout
            return next((r for r in json.loads(out) if r.get("identifier") == ident), None)
        except Exception:  # noqa: BLE001
            return None
    return _ps_json


def embedding_cache_state(mc_dir: Path) -> dict:
    """sha256 and entry count of each file in Mindcraft's shared embedding cache (src/models/ext/embedding_cache.js)."""
    d = Path(mc_dir) / "bots" / "_embedding_cache"
    files = {}
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            try:
                data = f.read_bytes()
            except OSError:
                continue
            try:
                entries = len(json.loads(data).get("entries", {}))
            except Exception:  # noqa: BLE001
                entries = None
            files[f.name] = {"sha256": hashlib.sha256(data).hexdigest(), "entries": entries}
    return {"dir": str(d), "files": files}


# Fallback only (older bench runner): fix switches that follow extended_commands unless set to a boolean. The full,
# current rule set is common/conditions.py (sub_setting_rules), which the bench runner uses.
FOLLOWING_SWITCHES = ["movement_fixes", "flow_fixes", "unstuck_progress", "upstream_fixes", "craft_fix",
                      "fast_torch_check"]


def effective_settings(mc_dir: Path, overrides: dict) -> dict:
    """The settings Mindcraft runs with: the tree's settings.js defaults merged with the overrides the bench passes
    in SETTINGS_JSON (main.js does Object.assign the same way), plus the effective value of every fix switch.
    Never raises: on failure the record says why, so a run is never blocked by this bookkeeping."""
    rec: dict = {"overrides": overrides}
    try:
        url = (Path(mc_dir) / "settings.js").resolve().as_uri()
        out = subprocess.run(["node", "--input-type=module", "-e",
                              f"const m = await import({json.dumps(url)}); console.log(JSON.stringify(m.default));"],
                             capture_output=True, text=True, timeout=30)
        defaults = json.loads(out.stdout)
        merged = {**defaults, **overrides}
        ext = merged.get("extended_commands") is True
        rec["merged"] = merged
        rec["effective_switches"] = {k: (merged[k] if isinstance(merged.get(k), bool) else ext)
                                     for k in FOLLOWING_SWITCHES}
        rec["settings_js_sha256"] = hashlib.sha256((Path(mc_dir) / "settings.js").read_bytes()).hexdigest()
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"
    return rec


def with_embedding_cache_meta(write_json, mc_dir: Path, overrides: dict | None = None):
    """write_json that adds embedding_cache_at_start and mindcraft_effective_settings (first run_meta write, before
    Mindcraft starts) and embedding_cache_at_end (the final write, which has t_end) to run_meta.json. Other files are
    written unchanged."""
    def _write(path, obj, *a, **kw):
        if Path(path).name == "run_meta.json" and isinstance(obj, dict):
            if "mindcraft_effective_settings" not in obj:
                obj["mindcraft_effective_settings"] = effective_settings(mc_dir, dict(overrides or {}))
            if "embedding_cache_at_start" not in obj:
                obj["embedding_cache_at_start"] = embedding_cache_state(mc_dir)
            if "t_end" in obj:
                obj["embedding_cache_at_end"] = embedding_cache_state(mc_dir)
        return write_json(path, obj, *a, **kw)
    return _write


def guard_mock(cfg: dict, lms_bin: str, profiles_dir: str | None = None) -> None:
    """In mock mode nothing may point at the real LM Studio (port 1234), the real lms CLI or api.anthropic.com."""
    if cfg.get("_kit", {}).get("mock"):
        if ":1234" in cfg["lmstudio"]["base_url"] or not Path(lms_bin).name.startswith("fake_lms"):
            sys.exit("bench_wrappers: mock mode but the config/CLI points at the real LM Studio; refusing to run")
        api = cfg["_kit"].get("api")
        if api:
            mdir = Path(profiles_dir) / api.get("model_key", "") if profiles_dir else None  # run_stage_b: <dir>/<model>/
            files = sorted(mdir.glob("*.json")) + sorted(Path(profiles_dir).glob("*.json")) if mdir else []
            texts = [json.dumps(cfg)] + [p.read_text() for p in files]
            urls = [(json.loads(p.read_text()).get("model") or {}).get("url") for p in sorted(mdir.glob("agent_*.json"))] \
                if mdir else []
            # every request goes through the relay (ANTHROPIC_BASE_URL), whose upstream is the fake server: the profiles
            # have no model url (a url would bypass the relay)
            if (not api_kit.is_loopback_url(api.get("base_url")) or any("anthropic.com" in t for t in texts)
                    or not urls or any(u is not None for u in urls)):
                sys.exit("bench_wrappers: mock mode but an API model could reach api.anthropic.com or bypass the relay "
                         "(the fake server URL is missing or not loopback, or a profile has a model url); refusing to run")


# ----------------------------------------------------------------------------------------------- API models
LMS_NA = "N/A: {ident} is an Anthropic API model; no LM Studio LLM is loaded for this run"


DROP_FOR_API = ("NODE_OPTIONS", "NODE_DEBUG")


def drop_api_env(env) -> None:
    """Remove every ANTHROPIC_* variable (a profile, an auth token, a base URL or debug logging from the user's shell
    must not reach the run), the old OVERNIGHT_ANTHROPIC_API_KEY hand-over variable, NODE_OPTIONS and NODE_DEBUG."""
    for k in [k for k in env if k.startswith("ANTHROPIC_") or k in DROP_FOR_API or k == "OVERNIGHT_ANTHROPIC_API_KEY"]:
        env.pop(k, None)


def take_api_key(stream=None) -> str | None:
    """The key overnight.py writes to this process's stdin (one line), and this process's environment cleaned
    (drop_api_env)."""
    key = None
    if stream is not None:
        line = stream.readline()
        key = line.rstrip("\r\n") or None
    drop_api_env(os.environ)
    return key


def subprocess_with_child_env(extra: dict):
    """A stand-in for run_stage_b's `subprocess` module: identical, except that Popen(["node", "main.js"], env=...)
    (the Mindcraft start) gets `extra` added to its env, minus any other ANTHROPIC_* variable."""
    shim = types.SimpleNamespace(**{k: getattr(subprocess, k) for k in dir(subprocess) if not k.startswith("__")})

    def popen(cmd, *a, **kw):
        if isinstance(cmd, (list, tuple)) and list(cmd[:2]) == ["node", "main.js"]:
            env = dict(kw.get("env") or os.environ)
            drop_api_env(env)
            env.update(extra)
            kw["env"] = env
        return subprocess.Popen(cmd, *a, **kw)

    shim.Popen = popen
    return shim


RELAY_MAIN_DUMMY = "sk-ant-relay-mindserver-unused"   # the Mindcraft main process makes no API call
RELAYS: list = []   # relays started by subprocess_with_relay in this process (stopped by main())


def subprocess_with_relay(key: str, model: str, upstream: str, max_tokens_cap: int = api_relay.MAX_TOKENS_CAP):
    """A stand-in for the runner's `subprocess` module: identical, except that Popen(["node", "main.js"], env=...) (the
    Mindcraft start) first starts the run's API relay (one per Mindcraft start; log <run folder>/relay.jsonl, the run
    folder being the parent of BENCH_LOG_DIR; agents from the PROFILES env value) and gives Mindcraft the relay's URL,
    the agents' tokens and a dummy key instead of the key (minus any other ANTHROPIC_* variable)."""
    shim = types.SimpleNamespace(**{k: getattr(subprocess, k) for k in dir(subprocess) if not k.startswith("__")})

    def popen(cmd, *a, **kw):
        if isinstance(cmd, (list, tuple)) and list(cmd[:2]) == ["node", "main.js"]:
            env = dict(kw.get("env") or os.environ)
            drop_api_env(env)
            env.pop("BENCH_RELAY_URL", None)
            env.pop("BENCH_RELAY_TOKENS", None)
            cwd = Path(kw.get("cwd") or ".")
            if (cwd / "keys.json").exists():
                raise RuntimeError(f"bench_wrappers: the Mindcraft tree {relpaths.rec_path(cwd)} has a keys.json; an API run "
                                   "must not have one (the key stays in the relay); refusing to start Mindcraft")
            profiles = []
            try:
                profiles = [Path(x) for x in json.loads(env.get("PROFILES") or "[]")]
            except ValueError:
                pass
            if any(key in api_kit.read_text_safe(pp) for pp in profiles) or any(key in str(v) for v in env.values()):
                raise RuntimeError("bench_wrappers: the API key would reach Mindcraft (environment or a profile); refusing")
            log_dir = env.get("BENCH_LOG_DIR")
            run_dir = Path(log_dir).parent if log_dir else cwd
            relay = api_relay.Relay(key, model, api_relay.agent_names_from_profiles(env.get("PROFILES")),
                                    run_dir / "relay.jsonl", upstream=upstream, max_tokens_cap=max_tokens_cap)
            url = relay.start()
            RELAYS.append(relay)
            env.update({"ANTHROPIC_API_KEY": RELAY_MAIN_DUMMY, "ANTHROPIC_BASE_URL": url, "BENCH_RELAY_URL": url,
                        "BENCH_RELAY_TOKENS": json.dumps(relay.tokens)})
            kw["env"] = env
        return subprocess.Popen(cmd, *a, **kw)

    shim.Popen = popen
    return shim


def stop_relays() -> None:
    while RELAYS:
        try:
            RELAYS.pop().stop()
        except Exception:  # noqa: BLE001
            pass


def api_lmstudio_models(orig, ident: str, keep: dict):
    """lmstudio_models() for run_stage_b's preflight: the real snapshot plus an entry for the API identifier, so the
    check "LM Studio does not list '<identifier>'" passes. The real snapshot is kept for run_meta.json."""
    def _models(base_url: str) -> dict:
        snap = orig(base_url)
        keep["snap"] = copy.deepcopy(snap)
        listed = copy.deepcopy(snap)
        om = listed.get("openai_models")
        data = list(om.get("data") or []) if isinstance(om, dict) and isinstance(om.get("data"), list) else []
        data.append({"id": ident, "object": "model",
                     "owned_by": "anthropic API (added in memory by the overnight kit for run_stage_b's preflight)"})
        listed["openai_models"] = {"object": "list", "data": data}
        return listed
    return _models


NOT_USED = ("N/A: no embedding model is configured for this API model (api_models.json embedding: null), so LM Studio "
            "was not used: no request to it and no lms command")


def no_lmstudio_models(_base_url: str) -> dict:
    """run_stage_b's lmstudio_models() for a model that uses no LM Studio: an empty listing, without any request."""
    return {"openai_models": {"object": "list", "data": []}}


def api_meta_writer(write_json, keep: dict, api_block: dict):
    """write_json that puts the real LM Studio listing and the api_model block into run_meta.json."""
    def _write(path, obj, *a, **kw):
        if Path(path).name == "run_meta.json" and isinstance(obj, dict):
            if "snap" in keep:
                obj["lmstudio_models"] = {"_note": keep.get("note") or ("LM Studio's own listing (embedding model only; "
                                                                        "the LLM is an Anthropic API model, see api_model)"),
                                          **keep["snap"]}
            obj["api_model"] = api_block
        return write_json(path, obj, *a, **kw)
    return _write


def api_collect_conditions(orig, jsha, api: dict, model_key: str):
    """conditions.collect_conditions with the LM Studio-only parts recorded as N/A and the API model in the condition
    (condition_id recomputed)."""
    ident = api["model"]
    configured = api.get("embedding", {}).get("configured") is not False

    def _collect(cfg, mk, repo, settings_json, profiles, **kw):
        res = orig(cfg, mk, repo, settings_json, profiles, **kw)
        cond = res.get("conditions")
        if isinstance(cond, dict):
            cond["max_tokens_rule"] = {
                "api": "anthropic",
                "rule": "N/A for the LM Studio context cap (BENCH_CONTEXT_TOKENS=0): claude.js sends max_tokens 16000 "
                        "for adaptive-thinking models unless the profile params set max_tokens",
                "profile_max_tokens": ((cfg["models"].get(mk) or {}).get("params") or {}).get("max_tokens")}
            model = dict(cond.get("model") or {})
            # embedding_available = configured and available: false for a model with no embedding model, whether
            # LM Studio runs or not (only a configured embedding model that LM Studio could not serve flips it)
            model.update({"api": "anthropic", "identifier": ident,
                          "load_flags": {"method": "api", "llm": LMS_NA.format(ident=ident)},
                          "embedding_available": bool(api.get("embedding", {}).get("available"))})
            if not configured:
                model["embedding_configured"] = False
            cond["model"] = model
            res["condition_id"] = jsha(cond, 12)
        lm = res.get("lmstudio_load")
        if isinstance(lm, dict):
            lm["lms_ps_row"] = LMS_NA.format(ident=ident)
            if not configured:
                lm["embedding_ps_row"] = lm["lms_version"] = lm["lms_runtime_ls"] = NOT_USED
            elif not api.get("embedding", {}).get("available"):
                lm["embedding_ps_row"] = "N/A: LM Studio was not reachable; no embedding model (word-overlap examples)"
                lm["lms_version"] = lm["lms_runtime_ls"] = "N/A: LM Studio was not reachable; lms was not called"
        return res
    return _collect


def setup_api(m, cfg: dict, lms_bin: str, key: str | None) -> None:
    """All in-memory changes for an API model step (see the module docstring)."""
    api = cfg["_kit"]["api"]
    ident = api["model"]
    if not key:
        sys.exit("bench_wrappers: API model step but no API key was handed over by overnight.py (--key-stdin); "
                 "refusing to run")
    if cfg["_kit"].get("mock"):
        if "FAKE" not in key:
            sys.exit("bench_wrappers: mock mode accepts only a fake API key; refusing to run")
        upstream = api["base_url"]   # the fake server, behind the relay like the real API
        if not api_kit.is_loopback_url(upstream):
            sys.exit("bench_wrappers: mock mode but the fake server URL is not loopback; refusing to run")
    elif api.get("base_url"):
        sys.exit("bench_wrappers: a real API run must not set a base URL; refusing to run")
    else:
        upstream = api_relay.DEFAULT_UPSTREAM
    params = (cfg["models"].get(api.get("model_key")) or {}).get("params") or {}
    cap = int(params.get("max_tokens") or api_relay.MAX_TOKENS_CAP)
    m.subprocess = subprocess_with_relay(key, ident, upstream, cap)
    keep: dict = {}
    configured = api.get("embedding", {}).get("configured") is not False
    if not configured:  # no embedding model: run_stage_b's listing is not fetched (no request to LM Studio's URL)
        keep["note"] = NOT_USED
        m.lmstudio_models = api_lmstudio_models(no_lmstudio_models, ident, keep)
    else:
        m.lmstudio_models = api_lmstudio_models(m.lmstudio_models, ident, keep)
    emb_ok = bool(api.get("embedding", {}).get("available"))
    if not configured:
        m.lms_ps = lambda: LMS_NA.format(ident=ident) + "; " + NOT_USED
        m.lms_ps_json = lambda _ident: None
        m.lms_run = lambda _args: None
    elif emb_ok:
        real_ps = lms_ps_with(lms_bin)
        m.lms_ps = lambda: (LMS_NA.format(ident=ident) + ". `lms ps` (embedding model only):\n" + (real_ps() or ""))
    else:  # LM Studio not reachable: do not call lms at all (it could try to start the LM Studio service)
        m.lms_ps = lambda: LMS_NA.format(ident=ident) + "; LM Studio was not reachable, so lms was not called"
        m.lms_ps_json = lambda _ident: None
        m.lms_run = lambda _args: None
    block = {k: v for k, v in api.items() if k != "pricing"}
    block["base_url"] = api.get("base_url") or "default (https://api.anthropic.com)"
    block["relay"] = {"log": "relay.jsonl", "listen": "127.0.0.1:<free port>", "upstream": block["base_url"],
                      "paths": list(api_relay.ALLOWED_PATHS), "model": ident, "max_tokens_cap": cap,
                      "agents_get": "a per-agent token and the relay URL, never the key"}
    block["params"] = (cfg["models"].get(api.get("model_key")) or {}).get("params")
    m.write_json = api_meta_writer(m.write_json, keep, block)
    m.conditions.collect_conditions = api_collect_conditions(m.conditions.collect_conditions, m.conditions._jsha, api,
                                                             api.get("model_key"))


def main() -> int:
    if "--" not in sys.argv:
        sys.exit(__doc__)
    split = sys.argv.index("--")
    own, passthru = sys.argv[1:split], sys.argv[split + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["stage_b", "world", "lmstudio_check"])
    ap.add_argument("--cfg", required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--lms-bin", required=True)
    ap.add_argument("--server-dir")
    ap.add_argument("--profiles-dir")
    ap.add_argument("--clean-world")
    ap.add_argument("--allow-battery", action="store_true")
    ap.add_argument("--key-stdin", action="store_true", help="API step: read the API key from stdin (one line)")
    a = ap.parse_args(own)
    cfg = json.loads(Path(a.cfg).read_text())
    guard_mock(cfg, a.lms_bin, a.profiles_dir)
    out_root = Path(a.out_root)
    api = cfg.get("_kit", {}).get("api")
    if api and a.what == "lmstudio_check":
        sys.exit("bench_wrappers: lmstudio_check does not apply to an API model")
    # API step: take the key (and every ANTHROPIC_* variable) out of this process's environment first, so nothing the
    # bench runner records or starts sees it; only the Mindcraft child gets it (setup_api). Local steps are unchanged.
    api_key = take_api_key(sys.stdin if a.key_stdin else None) if api else None

    if a.what in ("stage_b", "world"):
        # BENCH/stage_b/run_stage_b.py (unchanged) or BENCH/stage_w/run_world.py (a campaign cell): both keep the same
        # module globals, so the same names are swapped
        if a.what == "stage_b":
            import run_stage_b as m
        else:
            import run_world as m
        m.load_config = lambda: json.loads(json.dumps(cfg))
        m.RAW = out_root
        m.LIVE_DIR = Path(a.server_dir)
        m.PROFILES_DIR = Path(a.profiles_dir)
        if a.clean_world:
            m.CLEAN_WORLD_DIR = Path(a.clean_world)
        m.lms_ps = lms_ps_with(a.lms_bin)
        # innermost: every record the runner writes has BENCH-relative paths (the wrappers below add fields outside it)
        m.write_json = relpaths.relativizing(m.write_json)
        if getattr(m, "RECORDS_CONDITIONS", False):
            m.lms_ps_json = lms_ps_json_with(a.lms_bin)
            m.lms_run = lms_run_with(a.lms_bin)
        else:  # older bench runner: add the effective settings and embedding cache state here
            m.write_json = with_embedding_cache_meta(m.write_json, m.ROOT / cfg["mindcraft"]["dir"],
                                                     cfg["mindcraft"].get("settings_overrides", {}))
        if a.allow_battery:
            m.on_ac_power = lambda: None  # validation only; the real night keeps the bench's AC-power check
            m.battery_state = lambda: {"ac": None, "pct": None}   # run_world: the battery rule is not checked
        if api:
            setup_api(m, cfg, a.lms_bin, api_key)
            del api_key
        sys.argv = [Path(m.__file__).name, *passthru]
        try:
            return m.main()
        finally:
            stop_relays()

    import lmstudio_check as m  # BENCH/common/lmstudio_check.py, unchanged
    m.load_config = lambda: json.loads(json.dumps(cfg))
    m.RAW = out_root
    m.lms_ps = lms_ps_with(a.lms_bin)
    m.lms_ps_json = lms_ps_json_with(a.lms_bin)
    sys.argv = ["lmstudio_check.py", *passthru]
    return asyncio.run(m.main())


if __name__ == "__main__":
    sys.exit(main())
