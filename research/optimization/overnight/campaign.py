"""Campaign mode of the overnight kit: pure functions (no processes, no network), unit-tested by test_campaign.py.

A campaign (recorder/INTERFACES.md section 8) runs conditions x worlds from a world pool, one cell = one world x one
condition, with stage_w/run_world.py. overnight.py (`--plan campaign --campaign <file.json>`) does the work; this
module holds the rules:
- validate(): the campaign file. Setting keys must exist in the frozen tree's settings.js; no condition (and not the
  base) may set extended_commands false (agent conversations would then bypass the server) or chat_ingame true
  (the campaign's base settings always include chat_ingame false); only API models (api_models.json).
- plan_cells(): a smoke cell first (K=1, small N, the first condition, on smoke_world), then one block per world;
  each block runs every condition back to back, the order rotated by one per world (rotate: true).
- the ledger (<out>/campaign_ledger.jsonl): append-only, one JSON object per line, fsynced. replay() turns it into
  per-cell state; next_action() says what a (resumed) session does with a cell: skip it (done, or a partial cell
  that ran to max_wall), run it, or set aside a crashed attempt (a start without an end) and run it again from a
  fresh pool copy.
- the budget: max_usd_total across batches; before a block, spend so far + K*N*usd_per_decision for every cell of the
  block still to run must fit, else the whole block is skipped (recorded as skipped; a later --resume with a larger
  budget runs it). usd_per_decision is the prior until the campaign has measured enough decisions.
- gzip (opt-in): only after the key scan; "keep" writes .gz next to the file, "replace" also removes the original
  after the .gz was read back and matched byte for byte. Default: no compression (INTERFACES.md change 4).

Stop by in-game days: `stop.game_days` (instead of decisions_per_agent) runs each cell for that many in-game days
(run_world.py --stop-game-days; max_wall = stop.max_wall_min, else max_wall_factor (1.5) x days x 20 min x the day
length factor).

Day length (2026-11-29): `world_setup.day_length_factor` f (1..100; absent or 1 = vanilla) makes the recorder plugin
run a slower day clock: one in-game day takes f x 20 min at the normal 20 ticks per second (Paper's tick rate is not
changed; recorder/INTERFACES.md section 2). Everything here that turns in-game days into wall time uses
min_per_game_day(f) = 20 x f: world_hours, max_wall_s_for (max_wall_factor stays a factor of the slowed day), the
cost projection per world (days x 20/60 h x f), the capacity ramp's cost, and the measured USD per world-hour (each
finished world's hours from its own ledger day_length_factor, 1 for older records).

Cycle mode (STUDY_DESIGN.md sections 2, 7, 8; a campaign with "lengths_cycle"): one condition, worlds from the pool in
order, the n-th finished world runs lengths_cycle[n mod len] in-game days, until the budget (until_budget) or
max_worlds finished worlds. The plan is not fixed in advance: cycle_state() derives the next slot, its length and its
pool world from the ledger. A world that does not end ok is "excluded" (its folder stays in worlds/, marked by an
EXCLUDED file and run_meta.json excluded/exclude_reason; never run again) and the campaign halts; on resume its length
slot goes to the next unused pool world (a fresh seed), so the cycle stays in order. Before each world its cost is
projected at the high estimate (project_world_usd: hours = days x 20/60 x day_length_factor; the prior hours x k x
decisions_per_agent_hour_prior x usd_per_decision_prior until a world has finished, then the measured USD per
world-hour of the finished worlds x measured_margin) and the world starts only if the spend so far (excluded worlds
included) plus that projection fits max_usd_total; otherwise the campaign ends normally ("budget"). Inside a world
only a hard breach of max_usd_total stops it (and that is an error like any other).

Parallel worlds (2026-11-28, QUESTIONS.md Q37; cycle mode only): `"parallel": {"worlds": W}` runs up to W worlds at
once. Each runner slot has its own Paper working copy, Mindcraft tree copy, Minecraft and MindServer ports
(allocate_ports: distinct, free, never a reserved port), recorder output and observer config; one BENCH/.paper_lock
covers them all. The next world takes the lowest slot of the length cycle that no finished or running world holds
(cycle_state(in_flight=...)), so the cycle stays in order. Before a world starts, the spend so far plus what every
running world may still spend (its projection minus its spend so far: reserve_decision) plus its own projection must
fit. Any error halts the campaign: the failed world is excluded, every other running world is stopped cleanly and
marked stopped_by_halt; such a world is excluded too (STOPPED_BY_HALT_POLICY: it was interrupted before its full
length) but is not an error itself, and its slot goes to the next pool world on resume like any excluded world's.

Capacity ramp (`--plan capacity`; capacity_plan / capacity_cost / capacity_verdict): W = 1, 2, ... worlds at a time,
one in-game day each, until the first step where a stop rule (CAPACITY_RULES) holds; see the README.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

SCHEMA = "mcrec-campaign/1"
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
PLAYER_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
AGENT_RE = re.compile(r"^agent_\d{2}$")
COUNT_RULES = ("non_empty", "all", "command")
SETUP_KEYS = {"difficulty", "time_of_day", "border", "gamerules", "spawn", "day_length_factor"}
# world_setup.day_length_factor: the recorder plugin's limits (DayClock.MIN_FACTOR / MAX_FACTOR)
DAY_FACTOR_RANGE = (1.0, 100.0)
SPAWN_KEYS = {"layout", "radius", "angle0_deg", "respawn", "method"}
RECORDER_KEYS = {"observers", "observers_file", "spy_whispers", "allowed_commands", "sampling", "record", "map"}
FORCED_SETTINGS = {"chat_ingame": False}
# settings the campaign derives itself (observer_names = recorder.observers, the agents' logging-only canary)
DERIVED_SETTINGS = {"observer_names"}
TOP_KEYS = {"schema", "campaign_id", "model", "k", "pool", "worlds", "smoke_world", "smoke", "stop", "base_arm",
            "base_settings", "world_setup", "conditions", "order", "budget", "recorder", "flashback", "disk", "_comment",
            "description", "lengths_cycle", "until_budget", "max_worlds", "halt", "names", "parallel"}
MIN_PER_GAME_DAY = 20
# cycle mode: the high cost priors of STUDY_DESIGN.md section 10 (10-agent tests: 430 decisions per agent-hour at
# $0.00056 per decision = $2.41 per world-hour) and the margin on the measured cost
CYCLE_BUDGET_DEFAULTS = {"usd_per_decision_prior": 0.00056, "decisions_per_agent_hour_prior": 430, "measured_margin": 1.25}
CYCLE_STOP_KEYS = {"count", "when", "max_wall_factor"}
HALT_KEYS = {"freeze_s", "tps_min", "tps_low_s", "llm_fail_s", "llm_fail_min_calls", "wall_jump_s", "power_every_s",
             "disk_every_s", "quit_grace_s", "agent_exit_exempt", "notify", "battery_min_pct"}
MAX_PARALLEL = 8
# A world stopped because another world of the campaign failed (the halt): the choice recorded in its ledger end
# record and in the halt record (QUESTIONS.md Q37, 2026-11-28; the lead's recommendation).
STOPPED_BY_HALT_POLICY = ("excluded: stopped_by_halt worlds were interrupted before their full length; they are not "
                          "counted as errors, their folders are kept and marked, and their length slots go to the next "
                          "pool worlds on resume")
# Ports a runner slot never gets: LM Studio, the viewer, the mock servers of the validations
RESERVED_PORTS = {1234, 8765, 18624, 18633, 18634, 18644, 18645}
DEFAULTS = {
    "smoke": {"k": 1, "decisions_per_agent": 10, "max_wall_min": 20},
    "stop": {"count": "non_empty", "when": "all", "max_wall_min": 150},
    "base_arm": "on",
    "base_settings": {},
    "world_setup": {},
    "order": {"scheme": "world_blocks", "rotate": True},
    "budget": {"usd_per_decision_prior": 0.00056},
    "recorder": {"observers": [], "spy_whispers": True},
    "flashback": {"enabled": False, "segment_min": 15},
    "disk": {"min_free_gb": 5},
}
# Partial cells that are kept on resume (the agents were too slow; running again would give the same). Every other
# partial reason (budget, stop_request, sigint) is run again on resume.
KEEP_PARTIAL = {"max_wall"}
MEASURED_MIN_DECISIONS = 100


# --------------------------------------------------------------------------------------------- campaign file
def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a or {})
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


_DOC_KEY_RE = re.compile(r'^\s*//\s+"([A-Za-z_][A-Za-z0-9_]*)":', re.M)


def documented_setting_keys(settings_js_text: str) -> set[str]:
    """Switches settings.js names only in its comments ('//   "craft_fix": ...'): deliberately not set there, but
    valid Mindcraft settings (they follow extended_commands unless set)."""
    return set(_DOC_KEY_RE.findall(settings_js_text))


def settings_keys(defaults: dict, settings_js_text: str, rule_keys=()) -> set[str]:
    """Every setting a campaign may set: the keys of settings.js's default object, the switches it documents in its
    comments, and the extended_commands sub-settings common/conditions.py knows (rule_keys)."""
    return set(defaults) | documented_setting_keys(settings_js_text) | set(rule_keys)


def _check_settings(where: str, s, settings_keys: set, errors: list) -> None:
    if not isinstance(s, dict):
        errors.append(f"{where}: must be an object")
        return
    unknown = sorted(k for k in s if k not in settings_keys)
    if unknown:
        errors.append(f"{where}: unknown Mindcraft setting(s) {unknown} (not in the frozen tree's settings.js)")
    if s.get("extended_commands") is False:
        errors.append(f"{where}: extended_commands false is not allowed in a campaign (agent conversations would "
                      "bypass the server)")
    for k, v in FORCED_SETTINGS.items():
        if k in s and s[k] != v:
            errors.append(f"{where}: {k} must stay {json.dumps(v)} in a campaign (got {json.dumps(s[k])})")
    for k in sorted(DERIVED_SETTINGS & set(s)):
        errors.append(f"{where}: {k} is set by the campaign itself (from recorder.observers)")


def _check_setup(where: str, ws, errors: list) -> None:
    if not isinstance(ws, dict):
        errors.append(f"{where}: must be an object")
        return
    bad = sorted(set(ws) - SETUP_KEYS)
    if bad:
        errors.append(f"{where}: unknown key(s) {bad} (allowed {sorted(SETUP_KEYS)})")
    sp = ws.get("spawn")
    if sp is not None:
        if not isinstance(sp, dict) or set(sp) - SPAWN_KEYS:
            errors.append(f"{where}.spawn: allowed keys {sorted(SPAWN_KEYS)}")
        elif sp.get("layout") not in (None, "ring", "shared"):
            errors.append(f"{where}.spawn.layout: ring or shared")
    if "gamerules" in ws and not isinstance(ws["gamerules"], dict):
        errors.append(f"{where}.gamerules: must be an object")
    b = ws.get("border")
    if b is not None and not isinstance(b, dict):
        errors.append(f"{where}.border: must be an object")
    if "day_length_factor" in ws:
        f = ws["day_length_factor"]
        lo, hi = DAY_FACTOR_RANGE
        if not _num(f) or not lo <= f <= hi:
            errors.append(f"{where}.day_length_factor: a number {lo:g}..{hi:g} (1 = the vanilla day clock)")


def _check_day_clock(where: str, setup: dict, errors: list) -> None:
    """A merged world setup: a day_length_factor other than 1 turns the advance_time game rule off itself, so the
    setup may not set that rule too (the plugin refuses it with SETUP_ERROR day_length_conflict)."""
    if not isinstance(setup, dict) or day_length_factor(setup) == 1.0:
        return
    rules = setup.get("gamerules") if isinstance(setup.get("gamerules"), dict) else {}
    if any(str(k).lower().removeprefix("minecraft:") == "advance_time" for k in rules):
        errors.append(f"{where}: gamerules.advance_time cannot be set with day_length_factor "
                      f"{setup.get('day_length_factor')} (the recorder runs the day clock)")


def day_length_factor(setup: dict | None) -> float:
    """world_setup.day_length_factor as a float (1.0 when absent or invalid: the validator reports invalid ones)."""
    f = (setup or {}).get("day_length_factor", 1) if isinstance(setup, dict) else 1
    lo, hi = DAY_FACTOR_RANGE
    return float(f) if _num(f) and lo <= f <= hi else 1.0


def min_per_game_day(factor: float = 1.0) -> float:
    """Real minutes per in-game day at 20 ticks per second: 20 x the day length factor."""
    return MIN_PER_GAME_DAY * float(factor)


def campaign_day_factor(n: dict, cond: dict | None = None) -> float:
    """The day length factor of a condition's cells (default: the first condition, the only one in cycle mode)."""
    if cond is None:
        cond = (n.get("conditions") or [{}])[0]
    return day_length_factor(cell_setup(n, cond))


