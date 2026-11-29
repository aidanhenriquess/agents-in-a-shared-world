"""Every experimental condition of a run, for run_meta.json (QUESTIONS.md Q20, accepted 2026-11-25).

Used by stage_b/run_stage_b.py (run_meta.json), stage_a/bench_llm.py (meta.json) and the overnight kit
(research/optimization/overnight/). Read-only: it reads files, runs `node` to read the tree's settings.js and its
gate functions, and runs read-only git commands with --no-optional-locks (no index refresh, no writes). It never
calls LM Studio or `lms` by itself: the caller passes the `lms` helpers it uses (so the kit's mock replaces them).
Nothing here raises into a run: a part that cannot be read is recorded as {"error": "..."}.

What is recorded (draft: research/optimization/question_evidence/experiment-design/conditions.py):
- effective_settings: the tree's settings.js defaults, then the env overrides main.js reads (MINECRAFT_PORT, PROFILES,
  NUM_EXAMPLES, ...), then SETTINGS_JSON (the bench's settings_overrides), merged in main.js's order, plus
  - sub_settings: the effective value of every switch that follows extended_commands (craft_fix, movement_fixes, ...),
    from the rule each one uses in the code, including switches found in the tree that this file does not list yet;
  - gates: the tree's own gate functions (craftFixEnabled(), startOffModes(), ...) evaluated with those settings.
- conditions: what the agents experience: every non-infrastructure setting, the sub-settings and gates, each
  profile's prompts/examples/modes (hashes and sizes), self-prompt, keep-alive, the max_tokens rule, the model and
  its LM Studio load flags, and the world (seed, Paper build, difficulty, view distance, tick rate, and the day length
  factor when it is not 1).
- condition_id: sha256 of `conditions` (12 hex). Runs with the same id ran the same condition. The plan's K, the
  windows, ports, paths, timestamps and machine state are not part of it.
- code: git HEAD, dirty flag, diff hash, dependency versions, node version, and a content hash of the working tree
  (src, settings.js, profiles, main.js, package files, patches) at start (and at end, via code_at_end), plus a hash
  of the bench's own files. code_id: sha256 of the tree hash, the dependency versions and the bench patch (12 hex).
  The sha256 of each mindcraft.extra_patches file (experiment.patch) is recorded as extra_patches_sha256_16, outside
  code_id (the tree hash already covers what they change), so code_id stays comparable with runs from before it.
- profiles_used: sha256 of each profile file (the runner also keeps copies in <run>/profiles_used/).
- embedding_cache_at_start / _at_end: sha256 and entry count of each file of Mindcraft's shared embedding cache.
- lmstudio_load: the load flags (the kit's exact `lms load` / REST body, or the PRE_RUN_CHECKLIST command for a
  manual load), the `lms ps --json` rows of the model and the embedding model, `lms version` and `lms runtime ls`.
- machine_at_start: aggregate numbers only (load average, CPU %, RAM, memory pressure, swap) and the bench's own
  processes (Paper/java and Mindcraft node: count and memory); no other process names (2026-11-28, public-release
  audit: the old top_cpu_processes listed the user's open apps with their paths).
- Paths are recorded relative to BENCH (common/relpaths.py); the embedding cache dir likewise.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path

try:
    from relpaths import rec_path, relativize  # BENCH/common/relpaths.py
except ImportError:  # noqa: SIM105  (imported as a package elsewhere)
    from .relpaths import rec_path, relativize  # type: ignore

# --------------------------------------------------------------------------------------------- what to hash
CODE_PATHS = ["src", "settings.js", "main.js", "package.json", "package-lock.json", "patches", "profiles",
              "bots/execTemplate.js", "bots/lintTemplate.js"]
CODE_PARTS = {"src": ["src"], "settings.js": ["settings.js"], "profiles": ["profiles"],
              "other": ["main.js", "package.json", "package-lock.json", "patches", "bots/execTemplate.js",
                        "bots/lintTemplate.js"]}
BENCH_PATHS = ["stage_a", "stage_b", "common", "mindcraft_patch", "setup", "analysis", "bench.config.json"]
SKIP_NAMES = {".DS_Store"}
SKIP_DIRS = {"node_modules", "__pycache__", ".git"}
DEP_PACKAGES = ["mineflayer", "mineflayer-pathfinder", "minecraft-protocol", "minecraft-data", "prismarine-physics",
                "mineflayer-collectblock", "mineflayer-pvp", "mineflayer-auto-eat", "ses", "openai", "@anthropic-ai/sdk"]
PROMPT_KEYS = ["conversing", "coding", "saving_memory", "bot_responder", "image_analysis"]

# Settings that only say where things run or what is logged; they are recorded in effective_settings but are not
# part of the condition (the kit uses other ports and paths than the bench for the same condition).
INFRA_SETTINGS = {"host", "port", "mindserver_port", "auto_open_ui", "profiles", "profile", "render_bot_view",
                  "log_all_prompts", "observer_names"}
# observer_names (2026-11-27): the hidden observers' names, a logging-only canary in the agents (observer_seen); who
# watches a run is not part of its condition

# --------------------------------------------------------------------------------------------- sub-settings
# Rules the Mindcraft code uses for the switches that come with extended_commands (src/utils/*_fixes.js,
# src/agent/progress.js, src/agent/ext/flow_fixes.js, src/agent/modes.js, src/agent/library/skills.js,
# src/utils/runtime_speedups.js, src/models/ext/request_options.js):
#   follows:      a boolean setting wins; otherwise it follows extended_commands
#   unless_false: on only with extended_commands, and then unless the setting is false
#   value:        a value that is used only with extended_commands
#   choice:       one of several values; when unset (or unknown) it follows extended_commands (CHOICE_FOLLOWS)
#   default_false: a boolean that is off unless set to true (not tied to extended_commands)
# discover_sub_settings() adds switches found in the tree with the first two rules, so a switch added later is
# recorded even before it is listed here.
FOLLOWS_EXTENDED = ["movement_fixes", "flow_fixes", "unstuck_progress", "upstream_fixes", "craft_fix",
                    "fast_torch_check", "item_collecting_off", "elbow_room_off", "scripted_chat_off",
                    "goto_default_movements", "scripted_lines_to_log", "neutral_persona"]
# balanced_examples (src/models/ext/prompt_content.js balancedExamplesOn) is tested with typeof like a 'follows'
# switch, but only after extended_commands, so the pattern search alone would record it wrongly for an explicit true
# with extended_commands off. Listed rules win over found ones; the gates record is the code's own answer either way.
ON_WITH_EXTENDED_UNLESS_FALSE = ["background_summaries", "embedding_cache", "balanced_examples"]
VALUE_WITH_EXTENDED = ["command_docs_layout", "command_docs_retrieved", "summary_max_in_flight",
                       "llm_request_timeout_s", "action_timeout_s", "conversation_examples"]
# src/agent/ext/chat_routing.js chatRouting(): 'queue' with extended_commands, 'stock' (the original) without
CHOICE_FOLLOWS = {"chat_routing": {"values": ["queue", "players", "stock"], "on": "queue", "off": "stock"}}
DEFAULT_FALSE = ["run_player_chat_commands"]
# A switch that only acts while another sub-setting has a given value (chat_routing.js runPlayerChatCommands:
# chat_routing 'queue' only). Its recorded value is the effective one.
ONLY_WHEN = {"run_player_chat_commands": ("chat_routing", "queue")}
# Non-boolean switches: the value that gives the old (pre-Tier-1) behaviour. The kit's OFF arm sets these.
BASELINE_VALUES: dict = {k: v["off"] for k, v in CHOICE_FOLLOWS.items()}
# The "old setup + fixes" arm of the overnight kit (QUESTIONS.md Q58 is open; this is the kit's default for
# --off-fixes): the mechanics fixes, with the old command set and old prompts.
FIX_SWITCHES = ["craft_fix", "movement_fixes", "upstream_fixes", "unstuck_progress"]

_DISCOVER_RES = [
    (re.compile(r"typeof\s+(?:s|settings|\w*[sS]ettings)\??\.(\w+)\s*===\s*['\"]boolean['\"]"), "follows"),
    (re.compile(r"followsExtended\(\s*[\w$]+\s*,\s*['\"](\w+)['\"]\s*\)"), "follows"),
    (re.compile(r"onUnlessFalse\(\s*['\"](\w+)['\"]\s*\)"), "unless_false"),
]
# keys matched by the patterns above that are not switches of the extended_commands family
_NOT_SWITCHES = {"extended_commands"}


def discover_sub_settings(repo: Path) -> dict:
    """{setting: rule} for switches found in the tree's src/ by the patterns the code uses today."""
    found: dict = {}
    src = Path(repo) / "src"
    if not src.is_dir():
        return found
    for f in sorted(src.rglob("*.js")):
        if SKIP_DIRS & set(f.parts):
            continue
        try:
            txt = f.read_text(errors="replace")
        except OSError:
            continue
        for rx, rule in _DISCOVER_RES:
            for m in rx.finditer(txt):
                k = m.group(1)
                if k not in _NOT_SWITCHES:
                    found.setdefault(k, rule)
    return found


