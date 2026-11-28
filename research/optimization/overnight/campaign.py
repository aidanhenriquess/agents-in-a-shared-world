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
(run_world.py --stop-game-days; max_wall = stop.max_wall_min, else max_wall_factor (1.5) x days x 20 min).

Cycle mode (STUDY_DESIGN.md sections 2, 7, 8; a campaign with "lengths_cycle"): one condition, worlds from the pool in
order, the n-th finished world runs lengths_cycle[n mod len] in-game days, until the budget (until_budget) or
max_worlds finished worlds. The plan is not fixed in advance: cycle_state() derives the next slot, its length and its
pool world from the ledger. A world that does not end ok is "excluded" (its folder stays in worlds/, marked by an
EXCLUDED file and run_meta.json excluded/exclude_reason; never run again) and the campaign halts; on resume its length
slot goes to the next unused pool world (a fresh seed), so the cycle stays in order. Before each world its cost is
projected at the high estimate (project_world_usd: hours = days x 20/60; the prior hours x k x
decisions_per_agent_hour_prior x usd_per_decision_prior until a world has finished, then the measured USD per
world-hour of the finished worlds x measured_margin) and the world starts only if the spend so far (excluded worlds
included) plus that projection fits max_usd_total; otherwise the campaign ends normally ("budget"). Inside a world
only a hard breach of max_usd_total stops it (and that is an error like any other).
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

SCHEMA = "mcrec-campaign/1"
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
PLAYER_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
AGENT_RE = re.compile(r"^agent_\d{2}$")
COUNT_RULES = ("non_empty", "all", "command")
SETUP_KEYS = {"difficulty", "time_of_day", "border", "gamerules", "spawn"}
SPAWN_KEYS = {"layout", "radius", "angle0_deg", "respawn", "method"}
RECORDER_KEYS = {"observers", "spy_whispers", "allowed_commands", "sampling", "record", "map"}
FORCED_SETTINGS = {"chat_ingame": False}
# settings the campaign derives itself (observer_names = recorder.observers, the agents' logging-only canary)
DERIVED_SETTINGS = {"observer_names"}
TOP_KEYS = {"schema", "campaign_id", "model", "k", "pool", "worlds", "smoke_world", "smoke", "stop", "base_arm",
            "base_settings", "world_setup", "conditions", "order", "budget", "recorder", "flashback", "disk", "_comment",
            "description", "lengths_cycle", "until_budget", "max_worlds", "halt", "names"}
MIN_PER_GAME_DAY = 20
# cycle mode: the high cost priors of STUDY_DESIGN.md section 10 (10-agent tests: 430 decisions per agent-hour at
# $0.00056 per decision = $2.41 per world-hour) and the margin on the measured cost
CYCLE_BUDGET_DEFAULTS = {"usd_per_decision_prior": 0.00056, "decisions_per_agent_hour_prior": 430, "measured_margin": 1.25}
CYCLE_STOP_KEYS = {"count", "when", "max_wall_factor"}
HALT_KEYS = {"freeze_s", "tps_min", "tps_low_s", "llm_fail_s", "llm_fail_min_calls", "wall_jump_s", "power_every_s",
             "disk_every_s", "quit_grace_s", "agent_exit_exempt", "notify"}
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
                cell.update({"n": None, "game_days": float(gd),
                             "max_wall_s": float(st["max_wall_min"]) * 60 if st.get("max_wall_min")
                             else max_wall_s_for(gd, st.get("max_wall_factor", 1.5)),
                             "est_decisions": n["k"] * world_hours(gd) * float(
                                 n["budget"].get("decisions_per_agent_hour_prior",
                                                 CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))})
            else:
                cell.update({"n": st["decisions_per_agent"], "max_wall_s": float(st["max_wall_min"]) * 60})
            cells.append(cell)
    return cells


def world_hours(days: float) -> float:
    """Real hours of `days` in-game days at 20 ticks per second (a day is 20 minutes)."""
    return float(days) * MIN_PER_GAME_DAY / 60.0


def max_wall_s_for(days: float, factor: float = 1.5) -> float:
    return float(factor) * float(days) * MIN_PER_GAME_DAY * 60.0