def validate(c: dict, *, settings_keys: set, api_models: set, pool_worlds: list[str] | None,
             max_agents: int = 10) -> tuple[dict, list[str]]:
    """(normalized campaign, errors). Defaults filled in; nothing is changed in `c`."""
    errors: list[str] = []
    if not isinstance(c, dict):
        return {}, ["the campaign file must hold one JSON object"]
    cyc = is_cycle(c)
    n = _merge({k: v for k, v in DEFAULTS.items()}, c)
    if cyc:   # cycle mode: its own stop and budget defaults; worlds and smoke do not apply
        n["stop"] = _merge({"count": "non_empty", "when": "all", "max_wall_factor": 1.5}, c.get("stop") or {})
        n["budget"] = _merge(CYCLE_BUDGET_DEFAULTS, c.get("budget") or {})
        n["halt"] = _merge({"notify": True}, c.get("halt") or {})
    elif isinstance(c.get("stop"), dict) and "game_days" in c["stop"]:
        n["stop"] = _merge({"count": "non_empty", "when": "all", "max_wall_factor": 1.5, "max_wall_min": None},
                           c["stop"])
    unknown = sorted(set(c) - TOP_KEYS)
    if unknown:
        errors.append(f"unknown top-level key(s) {unknown}")
    if c.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r}")
    if not isinstance(c.get("campaign_id"), str) or not NAME_RE.match(c.get("campaign_id") or ""):
        errors.append("campaign_id: 1-40 letters, digits, _ or -")
    if c.get("model") not in api_models:
        errors.append(f"model {c.get('model')!r} is not an API model in api_models.json ({sorted(api_models)})")
    k = c.get("k")
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= max_agents:
        errors.append(f"k must be an integer 1..{max_agents}")
    if not isinstance(c.get("pool"), str) or not NAME_RE.match(c.get("pool") or ""):
        errors.append("pool: a pool id (server/world_pool/<pool>)")
    w = c.get("worlds")
    worlds: list[str] = []
    if cyc:
        _check_cycle(c, n, pool_worlds, errors)
        worlds = list(n.get("_worlds") or [])
    elif not isinstance(w, dict) or not (("from_pool" in w) ^ ("ids" in w)):
        errors.append('worlds: {"from_pool": n} or {"ids": ["w0001", ...]}')
    elif "from_pool" in w:
        fp = w["from_pool"]
        if not isinstance(fp, int) or isinstance(fp, bool) or fp < 1:
            errors.append("worlds.from_pool: an integer >= 1")
        elif pool_worlds is not None:
            if len(pool_worlds) < fp:
                errors.append(f"worlds.from_pool {fp}: the pool has only {len(pool_worlds)} accepted world(s)")
            worlds = list(pool_worlds[:fp])
    else:
        ids = w["ids"]
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
            errors.append("worlds.ids: a non-empty list of distinct world ids")
        else:
            worlds = list(ids)
            if pool_worlds is not None:
                miss = [x for x in ids if x not in pool_worlds]
                if miss:
                    errors.append(f"worlds.ids {miss} are not accepted worlds of pool {c.get('pool')}")
    n["_worlds"] = worlds
    for key in ("lengths_cycle", "until_budget", "max_worlds"):
        if key in c and not cyc:
            errors.append(f"{key}: only in cycle mode (with lengths_cycle)")
    sw = c.get("smoke_world")
    if sw is not None and pool_worlds is not None and sw not in pool_worlds:
        errors.append(f"smoke_world {sw!r} is not an accepted world of pool {c.get('pool')} (null = no smoke cell)")
    sm = n["smoke"]
    if not isinstance(sm, dict) or not isinstance(sm.get("k"), int) or not 1 <= sm["k"] <= max_agents \
            or not isinstance(sm.get("decisions_per_agent"), int) or sm["decisions_per_agent"] < 1:
        errors.append("smoke: {k: 1.., decisions_per_agent: 1.., max_wall_min: >0}")
    st = n["stop"]
    walls = [("smoke.max_wall_min", (sm or {}).get("max_wall_min"))]
    if cyc:
        bad = sorted(set(c.get("stop") or {}) - CYCLE_STOP_KEYS)
        if bad:
            errors.append(f"stop: in cycle mode only {sorted(CYCLE_STOP_KEYS)} (the length comes from lengths_cycle; "
                          f"got {bad})")
        if not _num(st.get("max_wall_factor")) or st["max_wall_factor"] < 1:
            errors.append("stop.max_wall_factor: a number >= 1")
    elif "game_days" in st:
        if "decisions_per_agent" in (c.get("stop") or {}):
            errors.append("stop: game_days and decisions_per_agent exclude each other")
        if not _num(st.get("game_days")) or st["game_days"] <= 0:
            errors.append("stop.game_days: a number > 0 (fractional allowed)")
        if not _num(st.get("max_wall_factor")) or st["max_wall_factor"] < 1:
            errors.append("stop.max_wall_factor: a number >= 1")
        if st.get("max_wall_min") is not None:
            walls.append(("stop.max_wall_min", st.get("max_wall_min")))
    else:
        if not isinstance(st.get("decisions_per_agent"), int) or isinstance(st.get("decisions_per_agent"), bool) \
                or st["decisions_per_agent"] < 1:
            errors.append("stop.decisions_per_agent: an integer >= 1 (or stop.game_days)")
        walls.append(("stop.max_wall_min", st.get("max_wall_min")))
    if st.get("count") not in COUNT_RULES:
        errors.append(f"stop.count: one of {COUNT_RULES}")
    if st.get("when") != "all":
        errors.append('stop.when: only "all" (every agent has N decisions) is supported')
    for where, v in walls:
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            errors.append(f"{where}: a number > 0")
    if n.get("base_arm") != "on":
        errors.append('base_arm: only "on" (the new setup; the OFF arm sets extended_commands false)')
    _check_settings("base_settings", n.get("base_settings"), settings_keys, errors)
    _check_setup("world_setup", n.get("world_setup"), errors)
    conds = c.get("conditions")
    if not isinstance(conds, list) or not conds:
        errors.append("conditions: a non-empty list")
        conds = []
    names = []
    for i, cd in enumerate(conds):
        if not isinstance(cd, dict) or not NAME_RE.match(str(cd.get("name") or "")) or cd["name"] == "smoke":
            errors.append(f"conditions[{i}].name: 1-40 letters, digits, _ or - (not 'smoke')")
            continue
        names.append(cd["name"])
        bad = sorted(set(cd) - {"name", "settings", "world_setup", "description"})
        if bad:
            errors.append(f"conditions[{i}] ({cd['name']}): unknown key(s) {bad}")
        _check_settings(f"conditions[{i}] ({cd['name']}).settings", cd.get("settings", {}), settings_keys, errors)
        _check_setup(f"conditions[{i}] ({cd['name']}).world_setup", cd.get("world_setup", {}), errors)
        if isinstance(cd.get("world_setup", {}), dict) and isinstance(n.get("world_setup"), dict):
            _check_day_clock(f"conditions[{i}] ({cd['name']}).world_setup (merged)", cell_setup(n, cd), errors)
    if len(set(names)) != len(names):
        errors.append(f"conditions: duplicate names {names}")
    o = n["order"]
    if o.get("scheme") != "world_blocks" or not isinstance(o.get("rotate"), bool):
        errors.append('order: {"scheme": "world_blocks", "rotate": true|false}')
    b = n["budget"]
    if not isinstance(b.get("max_usd_total"), (int, float)) or isinstance(b.get("max_usd_total"), bool) \
            or b["max_usd_total"] <= 0:
        errors.append("budget.max_usd_total: a number > 0")
    if not isinstance(b.get("usd_per_decision_prior"), (int, float)) or b["usd_per_decision_prior"] <= 0:
        errors.append("budget.usd_per_decision_prior: a number > 0")
    if cyc or "game_days" in st:
        b.setdefault("decisions_per_agent_hour_prior", CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"])
        if not _num(b.get("decisions_per_agent_hour_prior")) or b["decisions_per_agent_hour_prior"] <= 0:
            errors.append("budget.decisions_per_agent_hour_prior: a number > 0")
    if cyc and (not _num(b.get("measured_margin")) or b["measured_margin"] < 1):
        errors.append("budget.measured_margin: a number >= 1")
    _check_halt(c.get("halt"), errors)
    par = c.get("parallel")
    if par is not None:
        if not isinstance(par, dict) or set(par) - {"worlds"} or not isinstance(par.get("worlds"), int) \
                or isinstance(par.get("worlds"), bool) or not 1 <= par["worlds"] <= MAX_PARALLEL:
            errors.append(f'parallel: {{"worlds": 1..{MAX_PARALLEL}}} (worlds run at once)')
        elif par["worlds"] > 1 and not cyc:
            errors.append("parallel.worlds > 1: only in cycle mode (lengths_cycle); a block campaign runs one cell at a time")
    nm = c.get("names")
    if nm is not None and (not isinstance(nm, dict) or set(nm) - {"file"} or not isinstance(nm.get("file"), str)
                           or not nm["file"]):
        errors.append('names: {"file": "common/names.json"} (a path relative to BENCH) or null')
    r = n["recorder"]
    if not isinstance(r, dict) or set(r) - RECORDER_KEYS:
        errors.append(f"recorder: allowed keys {sorted(RECORDER_KEYS)}")
    else:
        obs = r.get("observers") or []
        if not isinstance(obs, list) or any(not isinstance(x, str) or not PLAYER_RE.match(x) or AGENT_RE.match(x)
                                            for x in obs):
            errors.append("recorder.observers: Minecraft names (3-16 letters, digits, _), not agent_NN")
        of = r.get("observers_file")
        if of is not None and (not isinstance(of, str) or not of or of.startswith("/")):
            errors.append("recorder.observers_file: a path relative to BENCH (a git-ignored local file, e.g. "
                          "research/optimization/overnight/campaigns/local_observers.json)")
    fb = n["flashback"]
    if not isinstance(fb, dict) or not isinstance(fb.get("enabled"), bool):
        errors.append("flashback: {enabled: true|false}")
    d = n["disk"]
    if not isinstance(d.get("min_free_gb"), (int, float)) or d["min_free_gb"] < 0:
        errors.append("disk.min_free_gb: a number >= 0")
    return n, errors


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_cycle(c: dict) -> bool:
    """A campaign in cycle mode (lengths_cycle: worlds in order until the budget; STUDY_DESIGN.md section 2)."""
    return isinstance(c, dict) and "lengths_cycle" in c


def parallel_worlds(c: dict) -> int:
    """W, the number of worlds a campaign runs at once (parallel.worlds, default 1)."""
    par = (c or {}).get("parallel") if isinstance(c, dict) else None
    w = par.get("worlds") if isinstance(par, dict) else None
    return w if isinstance(w, int) and not isinstance(w, bool) and w >= 1 else 1


def load_observers_file(path: Path) -> tuple[list[str], list[str]]:
    """(observer names, problems) from a local observers file: {"observers": ["Name", ...]} (or a bare list). A
    missing file is not an error here (the kit warns: the campaign then runs without an observer)."""
    p = Path(path)
    if not p.exists():
        return [], []
    try:
        doc = json.loads(p.read_text())
    except (OSError, ValueError) as e:
        return [], [f"{p.name}: {type(e).__name__}: {e}"]
    names = doc.get("observers") if isinstance(doc, dict) else doc
    if not isinstance(names, list) or any(not isinstance(x, str) or not PLAYER_RE.match(x) or AGENT_RE.match(x)
                                          for x in names):
        return [], [f"{p.name}: observers must be a list of Minecraft names (3-16 letters, digits, _), not agent_NN"]
    return list(dict.fromkeys(names)), []


def allocate_ports(w: int, base_mc: int, base_ms: int, is_free, reserved=(), max_scan: int = 400) -> list[dict]:
    """Ports for runner slots 1..w: [{slot, mc_port, mindserver_port}]. Slot s prefers base + (s - 1); a port that is
    busy (is_free(port) false), reserved, or already given to another slot (Minecraft and MindServer ports never
    share a number) is skipped for the next one up. Raises RuntimeError when max_scan ports were tried."""
    taken = set(reserved) | RESERVED_PORTS
    out: list[dict] = []

    def pick(start: int) -> int:
        p = start
        for _ in range(max_scan):
            if 1024 < p < 65536 and p not in taken and is_free(p):
                taken.add(p)
                return p
            p += 1
        raise RuntimeError(f"no free port in {start}..{start + max_scan - 1}")
    # the bases themselves are claimed first, so slot 1 keeps --mc-port / --mindserver-port when they are free
    for s in range(1, w + 1):
        out.append({"slot": s, "mc_port": pick(base_mc + s - 1), "mindserver_port": None})
    for o in out:
        o["mindserver_port"] = pick(base_ms + o["slot"] - 1)
    return out


def _check_cycle(c: dict, n: dict, pool_worlds: list[str] | None, errors: list) -> None:
    lc = c.get("lengths_cycle")
    if not isinstance(lc, list) or not lc or not all(_num(x) and x > 0 for x in lc):
        errors.append("lengths_cycle: a non-empty list of in-game day counts > 0 (fractional allowed)")
    if not isinstance(c.get("until_budget", True), bool):
        errors.append("until_budget: true or false")
    mw = c.get("max_worlds")
    if mw is not None and (not isinstance(mw, int) or isinstance(mw, bool) or mw < 1):
        errors.append("max_worlds: an integer >= 1 (finished worlds), or leave it out")
    if c.get("until_budget") is False and mw is None:
        errors.append("until_budget false needs max_worlds")
    if c.get("smoke_world") is not None:
        errors.append("smoke_world: must be null in cycle mode (every world is a data world; run a short test "
                      "campaign instead)")
    conds = c.get("conditions")
    if isinstance(conds, list) and len(conds) != 1:
        errors.append("conditions: cycle mode runs exactly one condition (only the seed varies)")
    w = c.get("worlds")
    worlds = list(pool_worlds or [])
    if w is not None:
        if not isinstance(w, dict) or set(w) - {"ids"} or not isinstance(w.get("ids"), list) or not w["ids"] \
                or len(set(w["ids"])) != len(w["ids"]):
            errors.append('worlds: in cycle mode leave it out (every accepted pool world, in order) or give '
                          '{"ids": [...]} (that order)')
        else:
            worlds = list(w["ids"])
            if pool_worlds is not None:
                miss = [x for x in worlds if x not in pool_worlds]
                if miss:
                    errors.append(f"worlds.ids {miss} are not accepted worlds of pool {c.get('pool')}")
    n["_worlds"] = worlds


def _check_halt(h, errors: list) -> None:
    if h is None:
        return
    if not isinstance(h, dict):
        errors.append("halt: an object")
        return
    bad = sorted(set(h) - HALT_KEYS)
    if bad:
        errors.append(f"halt: unknown key(s) {bad} (allowed {sorted(HALT_KEYS)})")
    for k, v in h.items():
        if k == "agent_exit_exempt":
            if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v):
                errors.append("halt.agent_exit_exempt: a list of clean_kill message prefixes")
        elif k == "notify":
            if not isinstance(v, bool):
                errors.append("halt.notify: true or false")
        elif k in HALT_KEYS and (not _num(v) or v <= 0):
            errors.append(f"halt.{k}: a number > 0")