def sub_setting_rules(repo: Path | None = None) -> dict:
    rules = {k: "follows" for k in FOLLOWS_EXTENDED}
    rules.update({k: "unless_false" for k in ON_WITH_EXTENDED_UNLESS_FALSE})
    rules.update({k: "value" for k in VALUE_WITH_EXTENDED})
    rules.update({k: "choice" for k in CHOICE_FOLLOWS})
    rules.update({k: "default_false" for k in DEFAULT_FALSE})
    if repo is not None:
        for k, r in discover_sub_settings(Path(repo)).items():
            rules.setdefault(k, r)
    return rules


def effective_sub_settings(merged: dict, rules: dict) -> dict:
    ext = merged.get("extended_commands") is True
    out = {"extended_commands": ext}
    for k in sorted(rules):
        r = rules[k]
        v = merged.get(k)
        if r == "follows":
            out[k] = v if isinstance(v, bool) else ext
        elif r == "unless_false":
            out[k] = ext and v is not False
        elif r == "choice":
            c = CHOICE_FOLLOWS.get(k, {})
            out[k] = v if v in c.get("values", []) else (c.get("on") if ext else c.get("off"))
        elif r == "default_false":
            out[k] = v is True
        else:
            out[k] = v if ext else "inactive (extended_commands off)"
    for k, (dep, val) in ONLY_WHEN.items():
        if out.get(k) is True and dep in out and out[dep] != val:
            out[k] = False
    return out