def blocks(cells: list[dict]) -> list[list[dict]]:
    out: dict[int, list] = {}
    for c in cells:
        out.setdefault(c["block"], []).append(c)
    return [out[b] for b in sorted(out)]


# --------------------------------------------------------------------------------------------- ledger
def ledger_append(path: Path, rec: dict) -> dict:
    """Append one record (fsynced). Adds t if missing. Never rewrites earlier lines."""
    rec = {"t": round(time.time(), 3), **rec}
    line = json.dumps(rec, separators=(",", ":"), default=str) + "\n"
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


def cycle_state(n: dict, records: list[dict], pool_worlds: list[str] | None = None) -> dict:
    """Where a cycle campaign stands, from its ledger: the finished (done) and excluded worlds in ledger order, the
    open attempts (a start without an end: the kit was killed), the pool worlds used so far (a world with any start
    record is never run again), the next slot (= number of done worlds), its length and the next unused pool world."""
    cyc = list(n["lengths_cycle"])
    worlds = list(pool_worlds if pool_worlds is not None else (n.get("_worlds") or []))
    used: list[str] = []
    for r in records:
        if r.get("kind") == "cell" and r.get("event") == "start" and r.get("world_id") not in used:
            used.append(r.get("world_id"))
    done = [r for r in _cycle_ends(records) if r.get("status") == "done"]
    excluded = [r for r in _cycle_ends(records) if r.get("status") != "done"]
    st = replay([r for r in records if r.get("kind") == "cell"])
    open_ = [c for c, s in st.items() if s.get("open")]
    slot = len(done)
    nxt = next((w for w in worlds if w not in used), None)
    return {"slot": slot, "length_days": cyc[slot % len(cyc)], "world": nxt, "used": used, "done": done,
            "excluded": excluded, "open": open_, "pool_left": [w for w in worlds if w not in used]}


def cycle_cell(n: dict, world: str, slot: int, days: float, est_usd: float | None = None) -> dict:
    cond = n["conditions"][0]
    st = n["stop"]
    return {"cell": cell_name(world, cond["name"]), "kind": "cell", "block": slot + 1, "slot": slot, "pos": 0,
            "world": world, "condition": cond["name"], "k": n["k"], "n": None, "game_days": float(days),
            "count": st.get("count", "non_empty"), "max_wall_s": max_wall_s_for(days, st.get("max_wall_factor", 1.5)),
            "settings": cell_settings(n, cond), "world_setup": cell_setup(n, cond), "est_usd": est_usd}


def measured_world_hour_usd(records: list[dict]) -> tuple[float | None, str]:
    """USD per world-hour (one in-game day = 20 min) over the finished worlds of a cycle campaign, or None."""
    done = [r for r in _cycle_ends(records) if r.get("status") == "done" and _num(r.get("usd"))
            and _num(r.get("length_days")) and r["length_days"] > 0]
    hours = sum(world_hours(r["length_days"]) for r in done)
    usd = sum(float(r["usd"]) for r in done)
    if hours > 0 and usd > 0:
        return usd / hours, f"{len(done)} finished world(s), ${usd:.4f} over {hours:.3f} world-hours"
    return None, "no finished world yet"


def project_world_usd(n: dict, days: float, records: list[dict]) -> tuple[float, str]:
    """The high estimate for a world of `days` in-game days: hours = days x 20/60; prior hours x k x
    decisions_per_agent_hour_prior x usd_per_decision_prior until a world has finished, then the measured USD per
    world-hour of the finished worlds x measured_margin."""
    b = n["budget"]
    h = world_hours(days)
    m, why = measured_world_hour_usd(records)
    if m is not None:
        mm = float(b.get("measured_margin", 1.25))
        return h * m * mm, f"measured ${m:.4f}/world-hour x {mm:g} ({why})"
    dph = float(b.get("decisions_per_agent_hour_prior", CYCLE_BUDGET_DEFAULTS["decisions_per_agent_hour_prior"]))
    upd = float(b.get("usd_per_decision_prior", CYCLE_BUDGET_DEFAULTS["usd_per_decision_prior"]))
    return h * n["k"] * dph * upd, (f"prior {h:.2f} h x {n['k']} agents x {dph:g} decisions/agent-hour x "
                                    f"${upd:g}/decision")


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