def cell_settings(n: dict, cond: dict) -> dict:
    """Mindcraft settings a condition adds to the arm's: the base settings, then the condition's, then the forced
    campaign settings (chat_ingame false), then observer_names = recorder.observers (logging only in the agents;
    common/conditions.py keeps it out of the condition_id)."""
    s = dict(n.get("base_settings") or {})
    s.update(cond.get("settings") or {})
    s.update(FORCED_SETTINGS)
    s["observer_names"] = list((n.get("recorder") or {}).get("observers") or [])
    return s


def cell_setup(n: dict, cond: dict) -> dict:
    return _merge(n.get("world_setup") or {}, cond.get("world_setup") or {})


def recorder_overrides(n: dict) -> dict:
    """The --recorder-config JSON for run_world.py from the campaign's recorder block."""
    r = n.get("recorder") or {}
    out: dict = {}
    obs: dict = {}
    if "observers" in r:
        obs["names"] = list(r.get("observers") or [])
    if "spy_whispers" in r:
        obs["spy_whispers"] = bool(r["spy_whispers"])
    if "allowed_commands" in r:
        obs["allowed_commands"] = list(r["allowed_commands"])
    if obs:
        out["observers"] = obs
    for k in ("sampling", "record", "map"):
        if isinstance(r.get(k), dict):
            out[k] = copy.deepcopy(r[k])
    return out