def baseline_off_settings(repo: Path | None = None) -> dict:
    """Settings for a pure old-setup run: extended_commands false and every switch of its family set to the old
    behaviour explicitly, so a switch set in bench.config.json (craft_fix: true, Q41) cannot leak into it."""
    out = {"extended_commands": False}
    for k, r in sub_setting_rules(repo).items():
        if r in ("follows", "unless_false", "default_false"):
            out[k] = False
    out.update(BASELINE_VALUES)
    return out


def reference_off_settings(overrides: dict, repo: Path | None = None) -> dict:
    """The flag-off reference: the given overrides with extended_commands false and every switch of its family left
    out (the state the flag-off identity checks compare against the pre-Tier-1 tree)."""
    drop = set(sub_setting_rules(repo)) | set(BASELINE_VALUES)
    out = {k: v for k, v in overrides.items() if k not in drop}
    out["extended_commands"] = False
    return out


def compare_gates(repo: Path, a: dict, b: dict) -> dict:
    """Evaluate the tree's gates with two override sets (each merged onto settings.js) and list the differences."""
    ga = effective_settings(repo, a)
    gb = effective_settings(repo, b)
    if ga.get("gates") is None or gb.get("gates") is None:
        return {"error": ga.get("error") or gb.get("error") or ga.get("gate_errors") or gb.get("gate_errors")}
    keys = sorted(set(ga["gates"]) | set(gb["gates"]))
    diff = {k: [ga["gates"].get(k), gb["gates"].get(k)] for k in keys if ga["gates"].get(k) != gb["gates"].get(k)}
    return {"same": not diff, "differences": diff, "gates_a": ga["gates"], "gates_b": gb["gates"],
            "sub_settings_a": ga.get("sub_settings"), "sub_settings_b": gb.get("sub_settings"),
            "gate_errors": [x for x in (ga.get("gate_errors"), gb.get("gate_errors")) if x]}


def unknown_non_baseline_keys(overrides: dict, known_keys, repo: Path | None = None) -> dict:
    """Keys of a baseline (OFF-arm) override set that the pre-Tier-1 settings.js does not have (known_keys) and whose
    value is not the old behaviour: not false/None and not BASELINE_VALUES. A new switch that the rules above do not
    know and that bench.config.json turns on shows up here instead of reaching the baseline unnoticed. Settings with
    the 'value' rule are allowed: they are inactive with extended_commands off."""
    rules = sub_setting_rules(repo)
    out = {}
    for k, v in overrides.items():
        if k in known_keys or k == "extended_commands" or v is False or v is None:
            continue
        if k in BASELINE_VALUES and v == BASELINE_VALUES[k]:
            continue
        if rules.get(k) == "value":
            continue
        out[k] = v
    return out


def fixes_settings(repo: Path | None = None, fixes: list[str] | None = None) -> dict:
    """Old setup + fixes: the pure baseline, then the given fix switches (default FIX_SWITCHES) on."""
    out = baseline_off_settings(repo)
    out.update({k: True for k in (fixes if fixes is not None else FIX_SWITCHES)})
    return out


# --------------------------------------------------------------------------------------------- small helpers
def _sha(b, n: int = 16) -> str:
    if isinstance(b, str):
        b = b.encode()
    return hashlib.sha256(b).hexdigest()[:n]


def _jsha(obj, n: int = 16) -> str:
    return _sha(json.dumps(obj, sort_keys=True, default=str), n)


def _safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001  (recording must never stop a run)
        return {"error": f"{type(e).__name__}: {e}"[:400]}


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 30, env: dict | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=True, env=env).stdout


def _files(root: Path, rels: list[str]) -> list[Path]:
    files: list[Path] = []
    for rel in rels:
        p = Path(root) / rel
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files += [f for f in p.rglob("*") if f.is_file() and not (SKIP_DIRS & set(f.relative_to(root).parts))
                      and f.name not in SKIP_NAMES and f.suffix != ".pyc"]
    return sorted(set(files))


def tree_hash(root: Path, rels: list[str], parts: dict | None = None) -> dict:
    """Content hash of the files (tracked or not), independent of git. With parts, also one hash per part."""
    root = Path(root)

    def one(rs: list[str]) -> dict:
        h = hashlib.sha256()
        fs = _files(root, rs)
        for f in fs:
            h.update(str(f.relative_to(root)).encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
        return {"sha256_16": h.hexdigest()[:16], "n_files": len(fs)}

    out = one(rels)
    if parts:
        out["parts"] = {name: one(rs) for name, rs in parts.items()}
    return out


def file_sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------- code
def git_state(repo: Path) -> dict:
    g = ["git", "--no-optional-locks", "-C", str(repo)]
    status = _run(g + ["status", "--porcelain", "--untracked-files=all"], timeout=60)
    lines = [x for x in status.splitlines() if x.strip()]
    diff = subprocess.run(g + ["diff", "HEAD", "--binary"], capture_output=True, timeout=60).stdout
    return {"head": _run(g + ["rev-parse", "HEAD"]).strip(), "dirty": bool(lines),
            "n_modified": sum(1 for x in lines if not x.startswith("??")),
            "n_untracked": sum(1 for x in lines if x.startswith("??")),
            "tracked_diff_sha256_16": _sha(diff), "status_sha256_16": _sha(status)}


def dep_versions(repo: Path) -> dict:
    out = {}
    for name in DEP_PACKAGES:
        pj = Path(repo) / "node_modules" / name / "package.json"
        out[name] = json.loads(pj.read_text()).get("version") if pj.exists() else None
    pf = Path(repo) / "patches"
    out["patches"] = {p.name: _sha(p.read_bytes()) for p in sorted(pf.glob("*.patch"))} if pf.exists() else {}
    return out


def code_state(repo: Path, bench_root: Path | None = None, model_key: str | None = None,
               bench_patch: Path | None = None, extra_patches: list | None = None) -> dict:
    code = {"git": _safe(git_state, repo), "worktree": _safe(tree_hash, repo, CODE_PATHS, CODE_PARTS),
            "deps": _safe(dep_versions, repo), "node": _safe(lambda: _run(["node", "-v"]).strip())}
    if bench_root:
        code["bench_files"] = _safe(tree_hash, bench_root, BENCH_PATHS)
        if model_key:
            code["bench_profiles"] = _safe(tree_hash, bench_root, [str(Path("profiles") / model_key)])
    if bench_patch and Path(bench_patch).exists():
        code["bench_patch_sha256_16"] = file_sha(bench_patch)[:16]
    if extra_patches:   # mindcraft.extra_patches (experiment.patch): recorded, not part of code_id (the worktree hash
        #                 already covers the content they produce)
        code["extra_patches_sha256_16"] = _safe(lambda: {Path(p).name: file_sha(p)[:16] if Path(p).exists() else None
                                                         for p in extra_patches})
    return code


def code_id(code: dict) -> str:
    wt = code.get("worktree") or {}
    return _jsha({"worktree": wt.get("sha256_16"), "deps": code.get("deps"),
                  "bench_patch": code.get("bench_patch_sha256_16")}, 12)


def code_at_end(meta: dict, repo: Path) -> dict:
    """For the final run_meta write: the tree hash again, and whether it changed during the run."""
    end = _safe(tree_hash, repo, CODE_PATHS, CODE_PARTS)
    start = ((meta.get("code") or {}).get("worktree") or {})
    changed = None
    if start.get("sha256_16") and end.get("sha256_16"):
        changed = start["sha256_16"] != end["sha256_16"]
    parts_changed = sorted(k for k, v in (end.get("parts") or {}).items()
                           if (start.get("parts") or {}).get(k, {}).get("sha256_16") != v.get("sha256_16")) if changed else []
    return {"code_at_end": end, "code_changed_during_run": changed, "code_parts_changed_during_run": parts_changed}


# --------------------------------------------------------------------------------------------- settings
_SETTINGS_JS = "import(process.argv[1]).then(m => process.stdout.write(JSON.stringify(m.default)))"

# The tree's gate functions with the effective settings. setSettings() fills src/agent/settings.js (the object every
# gate reads), then each src file that exports a gate is imported and its gates are called without arguments:
# functions whose only parameter is `s = settings`, and parameterless *Enabled/*On functions plus the value getters
# below. Errors are recorded per file or gate.
_GATES_JS = r"""
import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const repo = process.argv[1];
const merged = JSON.parse(process.env.BENCH_GATE_SETTINGS || '{}');
const out = { gates: {}, files: {}, errors: {} };
const sm = await import(pathToFileURL(path.join(repo, 'src/agent/settings.js')).href);
sm.setSettings(merged);
const VALUE_GETTERS = new Set(['summaryMaxInFlight', 'requestTimeoutMs', 'summaryChunkCaps']);
const files = [];
(function walk(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name);
  if (e.isDirectory()) { if (e.name !== 'node_modules') walk(p); } else if (e.name.endsWith('.js')) files.push(p); } })(path.join(repo, 'src'));
const re = /export\s+(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)/g;
for (const f of files.sort()) {
  const txt = fs.readFileSync(f, 'utf8'); const names = [];
  for (const m of txt.matchAll(re)) { const name = m[1], p = m[2].trim();
    if (/^s\s*=\s*settings$/.test(p) || (p === '' && (/(Enabled|On)$/.test(name) || VALUE_GETTERS.has(name)))) names.push(name); }
  if (!names.length) continue;
  const rel = path.relative(repo, f);
  try { const mod = await import(pathToFileURL(f).href);
    for (const n of names) { try { const v = mod[n](); if (v instanceof Promise) { out.errors[n] = 'async'; continue; }
      out.gates[n] = v; out.files[n] = rel; } catch (e) { out.errors[n] = String(e).slice(0, 300); } }
  } catch (e) { out.errors[rel] = String(e).slice(0, 300); }
}
process.stdout.write(JSON.stringify(out)); process.exit(0);
"""

# main.js applies these env variables before SETTINGS_JSON (parseIntegerEnv / parseJsonEnv / parseBooleanEnv)
_ENV_SETTINGS = {"MINECRAFT_PORT": ("port", "int"), "MINDSERVER_PORT": ("mindserver_port", "int"),
                 "PROFILES": ("profiles", "json"), "INSECURE_CODING": ("allow_insecure_coding", "bool"),
                 "BLOCKED_ACTIONS": ("blocked_actions", "json"), "MAX_MESSAGES": ("max_messages", "int"),
                 "NUM_EXAMPLES": ("num_examples", "int"), "LOG_ALL": ("log_all_prompts", "bool")}


def settings_defaults(repo: Path) -> dict:
    return json.loads(_run(["node", "--input-type=module", "-e", _SETTINGS_JS, (Path(repo) / "settings.js").resolve().as_uri()],
                           cwd=repo, timeout=60))


def env_settings(env: dict | None) -> dict:
    out = {}
    for var, (key, kind) in _ENV_SETTINGS.items():
        if not env or env.get(var) in (None, ""):
            continue
        raw = env[var]
        try:
            if kind == "int":
                v = int(raw)
            elif kind == "bool":
                v = raw.strip().lower() in ("1", "true", "yes", "on")
            else:
                v = json.loads(raw)
        except Exception:  # noqa: BLE001
            v = raw
        if key == "profiles" and isinstance(v, list) and not v:
            continue  # main.js ignores an empty PROFILES list
        out[key] = v
    return out


def code_gates(repo: Path, merged: dict) -> dict:
    env = dict(os.environ)
    env["BENCH_GATE_SETTINGS"] = json.dumps(merged, default=str)
    env.pop("BENCH_LOG_DIR", None)  # a gate module must not open bench logs
    r = subprocess.run(["node", "--input-type=module", "-e", _GATES_JS, str(Path(repo).resolve())], cwd=repo,
                       capture_output=True, text=True, timeout=90, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"gate probe rc {r.returncode}: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout)


def gates_on(gates: dict) -> list[str]:
    """Gates that are switched on: true booleans and non-empty lists (e.g. startOffModes)."""
    return sorted(k for k, v in (gates or {}).items() if v is True or (isinstance(v, list) and v))


def effective_settings(repo: Path, overrides: dict, env: dict | None = None, with_gates: bool = True) -> dict:
    """settings.js defaults <- env overrides <- SETTINGS_JSON, as main.js merges them; plus the sub-settings and the
    tree's gates. Never raises."""
    rec: dict = {"overrides": dict(overrides)}
    try:
        defaults = settings_defaults(repo)
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"settings.js: {type(e).__name__}: {e}"[:400]
        return rec
    envs = env_settings(env)
    merged = {**defaults, **envs, **overrides}
    rec["settings_js_sha256"] = _safe(lambda: file_sha(Path(repo) / "settings.js"))
    rec["env_overrides"] = envs
    rec["merged"] = merged
    rec["sub_settings"] = effective_sub_settings(merged, sub_setting_rules(repo))
    if with_gates:
        g = _safe(code_gates, repo, merged)
        rec["gates"] = g.get("gates") if "gates" in g else None
        rec["gate_files"] = g.get("files")
        rec["gate_errors"] = g.get("errors") or g.get("error")
        rec["gates_on"] = gates_on(rec["gates"]) if rec["gates"] is not None else None
    return rec


def condition_settings(merged: dict) -> dict:
    return {k: merged[k] for k in sorted(merged) if k not in INFRA_SETTINGS}


# --------------------------------------------------------------------------------------------- profiles
def _base_profile_file(defaults_dir: Path, base: str) -> Path | None:
    for name in ("survival", "assistant", "creative", "god_mode"):  # Prompter's order (src/models/prompter.js)
        if name in (base or ""):
            return defaults_dir / f"{name}.json"
    return None


def effective_profile(repo: Path, profile_path: str, base_profile: str) -> dict:
    """Mindcraft's merge (Prompter constructor): the base profile fills from _default.json, the agent profile fills
    from the base profile; whole top-level keys only (a profile's `modes` replaces the default's)."""
    dd = Path(repo) / "profiles" / "defaults"
    default = json.loads((dd / "_default.json").read_text())
    bf = _base_profile_file(dd, base_profile)
    base = json.loads(bf.read_text()) if bf else {}
    for k, v in default.items():
        base.setdefault(k, v)
    prof = json.loads(Path(profile_path).read_text())
    for k, v in base.items():
        if k not in prof:
            prof[k] = v
    return prof


def profile_conditions(eff: dict, gates: dict | None = None) -> dict:
    """What a profile gives an agent, without its name, model name or server URL."""
    out: dict = {k: {"sha256_16": _sha(eff[k]), "chars": len(eff[k])} for k in PROMPT_KEYS if isinstance(eff.get(k), str)}
    ex = eff.get("conversation_examples") or []
    out["conversation_examples"] = {"sha256_16": _jsha(ex), "n": len(ex)}
    cx = eff.get("coding_examples") or []
    out["coding_examples"] = {"sha256_16": _jsha(cx), "n": len(cx)}
    conv = eff.get("conversing") or ""
    first = min(((conv.find(t), t) for t in ("$COMMAND_DOCS", "$STATS", "$SELF_PROMPT") if t in conv), default=(-1, None))[1]
    out["conversing_first_placeholder"] = first  # $COMMAND_DOCS = static_first order
    modes = eff.get("modes") or {}
    out["profile_modes"] = modes
    started_off = (gates or {}).get("startOffModes")
    if isinstance(started_off, list):
        out["modes_at_start"] = {**modes, **{m: False for m in started_off}}
    out["cooldown"] = eff.get("cooldown")
    m = eff.get("model")
    out["model"] = ({"api": m.get("api"), "params": m.get("params")} if isinstance(m, dict) else {"name": m})
    e = eff.get("embedding")
    out["embedding"] = ({"api": e.get("api"), "model": e.get("model")} if isinstance(e, dict) else {"name": e})
    out["other_keys"] = sorted(k for k in eff if k not in set(PROMPT_KEYS) | {"name", "model", "embedding", "modes",
                               "cooldown", "conversation_examples", "coding_examples"})
    return out


def expected_conversing(cfg: dict, model_key: str, repo: Path) -> str | None:
    """The `conversing` override setup/gen_profiles.py writes for this model today (None = no override)."""
    order = cfg["models"][model_key].get("prompt_order", "default")
    if order != "static_first":
        return None
    import benchlib  # same folder; static_first_conversing is the one gen_profiles.py uses
    cur = json.loads((Path(repo) / "profiles" / "defaults" / "_default.json").read_text())["conversing"]
    return benchlib.static_first_conversing(cur)


def profile_problems(cfg: dict, model_key: str, repo: Path, profiles: list[str]) -> list[str]:
    """Preflight: refuse profiles that no longer match what setup/gen_profiles.py would write. The static_first
    profiles carry a frozen copy of the conversing prompt, while default-order profiles inherit REPO _default.json,
    so a prompt edit reaches one model and not the other until the profiles are regenerated."""
    out: list[str] = []
    try:
        want = expected_conversing(cfg, model_key, repo)
    except Exception as e:  # noqa: BLE001
        return [f"could not build the expected {cfg['models'][model_key].get('prompt_order')} prompt from "
                f"{repo}/profiles/defaults/_default.json: {e}"]
    modes = cfg["mindcraft"].get("modes")
    for p in profiles:
        try:
            pj = json.loads(Path(p).read_text())
        except Exception as e:  # noqa: BLE001
            out.append(f"{Path(p).name}: unreadable ({e})")
            continue
        name = Path(p).name
        if want is not None and pj.get("conversing") != want:
            out.append(f"{name}: conversing prompt differs from the static_first order of the current "
                       f"{Path(repo).name}/profiles/defaults/_default.json (run setup/gen_profiles.py)")
        if want is None and "conversing" in pj:
            out.append(f"{name}: has a conversing override, but models.{model_key}.prompt_order is default "
                       "(run setup/gen_profiles.py)")
        if modes is not None and pj.get("modes") != modes:
            out.append(f"{name}: modes differ from bench.config.json mindcraft.modes (run setup/gen_profiles.py)")
        if len(out) >= 4:
            out.append("(further profiles not listed)")
            break
    return out


# --------------------------------------------------------------------------------------------- LM Studio
def intended_load(cfg: dict, model_key: str) -> dict:
    """The load the bench expects (PRE_RUN_CHECKLIST.md Phase 3), or the kit's exact load when it recorded one."""
    m = cfg["models"][model_key]
    kit = (cfg.get("_kit") or {}).get("load")
    if kit:
        return {"source": "overnight kit", **kit}
    return {"source": "manual (PRE_RUN_CHECKLIST.md Phase 3)", "method": "lms",
            "argv": ["load", m.get("lms_load_key"), "--identifier", m.get("identifier"), "--context-length",
                     str(m.get("load_context_length")), "--gpu", "max", "--parallel",
                     str(cfg["lmstudio"].get("max_concurrent_predictions")), "-y"],
            "embedding_argv": ["load", cfg["lmstudio"].get("embedding_model"), "-y"]}


def load_flags(load: dict) -> dict:
    """The parts of a load that can change what the model computes (for condition_id): no identifiers."""
    if load.get("method") == "rest":
        body = {k: v for k, v in (load.get("body") or {}).items() if k not in ("echo_load_config",)}
        return {"method": "rest", **body}
    argv = list(load.get("argv") or [])
    flags: dict = {"method": "lms", "model": argv[1] if len(argv) > 1 else None}
    i = 2
    extra = []
    while i < len(argv):
        a = argv[i]
        if a in ("--identifier",):
            i += 2
            continue
        if a in ("--context-length", "-c", "--gpu", "--parallel"):
            flags[a.lstrip("-")] = argv[i + 1] if i + 1 < len(argv) else None
            i += 2
            continue
        if a != "-y":
            extra.append(a)
        i += 1
    flags["extra"] = extra
    return flags


def lmstudio_load(cfg: dict, model_key: str, lms_ps_json=None, lms_run=None) -> dict:
    m = cfg["models"][model_key]
    out: dict = {"load": intended_load(cfg, model_key)}
    if lms_ps_json:
        out["lms_ps_row"] = _safe(lms_ps_json, m.get("identifier"))
        out["embedding_ps_row"] = _safe(lms_ps_json, cfg["lmstudio"].get("embedding_model"))
    if lms_run:
        out["lms_version"] = _safe(lambda: (lms_run(["version"]) or "").strip()[:300])
        out["lms_runtime_ls"] = _safe(lambda: (lms_run(["runtime", "ls"]) or "").strip()[:3000])
    return out


def model_conditions(cfg: dict, model_key: str) -> dict:
    m = cfg["models"].get(model_key, {})
    return {"key": model_key, "engine": m.get("engine"), "hf_repo": m.get("hf_repo"), "hf_revision": m.get("hf_revision"),
            "hf_file": m.get("hf_file"), "lms_path": m.get("lms_path"), "prompt_order": m.get("prompt_order"),
            "params": m.get("params"), "load_flags": load_flags(intended_load(cfg, model_key)),
            "embedding_model": cfg["lmstudio"].get("embedding_model")}


# --------------------------------------------------------------------------------------------- state
def embedding_cache_state(repo: Path, env: dict | None = None) -> dict:
    """sha256 and entry count of each file in Mindcraft's shared embedding cache (src/models/ext/embedding_cache.js:
    <cwd>/bots/_embedding_cache, or MINDCRAFT_EMBEDDING_CACHE_DIR). Used only with extended_commands."""
    env = env if env is not None else os.environ
    custom = env.get("MINDCRAFT_EMBEDDING_CACHE_DIR")
    d = Path(custom) if custom else Path(repo) / "bots" / "_embedding_cache"
    if custom and not d.is_absolute():
        d = Path(repo) / d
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
    return {"dir": rec_path(d), "files": files}


def _pressure_level():
    return int(_run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"], timeout=5).strip())


def bench_processes() -> dict:
    """The bench's own processes only: Paper (java with a paper-*.jar) and Mindcraft (node main.js / init_agent.js),
    each as a count and resident memory in GB. Other processes are not named or counted one by one."""
    import psutil
    out = {"paper_java": {"n": 0, "rss_gb": 0.0}, "mindcraft_node": {"n": 0, "rss_gb": 0.0}}
    for p in psutil.process_iter(["name", "cmdline", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or [])
            rss = p.info["memory_info"].rss if p.info["memory_info"] else 0
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        if name.startswith("java") and "paper-" in cmd and ".jar" in cmd:
            g = out["paper_java"]
        elif name == "node" and ("main.js" in cmd or "init_agent.js" in cmd):
            g = out["mindcraft_node"]
        else:
            continue
        g["n"] += 1
        g["rss_gb"] += rss / 1024 ** 3
    for g in out.values():
        g["rss_gb"] = round(g["rss_gb"], 3)
    return out


def machine_state() -> dict:
    """Aggregate machine numbers at the start of a run: no process names except the bench's own Paper/java and node."""
    def mem() -> dict:
        import psutil
        vm, sw = psutil.virtual_memory(), psutil.swap_memory()
        gb = 1024 ** 3
        return {"ram_total_gb": round(vm.total / gb, 2), "ram_used_gb": round(vm.used / gb, 2),
                "ram_available_gb": round(vm.available / gb, 2), "swap_used_gb": round(sw.used / gb, 2),
                "swap_total_gb": round(sw.total / gb, 2)}

    def cpu() -> dict:
        import psutil
        return {"cpu_pct": psutil.cpu_percent(interval=0.5), "cpu_count": os.cpu_count()}
    bp = _safe(bench_processes)
    return {"os": platform.platform(), "loadavg": _safe(lambda: [round(x, 2) for x in os.getloadavg()]),
            "cpu": _safe(cpu), "memory": _safe(mem), "memory_pressure_level": _safe(_pressure_level),
            "bench_processes": bp,
            "other_paper_servers": (bp.get("paper_java") or {}).get("n") if isinstance(bp, dict) and "error" not in bp
            else None}


def keep_profile_copies(profiles: list[str], dest: Path) -> dict:
    """Copies of the profiles the agents ran with (the originals stay in place); returns {file: sha256}."""
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in profiles:
        shutil.copy2(p, dest / Path(p).name)
        out[Path(p).name] = file_sha(p)
    return out


# --------------------------------------------------------------------------------------------- Stage B
def collect_conditions(cfg: dict, model_key: str, repo: Path, settings_json: dict, profiles: list[str], *,
                       label: str = "", bench_root: Path | None = None, tick_rate: float | None = None,
                       env: dict | None = None, lms_ps_json=None, lms_run=None,
                       day_length_factor: float | None = None) -> dict:
    """Everything above for a Stage B / C run. Returns keys to merge into run_meta.json.
    day_length_factor (stage_w/run_world.py, world_setup.day_length_factor; 2026-11-29): recorded in
    conditions.world only when it is not 1, so the condition_id of a vanilla-clock run is the same as before."""
    repo = Path(repo)
    eff = effective_settings(repo, settings_json, env)
    merged = eff.get("merged") or {}
    gates = eff.get("gates")
    base_profile = merged.get("base_profile") or "assistant"
    eff_profiles = [_safe(effective_profile, repo, p, base_profile) for p in profiles]
    prof_sets = {json.dumps(profile_conditions(p, gates), sort_keys=True) for p in eff_profiles if "error" not in p}
    mc, srv = cfg["mindcraft"], cfg["server"]
    conditions = {
        "settings": condition_settings(merged) if merged else {"error": eff.get("error")},
        "sub_settings": eff.get("sub_settings"),
        "gates": gates,
        "profiles": [json.loads(s) for s in sorted(prof_sets)],  # one entry when every agent gets the same
        "profile_errors": [p["error"] for p in eff_profiles if "error" in p],
        "self_prompt": mc.get("self_prompt"),
        "keep_alive": mc.get("keep_alive"),
        "max_tokens_rule": {k: cfg["lmstudio"].get(k) for k in ("context_length", "enforce_context_limit",
                                                                 "prompt_chars_per_token_floor")},
        "model": model_conditions(cfg, model_key),
        "world": {"seed": srv.get("seed"), "paper_version": srv.get("paper_version"), "paper_build": srv.get("paper_build"),
                  "difficulty": srv["properties"].get("difficulty"), "gamemode": srv["properties"].get("gamemode"),
                  "view_distance": srv["properties"].get("view-distance"),
                  "simulation_distance": srv["properties"].get("simulation-distance"),
                  "spawn_protection": srv["properties"].get("spawn-protection"),
                  "tick_rate": tick_rate if tick_rate is not None else cfg.get("stage_b", {}).get("tick_rate")},
    }
    if day_length_factor is not None and float(day_length_factor) != 1.0:
        conditions["world"]["day_length_factor"] = float(day_length_factor)
    code = code_state(repo, bench_root, model_key,
                      (bench_root / mc["patch"]) if bench_root and mc.get("patch") else None,
                      [bench_root / p for p in (mc.get("extra_patches") or [])] if bench_root else None)
    kit = (cfg.get("_kit") or {})
    if kit.get("kit"):   # the kit folder: absolute, or relative to BENCH (relpaths)
        kd = Path(kit["kit"])
        if not kd.is_absolute():
            kd = (bench_root or Path(__file__).resolve().parent.parent) / kd
        code["kit_files"] = _safe(tree_hash, kd, ["overnight.py", "bench_wrappers.py", "analyze.py", "campaign.py"])
    # paths relative to BENCH (common/relpaths.py): env PROFILES, the cache dir, error texts. condition_id is taken
    # before and holds no path (profiles and ports are infrastructure settings)
    return relativize({
        "condition_label": label,
        "condition_id": _jsha(conditions, 12),
        "code_id": code_id(code),
        "conditions": conditions,
        "effective_settings": eff,
        "code": code,
        "profiles_sha256": {Path(p).name: _safe(file_sha, p) for p in profiles},
        "embedding_cache_at_start": _safe(embedding_cache_state, repo, env),
        "lmstudio_load": lmstudio_load(cfg, model_key, lms_ps_json, lms_run),
        "machine_at_start": machine_state(),
    })


# --------------------------------------------------------------------------------------------- Stage A
def stage_a_conditions(cfg: dict, model_key: str, templates: list[Path], *, label: str = "",
                       bench_root: Path | None = None, lms_ps_json=None, lms_run=None) -> dict:
    """Stage A sends captured prompts, so its condition is the template set, the model and its load, and the
    simulated-agent settings (stage_a config). Returns keys to merge into Stage A's meta.json."""
    tpl = {}
    for t in templates:
        t = Path(t)
        rec = _safe(lambda: {"sha256_16": file_sha(t)[:16]})
        try:
            d = json.loads(t.read_text())
            sys0 = ((d.get("request") or {}).get("messages") or [{}])[0].get("content") or ""
            tw = d.get("t_wall")
            rec.update({"purpose": d.get("purpose"), "prompt_tokens": (d.get("usage") or {}).get("prompt_tokens"),
                        "system_chars": len(sys0),
                        # templates captured before 2026-11-25 are the old setup (bench.config.json had no
                        # extended_commands key then)
                        "captured_at_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime(tw)) if isinstance(tw, (int, float)) else None,
                        "prompt_order": "default" if " named " in sys0.split("\n", 1)[0] else "static_first"})
        except Exception:  # noqa: BLE001
            pass
        tpl[t.name] = rec
    conditions = {"templates": tpl, "stage_a": cfg.get("stage_a"), "model": model_conditions(cfg, model_key),
                  "max_tokens_rule": {k: cfg["lmstudio"].get(k) for k in ("context_length", "enforce_context_limit",
                                                                           "prompt_chars_per_token_floor")}}
    code: dict = {}
    if bench_root:
        code["bench_files"] = _safe(tree_hash, bench_root, BENCH_PATHS)
    return {"condition_label": label, "condition_id": _jsha(conditions, 12), "conditions": conditions, "code": code,
            "lmstudio_load": lmstudio_load(cfg, model_key, lms_ps_json, lms_run), "machine_at_start": machine_state()}


if __name__ == "__main__":  # read-only check: python common/conditions.py <model_key> [repo] [profile ...]
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import benchlib
    cfg = benchlib.load_config()
    key = sys.argv[1] if len(sys.argv) > 1 else "qwen36"
    repo = Path(sys.argv[2]) if len(sys.argv) > 2 else benchlib.ROOT / cfg["mindcraft"]["dir"]
    profs = sys.argv[3:] or [str(benchlib.PROFILES_DIR / key / "agent_01.json")]
    s = dict(cfg["mindcraft"]["settings_overrides"])
    res = collect_conditions(cfg, key, repo, s, profs, label="dry-check", bench_root=benchlib.ROOT)
    res.pop("machine_at_start", None)
    print(json.dumps(res, indent=1, default=str))