def cell_name(world: str, condition: str) -> str:
    return f"{world}__{condition}"


def rotated(conds: list, i: int, rotate: bool) -> list:
    if not rotate or not conds:
        return list(conds)
    j = i % len(conds)
    return list(conds[j:]) + list(conds[:j])


def plan_cells(n: dict) -> list[dict]:
    """Every cell in run order: the smoke cell (block 0), then block b = world b (1-based), conditions rotated."""
    st, sm = n["stop"], n["smoke"]
    conds = n.get("conditions") or []
    cells: list[dict] = []
    if n.get("smoke_world") and conds:
        c0 = conds[0]
        cells.append({"cell": cell_name(n["smoke_world"], "smoke"), "kind": "smoke", "block": 0,
                      "world": n["smoke_world"], "condition": "smoke", "condition_settings_from": c0["name"],
                      "k": sm["k"], "n": sm["decisions_per_agent"], "count": st["count"],
                      "max_wall_s": float(sm["max_wall_min"]) * 60, "settings": cell_settings(n, c0),
                      "world_setup": cell_setup(n, c0)})
    if is_cycle(n):
        return cells   # cycle mode: the plan comes from the ledger (cycle_state / cycle_cell)
    gd = st.get("game_days")
    for b, w in enumerate(n.get("_worlds") or [], start=1):
        for pos, c in enumerate(rotated(conds, b - 1, n["order"].get("rotate", True))):
            cell = {"cell": cell_name(w, c["name"]), "kind": "cell", "block": b, "pos": pos, "world": w,
                    "condition": c["name"], "k": n["k"], "count": st["count"], "settings": cell_settings(n, c),
                    "world_setup": cell_setup(n, c)}
            if gd:
                f = day_length_factor(cell["world_setup"])
                cell.update({"n": None, "game_days": float(gd), "day_length_factor": f,
                             "max_wall_s": float(st["max_wall_min"]) * 60 if st.get("max_wall_min")
                             else max_wall_s_for(gd, st.get("max_wall_factor", 1.5), f),
                             "est_decisions": n["k"] * world_hours(gd, f) * float(
                                 n["budget"].get("decisions_per_agent_hour_prior",
                                                 CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))})
            else:
                cell.update({"n": st["decisions_per_agent"], "max_wall_s": float(st["max_wall_min"]) * 60})
            cells.append(cell)
    return cells


def world_hours(days: float, day_factor: float = 1.0) -> float:
    """Real hours of `days` in-game days at 20 ticks per second (a day is 20 minutes x the day length factor)."""
    return float(days) * min_per_game_day(day_factor) / 60.0


def max_wall_s_for(days: float, factor: float = 1.5, day_factor: float = 1.0) -> float:
    """The safety stop of a game-day world: max_wall_factor x days x 20 min x the day length factor (the factor is
    of the slowed day)."""
    return float(factor) * float(days) * min_per_game_day(day_factor) * 60.0


def blocks(cells: list[dict]) -> list[list[dict]]:
    out: dict[int, list] = {}
    for c in cells:
        out.setdefault(c["block"], []).append(c)
    return [out[b] for b in sorted(out)]


# --------------------------------------------------------------------------------------------- ledger
_LEDGER_LOCK = threading.Lock()


def ledger_append(path: Path, rec: dict) -> dict:
    """Append one record (fsynced). Adds t if missing. Never rewrites earlier lines. Safe from several threads (the
    parallel worlds of a campaign): one lock, one write per record."""
    rec = {"t": round(time.time(), 3), **rec}
    line = json.dumps(rec, separators=(",", ":"), default=str) + "\n"
    with _LEDGER_LOCK:
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode())
            os.fsync(fd)
        finally:
            os.close(fd)
    return rec


def ledger_read(path: Path) -> list[dict]:
    """Every complete, parseable line (a torn last line from a crash is ignored)."""
    out: list[dict] = []
    p = Path(path)
    if not p.exists():
        return out
    with open(p, "rb") as fh:
        for raw in fh:
            if not raw.endswith(b"\n"):
                break
            try:
                out.append(json.loads(raw))
            except ValueError:
                continue
    return out


def replay(records: list[dict]) -> dict:
    """{cell: {"attempts": highest attempt seen, "open": attempt started without an end (or None), "last_end": the
    last end record (or None), "ends": [...]}}"""
    st: dict = {}
    for r in records:
        c = r.get("cell")
        if not c:
            continue
        s = st.setdefault(c, {"attempts": 0, "open": None, "last_end": None, "ends": []})
        att = int(r.get("attempt") or 0)
        s["attempts"] = max(s["attempts"], att)
        if r.get("event") == "start":
            s["open"] = att
        elif r.get("event") == "end":
            if s["open"] == att:
                s["open"] = None
            s["last_end"] = r
            s["ends"].append(r)
    return st


def next_action(state: dict | None, max_attempts: int = 3) -> tuple[str, int, str]:
    """(action, attempt to run, why) for one cell. action: run | crashed (set the open attempt aside, then run the
    next) | skip."""
    if not state:
        return "run", 1, "not started yet"
    if state.get("open"):
        att = state["open"] + 1
        if att > max_attempts:
            return "skip", state["open"], f"attempt {state['open']} crashed and {max_attempts} attempts are used up"
        return "crashed", att, f"attempt {state['open']} started but has no end record (crash); runs again from a fresh pool copy"
    e = state.get("last_end") or {}
    status, reason = e.get("status"), e.get("stop_reason")
    nxt = state.get("attempts", 0) + 1
    if status == "done":
        return "skip", state.get("attempts", 0), "done"
    if status == "partial" and reason in KEEP_PARTIAL:
        return "skip", state.get("attempts", 0), f"partial ({reason}); kept"
    if status == "skipped":   # skip records carry attempt 0, so they use up no attempt
        return "run", nxt, f"skipped earlier ({reason})"
    if nxt > max_attempts:
        return "skip", state.get("attempts", 0), f"{status} ({reason}) and {max_attempts} attempts are used up"
    return "run", nxt, f"{status} ({reason}) earlier; runs again"


def cell_status(meta: dict | None) -> tuple[str, str | None]:
    """Ledger status of a finished cell from its run_meta.json: done | partial | failed."""
    if not meta:
        return "failed", "no run_meta.json"
    s = str(meta.get("status") or "")
    reason = (meta.get("stop") or {}).get("reason")
    if s == "ok" and reason in ("decisions_reached", "game_days_reached"):
        return "done", reason
    if s.startswith("stopped:"):
        return "partial", reason or s.split(":", 1)[1].strip()
    if s == "interrupted by user":
        return "partial", reason or "sigint"
    return "failed", reason or s or "unknown"


def next_batch(records: list[dict]) -> int:
    return 1 + max((int(r.get("batch") or 0) for r in records), default=0)


# --------------------------------------------------------------------------------------------- budget
def usd_per_decision(prior: float, spent_usd: float, decisions: int, min_decisions: int = MEASURED_MIN_DECISIONS) \
        -> tuple[float, str]:
    """The measured rate once the campaign has min_decisions decisions with spend, else the prior."""
    if decisions >= min_decisions and spent_usd > 0:
        return spent_usd / decisions, f"measured ({decisions} decisions, ${spent_usd:.4f})"
    return prior, "prior"


def project_cell_usd(cell: dict, rate: float) -> float:
    """K x N decisions (or, for a game-day cell, its expected decisions at the prior rate per agent-hour) x USD per
    decision. A cycle-mode cell carries its own projection (est_usd)."""
    if cell.get("est_usd") is not None:
        return float(cell["est_usd"])
    if cell.get("n") is None:
        return float(cell.get("est_decisions") or 0) * rate
    return cell["k"] * cell["n"] * rate


def block_decision(spent: float, todo: list[dict], rate: float, cap: float) -> tuple[bool, float, str]:
    """Before a block: (run it?, projected USD of its cells still to run, message)."""
    need = sum(project_cell_usd(c, rate) for c in todo)
    if spent + need > cap:
        return False, need, (f"budget: ${spent:.4f} spent + ${need:.4f} projected for {len(todo)} cell(s) of the block "
                             f"> max_usd_total ${cap:.2f}; block skipped")
    return True, need, f"budget: ${spent:.4f} spent + ${need:.4f} projected <= ${cap:.2f}"


def in_cell_over(spent: float, cell: dict, done_decisions: int, rate: float, cap: float, margin_decisions: int = 20) \
        -> tuple[bool, float]:
    """During a cell: would spend + the rest of this cell (+ a margin of margin_decisions per agent) exceed the cap?
    A game-day cell (it must run its full length to count) is stopped only by a hard breach: spend > cap."""
    if cell.get("game_days"):
        return hard_cap_breached(spent, cap), 0.0
    rest = max(0, cell["k"] * cell["n"] - done_decisions) * rate
    margin = cell["k"] * margin_decisions * rate
    return spent + rest + margin > cap, rest


def hard_cap_breached(spent: float, cap: float) -> bool:
    return spent > cap


# --------------------------------------------------------------------------------------------- cycle mode
def _cycle_ends(records: list[dict]) -> list[dict]:
    return [r for r in records if r.get("event") == "end" and r.get("kind") == "cell" and r.get("cell")]


def cycle_state(n: dict, records: list[dict], pool_worlds: list[str] | None = None,
                in_flight: list[dict] | None = None) -> dict:
    """Where a cycle campaign stands, from its ledger: the finished (done) and excluded worlds in ledger order, the
    open attempts (a start without an end: the kit was killed, or, in a live session, a running world), the pool
    worlds used so far (a world with any start record is never run again), the next slot, its length and the next
    unused pool world.
    The next slot is the lowest slot that no finished world and no world in flight holds (in_flight: [{world, slot}]
    of the worlds this session runs now, whose start record may not be written yet). With one world at a time that is
    the number of finished worlds, as before; an excluded world (error or stopped_by_halt) frees its slot."""
    cyc = list(n["lengths_cycle"])
    worlds = list(pool_worlds if pool_worlds is not None else (n.get("_worlds") or []))
    used: list[str] = []
    for r in records:
        if r.get("kind") == "cell" and r.get("event") == "start" and r.get("world_id") not in used:
            used.append(r.get("world_id"))
    fl = list(in_flight or [])
    for f in fl:
        if f.get("world") and f["world"] not in used:
            used.append(f["world"])
    done = [r for r in _cycle_ends(records) if r.get("status") == "done"]
    excluded = [r for r in _cycle_ends(records) if r.get("status") != "done"]
    st = replay([r for r in records if r.get("kind") == "cell"])
    open_ = [c for c, s in st.items() if s.get("open")]
    claimed = {r["slot"] if isinstance(r.get("slot"), int) else i for i, r in enumerate(done)}
    claimed |= {f["slot"] for f in fl if isinstance(f.get("slot"), int)}
    slot = next(i for i in range(len(claimed) + 1) if i not in claimed)
    nxt = next((w for w in worlds if w not in used), None)
    return {"slot": slot, "length_days": cyc[slot % len(cyc)], "world": nxt, "used": used, "done": done,
            "excluded": excluded, "open": open_, "pool_left": [w for w in worlds if w not in used],
            "in_flight": len(fl)}


def cycle_cell(n: dict, world: str, slot: int, days: float, est_usd: float | None = None) -> dict:
    cond = n["conditions"][0]
    st = n["stop"]
    f = campaign_day_factor(n, cond)
    return {"cell": cell_name(world, cond["name"]), "kind": "cell", "block": slot + 1, "slot": slot, "pos": 0,
            "world": world, "condition": cond["name"], "k": n["k"], "n": None, "game_days": float(days),
            "day_length_factor": f, "count": st.get("count", "non_empty"),
            "max_wall_s": max_wall_s_for(days, st.get("max_wall_factor", 1.5), f),
            "settings": cell_settings(n, cond), "world_setup": cell_setup(n, cond), "est_usd": est_usd}


def measured_world_hour_usd(records: list[dict], kind: str = "cell") -> tuple[float | None, str]:
    """USD per world-hour over the finished worlds of a cycle campaign (kind "cell") or of a capacity ramp (kind
    "capacity"), or None. A world's hours: its length_days x 20 min x its day_length_factor (ledger end record; 1 when
    absent, as in every record before 2026-11-29)."""
    ends = [r for r in records if r.get("event") == "end" and r.get("kind") == kind and r.get("cell")]
    done = [r for r in ends if r.get("status") == "done" and _num(r.get("usd"))
            and _num(r.get("length_days")) and r["length_days"] > 0]
    hours = sum(world_hours(r["length_days"], day_length_factor({"day_length_factor": r.get("day_length_factor", 1)}))
                for r in done)
    usd = sum(float(r["usd"]) for r in done)
    if hours > 0 and usd > 0:
        return usd / hours, f"{len(done)} finished world(s), ${usd:.4f} over {hours:.3f} world-hours"
    return None, "no finished world yet"


def project_world_usd(n: dict, days: float, records: list[dict]) -> tuple[float, str]:
    """The high estimate for a world of `days` in-game days: hours = days x 20/60 x day_length_factor; prior hours x k x
    decisions_per_agent_hour_prior x usd_per_decision_prior until a world has finished, then the measured USD per
    world-hour of the finished worlds x measured_margin."""
    b = n["budget"]
    h = world_hours(days, campaign_day_factor(n))
    m, why = measured_world_hour_usd(records)
    if m is not None:
        mm = float(b.get("measured_margin", 1.25))
        return h * m * mm, f"measured ${m:.4f}/world-hour x {mm:g} ({why})"
    dph = float(b.get("decisions_per_agent_hour_prior", CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))
    upd = float(b.get("usd_per_decision_prior", CYCLE_BUDGET_DEFAULTS["usd_per_decision_prior"]))
    return h * n["k"] * dph * upd, (f"prior {h:.2f} h x {n['k']} agents x {dph:g} decisions/agent-hour x "
                                    f"${upd:g}/decision")


def reserve_decision(spent: float, reservations: list[float], projected: float, cap: float) -> tuple[bool, float, str]:
    """Before a world starts while others run: (start it?, the USD reserved for the running worlds, message). Each
    running world reserves what it may still spend at its projection (its est_usd minus its spend so far, at least 0);
    the spend so far (every world's, finished, running and excluded) + the reservations + the new world's projection
    must fit the cap."""
    res = sum(max(0.0, float(r)) for r in reservations)
    rem = cap - spent - res
    if projected > rem:
        return False, res, (f"budget: ${spent:.4f} spent + ${res:.4f} reserved for {len(reservations)} running world(s), "
                            f"${max(rem, 0):.4f} left of ${cap:.2f}; the next world needs ${projected:.4f} at the high "
                            "estimate")
    return True, res, (f"budget: ${spent:.4f} spent + ${res:.4f} reserved for {len(reservations)} running world(s) + "
                       f"${projected:.4f} projected <= ${cap:.2f}")


def world_budget_decision(spent: float, projected: float, cap: float) -> tuple[bool, str]:
    """Before a world: start it only if the spend so far plus its projection fits the cap."""
    rem = cap - spent
    if projected > rem:
        return False, (f"budget: ${spent:.4f} spent, ${rem:.4f} left of ${cap:.2f}; the next world needs "
                       f"${projected:.4f} at the high estimate")
    return True, f"budget: ${spent:.4f} spent + ${projected:.4f} projected <= ${cap:.2f}"


def simulate_cycle(n: dict, spent: float = 0.0, max_n: int = 1000) -> list[tuple[float, float]]:
    """The worlds a fresh cycle campaign would run at the prior: [(days, usd)] until the budget or max_worlds."""
    out: list[tuple[float, float]] = []
    cap = float(n["budget"]["max_usd_total"])
    mw = n.get("max_worlds")
    cyc = list(n["lengths_cycle"])
    while len(out) < max_n and (mw is None or len(out) < mw):
        d = cyc[len(out) % len(cyc)]
        u, _ = project_world_usd(n, d, [])
        if spent + u > cap:
            break
        spent += u
        out.append((d, u))
    return out


# --------------------------------------------------------------------------------------------- exclusion
def mark_excluded(run_dir: Path, reason: str, info: dict | None = None) -> dict:
    """Mark a world folder as excluded (STUDY_DESIGN.md section 7: kept for debugging, skipped by analysis): an
    EXCLUDED file (appended, never replaced) and run_meta.json excluded / exclude_reason / excluded_at (when
    run_meta.json exists; it is never created here)."""
    d = Path(run_dir)
    out = {"run_dir": str(d), "marker": None, "run_meta": False}
    if not d.is_dir():
        return out
    t = time.time()
    rec = {"excluded": True, "reason": reason, "t": round(t, 3), "at": time.strftime("%Y-%m-%d %H:%M:%S"), **(info or {})}
    with open(d / "EXCLUDED", "a") as f:
        f.write(f"EXCLUDED: {reason}\n" + json.dumps(rec, default=str) + "\n")
    out["marker"] = str(d / "EXCLUDED")
    mp = d / "run_meta.json"
    if mp.exists():
        try:
            meta = json.loads(mp.read_text())
        except ValueError:
            meta = None
        if isinstance(meta, dict):
            meta.update({"excluded": True, "exclude_reason": reason, "excluded_at": rec["at"]})
            if info:
                meta["exclude_info"] = info
            mp.write_text(json.dumps(meta, indent=2, default=str))
            out["run_meta"] = True
    return out


def is_excluded(run_dir: Path) -> bool:
    d = Path(run_dir)
    if (d / "EXCLUDED").exists():
        return True
    try:
        return bool(json.loads((d / "run_meta.json").read_text()).get("excluded"))
    except (OSError, ValueError):
        return False


def tripped(meta: dict | None) -> list[str]:
    """Detectors that tripped in a world (run_meta.halt.verdicts), whether or not they ended it."""
    v = ((meta or {}).get("halt") or {}).get("verdicts") or {}
    return sorted(k for k, x in v.items() if isinstance(x, dict) and x.get("verdict") == "tripped")


def halt_line(reason: str, resume_cmd: str) -> str:
    return f"CAMPAIGN HALTED: {reason}; fix, then resume with {resume_cmd}"


# --------------------------------------------------------------------------------------------- files
def gzip_targets(run_dir: Path) -> list[Path]:
    d = Path(run_dir)
    out = [d / "recorder" / "events.jsonl", d / "recorder" / "map_tiles.jsonl"]
    out += sorted(p for p in (d / "mindcraft").glob("*.jsonl") if p.name != "mindcraft_main.jsonl")
    return [p for p in out if p.is_file()]


def _sha(path: Path, opener=open) -> str:
    h = hashlib.sha256()
    with opener(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gzip_file(path: Path, mode: str) -> dict:
    """mode keep: write path.gz and keep path; replace: also remove path once path.gz reads back identical."""
    if mode not in ("keep", "replace"):
        raise ValueError("gzip mode: keep or replace")
    p = Path(path)
    gz = p.with_name(p.name + ".gz")
    if gz.exists():
        return {"file": str(p), "skipped": "a .gz already exists"}
    tmp = gz.with_name(gz.name + ".part")
    with open(p, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    a, b = _sha(p), _sha(tmp, gzip.open)
    if a != b:
        return {"file": str(p), "error": "the .gz did not read back identical; original kept", "gz_part": str(tmp)}
    tmp.replace(gz)
    rec = {"file": str(p), "gz": str(gz), "sha256": a, "bytes": p.stat().st_size, "gz_bytes": gz.stat().st_size}
    if mode == "replace":
        p.unlink()
        rec["original_removed"] = True
    return rec


def scan_paths(paths: list[Path], secret: str, scan_dir) -> list[str]:
    """Files under the given folders (scan_dir = api_kit.scan_for_secret) or the given files that hold the secret."""
    hits: list[str] = []
    forms = None
    for p in paths:
        p = Path(p)
        if p.is_dir() and not p.is_symlink():
            hits += [str(p / h) for h in scan_dir(p, secret)]
        elif p.is_file() and not p.is_symlink():
            if forms is None:
                from api_kit import secret_forms  # noqa: PLC0415
                forms = [f.encode() for f in secret_forms(secret)]
            try:
                data = p.read_bytes()
            except OSError:
                continue
            if any(f in data for f in forms):
                hits.append(str(p))
    return hits


# --------------------------------------------------------------------------------------------- capacity ramp
# --plan capacity (QUESTIONS.md Q37, 2026-11-28): W = 1, 2, 3, ... worlds at a time, each running `days` (1) in-game
# days; the ramp stops at the first step where a rule below holds. Agent restarts are recorded, not a stop (the ramp
# measures). Rules can be changed with --ramp-rules '{...}' (recorded in the ledger and the summary).
CAPACITY_RULES = {
    "tps_min": 19.5,             # a world's ticks per second over its day below this (game time / wall time between
                                 # the console clock readings at the agents' start and at the stop)
    "dpah_drop": 0.15,           # the step's mean decisions per agent-hour more than this share below the W=1 step's
    "pressure_levels": [2, 4],   # macOS memory pressure levels that count (2 warn, 4 critical) ...
    "pressure_min_samples": 1,   # ... in at least this many of the kit's 5 s machine samples during the step
    "swap_growth_gb": 2.0,       # swap at its highest during the step minus swap at the step's start
    "api_error_share": 0.01,     # share of model calls with a 429 or a 529 (overloaded) on any attempt
    "detectors_ignored": ["agent_exit", "agent_quit"],   # any other tripped halt detector stops the ramp
    "live_pressure_levels": [4],  # during a step, checked every 5 s: stop the step's worlds at once (machine safety)
    "live_swap_growth_gb": 2.0,
}
CAPACITY_DEFAULTS = {"ramp_max": 5, "days": 1.0}
CAPACITY_RULE_NAMES = ("world_failed", "tps", "dpah", "memory_pressure", "swap", "api_errors", "detector")


def capacity_rules(over: dict | None = None) -> tuple[dict, list[str]]:
    """CAPACITY_RULES with the known keys of `over`; (rules, errors for unknown keys or bad values)."""
    r = copy.deepcopy(CAPACITY_RULES)
    errs = []
    for k, v in (over or {}).items():
        if k not in r:
            errs.append(f"ramp rules: unknown key {k!r} (allowed {sorted(r)})")
        elif isinstance(r[k], list):
            if not isinstance(v, list):
                errs.append(f"ramp rules: {k} must be a list")
            else:
                r[k] = list(v)
        elif not _num(v) or v < 0:
            errs.append(f"ramp rules: {k} must be a number >= 0")
        else:
            r[k] = v
    return r, errs


def capacity_world_usd(n: dict, days: float) -> float:
    """The high estimate for one ramp world, at the campaign's priors: days x 20/60 h x day_length_factor x k x
    decisions per agent-hour x USD per decision."""
    b = n.get("budget") or {}
    dph = float(b.get("decisions_per_agent_hour_prior", CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))
    upd = float(b.get("usd_per_decision_prior", CYCLE_BUDGET_DEFAULTS["usd_per_decision_prior"]))
    return world_hours(days, campaign_day_factor(n)) * int(n["k"]) * dph * upd


def capacity_cost(n: dict, ramp_max: int, days: float) -> dict:
    """The dry-run cost estimate of a whole ramp W = 1..ramp_max: step W runs W worlds, so W_max (W_max + 1) / 2
    worlds in all, each at capacity_world_usd()."""
    b = n.get("budget") or {}
    dph = float(b.get("decisions_per_agent_hour_prior", CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))
    upd = float(b.get("usd_per_decision_prior", CYCLE_BUDGET_DEFAULTS["usd_per_decision_prior"]))
    per = capacity_world_usd(n, days)
    f = campaign_day_factor(n)
    steps = [{"w": w, "worlds": w, "est_usd": w * per, "cum_usd": per * w * (w + 1) / 2} for w in range(1, ramp_max + 1)]
    worlds = ramp_max * (ramp_max + 1) // 2
    fx = "" if f == 1.0 else f" x {f:g}"
    return {"per_world_usd": per, "hours_per_world": world_hours(days, f), "worlds": worlds, "total_usd": worlds * per,
            "steps": steps, "k": int(n["k"]), "days": float(days), "dpah_prior": dph, "usd_per_decision_prior": upd,
            "day_length_factor": f,
            "formula": (f"total = W_max(W_max+1)/2 worlds x days x 20/60 h{' x day_length_factor' if fx else ''} x K x "
                        f"decisions/agent-hour x $/decision = "
                        f"{worlds} x {float(days):g} x 20/60{fx} x {int(n['k'])} x {dph:g} x ${upd:g} = ${worlds * per:.2f}")}


def capacity_cell(n: dict, world: str, w: int, idx: int, days: float, est_usd: float | None = None) -> dict:
    """One ramp world: step w, its idx-th world (0-based; runner slot idx + 1). Named <world>__capW<w>."""
    cond = (n.get("conditions") or [{"name": "base"}])[0]
    st = n.get("stop") or {}
    f = campaign_day_factor(n, cond)
    return {"cell": f"{world}__capW{w}", "kind": "capacity", "block": w, "slot": idx, "pos": idx, "world": world,
            "condition": f"capW{w}", "k": n["k"], "n": None, "game_days": float(days), "day_length_factor": f,
            "count": st.get("count", "non_empty"), "max_wall_s": max_wall_s_for(days, st.get("max_wall_factor", 1.5), f),
            "settings": cell_settings(n, cond), "world_setup": cell_setup(n, cond), "est_usd": est_usd}


def capacity_plan(n: dict, ramp_max: int, days: float) -> list[dict]:
    """Steps W = 1..ramp_max; step W uses the first W pool worlds (the same seeds in every step, so the steps differ
    only in how many worlds run at once)."""
    worlds = list(n.get("_worlds") or [])
    per = capacity_world_usd(n, days)
    out = []
    for w in range(1, ramp_max + 1):
        out.append({"w": w, "cells": [capacity_cell(n, worlds[i], w, i, days, per) for i in range(min(w, len(worlds)))],
                    "est_usd": w * per})
    return out


def _calls_429_529(calls: list[dict]) -> int:
    n = 0
    for c in calls:
        st = [s for s in (c.get("http_errors") or []) if isinstance(s, int)]
        if isinstance(c.get("status"), int):
            st.append(c["status"])
        if 429 in st or 529 in st:
            n += 1
    return n


def world_capacity_metrics(meta: dict | None, calls: list[dict], usd: float | None = None) -> dict:
    """One ramp world from its run_meta.json and llm_call records: TPS over the day, decisions per agent-hour,
    restarts, tripped detectors, model calls with 429/529, latency, cost."""
    m = meta or {}
    st = m.get("stop") or {}
    c0, c1 = m.get("clock_at_agents_start") or {}, m.get("clock_at_stop") or {}
    tps = None
    if _num(c0.get("gametime")) and _num(c1.get("gametime")) and _num(c0.get("wall")) and _num(c1.get("wall")) \
            and c1["wall"] > c0["wall"]:
        tps = (c1["gametime"] - c0["gametime"]) / (c1["wall"] - c0["wall"])
    wall = st.get("wall_s")
    if not _num(wall) and _num(m.get("t_stop_begin")) and _num(m.get("t_mindcraft_start")):
        wall = m["t_stop_begin"] - m["t_mindcraft_start"]
    dec = st.get("decisions_at_stop") if isinstance(st.get("decisions_at_stop"), dict) else {}
    k = int(m.get("k") or (m.get("plan") or {}).get("k") or len(dec) or 0)
    ndec = sum(int(v or 0) for v in dec.values())
    dpah = ndec / (k * wall / 3600.0) if k and _num(wall) and wall > 0 else None
    cnt = (m.get("halt") or {}).get("counts") or {}
    ok = [x for x in calls if x.get("ok")]
    lat = sorted(float(x["latency_s"]) for x in ok if _num(x.get("latency_s")))

    def q(p):
        return lat[min(len(lat) - 1, int(p * (len(lat) - 1) + 0.5))] if lat else None
    status, reason = cell_status(meta)
    return {"status": status, "stop_reason": reason, "tps": tps, "tps_min_seen": (m.get("halt") or {}).get("tps_min_seen"),
            "wall_s": wall, "k": k, "decisions": ndec, "dpah": dpah,
            "restarts": int(cnt.get("agent_exits") or 0) + int(cnt.get("agent_restarts") or 0),
            "trips": tripped(meta), "calls": len(calls), "calls_ok": len(ok),
            "calls_failed": sum(1 for x in calls if not x.get("ok") and not x.get("aborted")),
            "calls_429_529": _calls_429_529(calls), "latencies": lat, "p50_latency_s": q(.5), "p95_latency_s": q(.95),
            "usd": usd}


def machine_metrics(rows: list[dict], swap0: float | None = None) -> dict:
    """The kit's machine samples of one step (common/sysmon.py rows): CPU, RAM, swap, memory pressure."""
    def col(name):
        out = []
        for r in rows:
            try:
                v = r.get(name)
                out.append(float(v)) if v not in (None, "") else None
            except (TypeError, ValueError):
                pass
        return out
    cpu, used, avail, swap = col("cpu_pct"), col("mem_used_gb"), col("mem_available_gb"), col("swap_used_gb")
    java, node = col("rss_java_gb"), col("rss_node_gb")
    levels: dict[str, int] = {}
    for r in rows:
        lv = str(r.get("pressure_level") or "")
        if lv:
            lv = str(int(float(lv)))
            levels[lv] = levels.get(lv, 0) + 1
    s0 = swap0 if swap0 is not None else (swap[0] if swap else None)
    return {"samples": len(rows), "cpu_mean": sum(cpu) / len(cpu) if cpu else None, "cpu_max": max(cpu) if cpu else None,
            "ram_used_max_gb": max(used) if used else None, "ram_available_min_gb": min(avail) if avail else None,
            "swap_start_gb": s0, "swap_max_gb": max(swap) if swap else None, "swap_end_gb": swap[-1] if swap else None,
            "swap_growth_gb": (max(swap) - s0) if swap and s0 is not None else None, "pressure_counts": levels,
            "rss_java_max_gb": max(java) if java else None, "rss_node_max_gb": max(node) if node else None}


def capacity_step(w: int, worlds: list[dict], machine: dict) -> dict:
    """A ramp step's record from its worlds' metrics (world_capacity_metrics, plus cell/world names) and the
    machine's (machine_metrics)."""
    dp = [x["dpah"] for x in worlds if _num(x.get("dpah"))]
    tps = [x["tps"] for x in worlds if _num(x.get("tps"))]
    calls = sum(int(x.get("calls") or 0) for x in worlds)
    bad = sum(int(x.get("calls_429_529") or 0) for x in worlds)
    lat = sorted(v for x in worlds for v in (x.get("latencies") or []))

    def q(p):
        return lat[min(len(lat) - 1, int(p * (len(lat) - 1) + 0.5))] if lat else None
    usd = [x["usd"] for x in worlds if _num(x.get("usd"))]
    return {"w": w, "worlds": [{k: v for k, v in x.items() if k != "latencies"} for x in worlds], "machine": machine,
            "dpah_mean": sum(dp) / len(dp) if dp else None, "dpah_min": min(dp) if dp else None,
            "tps_min": min(tps) if tps else None, "calls": calls, "calls_429_529": bad,
            "api_error_share": bad / calls if calls else 0.0, "p50_latency_s": q(.5), "p95_latency_s": q(.95),
            "usd": sum(usd) if usd else 0.0, "restarts": sum(int(x.get("restarts") or 0) for x in worlds)}


def capacity_verdict(step: dict, base: dict | None, rules: dict) -> list[str]:
    """The stop rules that hold for a step ([] = the step passed). base: the W=1 step (None while it is the W=1
    step itself; the decision-rate rule then has nothing to compare)."""
    out: list[str] = []
    ign = set(rules.get("detectors_ignored") or [])
    for x in step.get("worlds") or []:
        name = x.get("cell") or x.get("world")
        if x.get("status") != "done":
            out.append(f"world_failed: {name} did not finish its day ({x.get('status')}: {x.get('stop_reason')})")
        if not _num(x.get("tps")) or x["tps"] < float(rules["tps_min"]):
            out.append(f"tps: {name} ran at {x['tps']:.2f} ticks/s < {float(rules['tps_min']):g}" if _num(x.get("tps"))
                       else f"tps: {name} has no TPS measurement")
        bad = [t for t in x.get("trips") or [] if t not in ign]
        if bad:
            out.append(f"detector: {name} tripped {bad}")
    if base is not None and step.get("w") != base.get("w") and _num(base.get("dpah_mean")) and base["dpah_mean"] > 0:
        lim = (1 - float(rules["dpah_drop"])) * base["dpah_mean"]
        dm = step.get("dpah_mean")
        if not _num(dm) or dm < lim:
            out.append(f"dpah: {dm if dm is None else round(dm, 1)} decisions per agent-hour < {lim:.1f} "
                       f"({float(rules['dpah_drop']) * 100:g}% below W={base.get('w')}'s {base['dpah_mean']:.1f})")
    m = step.get("machine") or {}
    pc = m.get("pressure_counts") or {}
    hits = sum(int(pc.get(str(int(lv)), 0)) for lv in rules.get("pressure_levels") or [])
    if hits >= max(1, int(rules.get("pressure_min_samples", 1))):
        out.append(f"memory_pressure: {hits} sample(s) at level {sorted(rules.get('pressure_levels'))} "
                   f"(2 warn, 4 critical; counts {pc})")
    if _num(m.get("swap_growth_gb")) and m["swap_growth_gb"] > float(rules["swap_growth_gb"]):
        out.append(f"swap: grew {m['swap_growth_gb']:.2f} GB during the step (> {float(rules['swap_growth_gb']):g} GB)")
    if step.get("calls") and step.get("api_error_share", 0) > float(rules["api_error_share"]):
        out.append(f"api_errors: {step['calls_429_529']} of {step['calls']} calls ({step['api_error_share'] * 100:.2f}%) "
                   f"got a 429 or 529 (> {float(rules['api_error_share']) * 100:g}%)")
    if step.get("live_stop"):
        out.append(f"live: {step['live_stop']}")
    return out


def capacity_live_stop(sample: dict, swap0: float | None, rules: dict) -> str | None:
    """During a step, one machine sample: a reason to stop the step's worlds at once, or None."""
    lv = sample.get("pressure_level")
    try:
        lv = int(float(lv)) if lv not in (None, "") else None
    except (TypeError, ValueError):
        lv = None
    if lv is not None and lv in set(int(x) for x in rules.get("live_pressure_levels") or []):
        return f"memory pressure level {lv} (critical)"
    sw = sample.get("swap_used_gb")
    if swap0 is not None and _num(sw) and sw - swap0 > float(rules.get("live_swap_growth_gb", 1e9)):
        return f"swap grew {sw - swap0:.2f} GB during the step"
    return None


def capacity_table(steps: list[dict]) -> list[str]:
    """The summary table (markdown), one row per step."""
    def f(v, fmt):
        return "" if v is None else format(v, fmt)
    L = ["| W | worlds done | TPS min | dec/agent-h (mean, min) | CPU % (mean/max) | RAM used max GB | swap start→max GB "
         "(growth) | pressure samples | API calls | 429/529 | p50/p95 latency s | $ | restarts | stop rules |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in steps:
        m = s.get("machine") or {}
        done = sum(1 for x in s.get("worlds") or [] if x.get("status") == "done")
        L.append(f"| {s['w']} | {done}/{len(s.get('worlds') or [])} | {f(s.get('tps_min'), '.2f')} | "
                 f"{f(s.get('dpah_mean'), '.0f')}, {f(s.get('dpah_min'), '.0f')} | "
                 f"{f(m.get('cpu_mean'), '.0f')}/{f(m.get('cpu_max'), '.0f')} | {f(m.get('ram_used_max_gb'), '.1f')} | "
                 f"{f(m.get('swap_start_gb'), '.1f')}→{f(m.get('swap_max_gb'), '.1f')} ({f(m.get('swap_growth_gb'), '+.2f')}) | "
                 f"{json.dumps(m.get('pressure_counts') or {}, sort_keys=True)} | {s.get('calls', 0)} | "
                 f"{s.get('calls_429_529', 0)} ({(s.get('api_error_share') or 0) * 100:.2f}%) | "
                 f"{f(s.get('p50_latency_s'), '.2f')}/{f(s.get('p95_latency_s'), '.2f')} | {f(s.get('usd'), '.4f')} | "
                 f"{s.get('restarts', 0)} | {'; '.join(s.get('stop_reasons') or []) or 'pass'} |")
    return L
