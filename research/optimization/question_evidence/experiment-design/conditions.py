"""DRAFT for BENCH/common/conditions.py (not applied; bench files are read-only for the research runs).

Collects every experimental condition of a run into one dict for run_meta.json["conditions"], plus a short
condition_id so the analysis can group runs without guessing. Read-only: it reads files, runs `node` to print the
effective Mindcraft settings, and runs read-only git commands with --no-optional-locks (no index refresh, no writes).
Never raises: a field that cannot be read is recorded as {"error": "..."}.

Why each part is needed (see question_evidence/experiment-design.md, Q20):
- mindcraft_commit alone does not identify the code: REPO runs with uncommitted changes (Tier 1 is untracked files),
  and other runs edit it, so the working tree is hashed at start and again at the end of the run.
- settings_json only holds the bench overrides; extended_commands, blocked_actions, num_examples, ... come from
  REPO/settings.js and were not recorded.
- the Qwen profiles carry a frozen copy of the conversing prompt (gen_profiles.py, static_first) while the Andy
  profiles inherit REPO/profiles/defaults/_default.json, so a prompt edit reaches Andy but not Qwen until the
  profiles are regenerated; the effective prompt per model is hashed here.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path

# Settings that define an experimental condition. Everything else in the effective settings is still recorded
# (effective_settings), and any key not listed here and not in KNOWN_INFRA shows up in "unlisted_settings" so a
# new knob is never silently dropped from the condition id.
CONDITION_SETTINGS = [
    "extended_commands", "command_docs_layout", "blocked_actions", "allow_insecure_coding", "code_timeout_mins",
    "code_sandbox", "relevant_docs_count", "num_examples", "max_messages", "max_commands", "show_command_syntax",
    "narrate_behavior", "chat_bot_messages", "chat_ingame", "only_chat_with", "load_memory", "base_profile",
    "allow_vision", "chat_wake_policy", "mode_chat", "language", "block_place_delay", "spawn_timeout",
]
KNOWN_INFRA = {"minecraft_version", "host", "port", "auth", "mindserver_port", "auto_open_ui", "profiles", "profile",
               "init_message", "speak", "render_bot_view", "log_all_prompts", "task"}
CODE_PATHS = ["src", "settings.js", "main.js", "package.json", "package-lock.json", "patches", "profiles/defaults",
              "bots/execTemplate.js", "bots/lintTemplate.js", "eslint.config.js"]
DEP_PACKAGES = ["mineflayer", "mineflayer-pathfinder", "minecraft-protocol", "minecraft-data", "prismarine-physics",
                "mineflayer-collectblock", "mineflayer-pvp", "mineflayer-auto-eat", "ses", "@anthropic-ai/sdk", "openai"]
PROMPT_KEYS = ["conversing", "coding", "saving_memory", "bot_responder", "image_analysis"]


def _sha(b: bytes | str, n: int = 16) -> str:
    if isinstance(b, str):
        b = b.encode()
    return hashlib.sha256(b).hexdigest()[:n]


def _safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"[:300]}


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 30) -> str:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=True).stdout


def tree_hash(root: Path, rels: list[str]) -> dict:
    """Content hash of the files Mindcraft runs (tracked or not), independent of git."""
    files = []
    for rel in rels:
        p = root / rel
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files += [f for f in p.rglob("*") if f.is_file() and "node_modules" not in f.parts and f.name != ".DS_Store"]
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(str(f.relative_to(root)).encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return {"sha256_16": h.hexdigest()[:16], "n_files": len(files)}


def git_state(repo: Path) -> dict:
    g = ["git", "--no-optional-locks", "-C", str(repo)]
    status = _run(g + ["status", "--porcelain", "--untracked-files=all"])
    lines = [x for x in status.splitlines() if x.strip()]
    diff = subprocess.run(g + ["diff", "HEAD", "--binary"], capture_output=True, timeout=60).stdout
    return {"head": _run(g + ["rev-parse", "HEAD"]).strip(), "dirty": bool(lines),
            "n_modified": sum(1 for x in lines if not x.startswith("??")), "n_untracked": sum(1 for x in lines if x.startswith("??")),
            "tracked_diff_sha256_16": _sha(diff), "status_sha256_16": _sha(status)}


def node_effective_settings(repo: Path, settings_json: dict) -> dict:
    """settings.js defaults with the bench's SETTINGS_JSON applied last, as main.js does."""
    js = ("import(process.argv[1]).then(m => process.stdout.write(JSON.stringify(m.default)))")
    base = json.loads(_run(["node", "--input-type=module", "-e", js, (repo / "settings.js").as_uri()], cwd=repo))
    eff = {**base, **settings_json}
    return eff


def dep_versions(repo: Path) -> dict:
    out = {}
    for name in DEP_PACKAGES:
        pj = repo / "node_modules" / name / "package.json"
        out[name] = json.loads(pj.read_text()).get("version") if pj.exists() else None
    pf = repo / "patches"
    out["patches"] = {p.name: _sha(p.read_bytes()) for p in sorted(pf.glob("*.patch"))} if pf.exists() else {}
    return out


def effective_profile(repo: Path, profile_path: str, base_profile: str) -> dict:
    """Mindcraft's merge order: _default.json <- <base_profile>.json <- the agent profile."""
    d = json.loads((repo / "profiles" / "defaults" / "_default.json").read_text())
    b = json.loads((repo / "profiles" / "defaults" / f"{base_profile}.json").read_text())
    p = json.loads(Path(profile_path).read_text())
    eff = {**d, **b, **p}
    if "modes" in d or "modes" in b or "modes" in p:
        eff["modes"] = {**d.get("modes", {}), **b.get("modes", {}), **p.get("modes", {})}
    return eff


def prompt_conditions(eff: dict, self_prompt: str) -> dict:
    out = {k: {"sha256_16": _sha(eff[k]), "chars": len(eff[k])} for k in PROMPT_KEYS if isinstance(eff.get(k), str)}
    ex = eff.get("conversation_examples") or []
    out["conversation_examples"] = {"sha256_16": _sha(json.dumps(ex, sort_keys=True)), "n": len(ex),
                                    "n_with_newAction": sum(1 for e in ex if "!newAction" in json.dumps(e))}
    cx = eff.get("coding_examples") or []
    out["coding_examples"] = {"sha256_16": _sha(json.dumps(cx, sort_keys=True)), "n": len(cx)}
    out["self_prompt"] = self_prompt
    conv = eff.get("conversing") or ""
    out["conversing_has_friendly_persona"] = "friendly" in conv
    out["conversing_first_placeholder"] = min(((conv.find(t), t) for t in ("$COMMAND_DOCS", "$STATS", "$SELF_PROMPT") if t in conv), default=(-1, None))[1]
    return out


def model_conditions(cfg: dict, model_key: str, eff_profile: dict) -> dict:
    m = cfg["models"].get(model_key, {})
    prof_model = eff_profile.get("model")
    out = {"key": model_key, "profile_model": prof_model, "profile_embedding": eff_profile.get("embedding"),
           "engine": m.get("engine"), "hf_repo": m.get("hf_repo"), "hf_revision": m.get("hf_revision"),
           "hf_file": m.get("hf_file"), "lms_path": m.get("lms_path"), "load_context_length": m.get("load_context_length"),
           "prompt_order": m.get("prompt_order"), "params": (prof_model or {}).get("params") if isinstance(prof_model, dict) else None}
    lms = os.path.expanduser("~/.lmstudio/bin/lms")
    if os.path.exists(lms) and m.get("identifier"):
        out["lms_version"] = _safe(lambda: _run([lms, "version"]).strip()[:200])
        out["lms_ps_row"] = _safe(lambda: next((r for r in json.loads(_run([lms, "ps", "--json"])) if r.get("identifier") == m["identifier"]), None))
        out["lms_runtimes"] = _safe(lambda: _run([lms, "runtime", "ls"]).strip()[:2000])
    load_rec = Path(cfg.get("_load_record_dir", "results/raw/checks")) / f"load_{model_key}.json"
    if load_rec.exists():
        out["load_record"] = json.loads(load_rec.read_text())
    return out


def machine_state() -> dict:
    top = _safe(lambda: _run(["ps", "-Ao", "pcpu,rss,comm", "-r"]).splitlines()[1:9])
    return {"os": platform.platform(), "loadavg": _safe(lambda: os.getloadavg()), "top_cpu_processes": top,
            "swap": _safe(lambda: _run(["sysctl", "-n", "vm.swapusage"]).strip()),
            "other_paper_servers": _safe(lambda: len([x for x in _run(["ps", "-Ao", "command"]).splitlines() if "paper-" in x and ".jar" in x]))}


def collect_conditions(cfg: dict, model_key: str, repo: Path, settings_json: dict, profiles: list[str],
                       label: str = "", bench_root: Path | None = None) -> dict:
    eff_settings = _safe(node_effective_settings, repo, settings_json)
    base_profile = (eff_settings.get("base_profile") if isinstance(eff_settings, dict) else None) or "assistant"
    eff_profiles = [_safe(effective_profile, repo, p, base_profile) for p in profiles]
    first = eff_profiles[0] if eff_profiles and "error" not in eff_profiles[0] else {}
    cond_settings = {k: eff_settings.get(k) for k in CONDITION_SETTINGS} if isinstance(eff_settings, dict) else eff_settings
    unlisted = sorted(set(eff_settings) - set(CONDITION_SETTINGS) - KNOWN_INFRA) if isinstance(eff_settings, dict) else []
    modes_sets = {json.dumps(p.get("modes", {}), sort_keys=True) for p in eff_profiles if isinstance(p, dict) and "error" not in p}
    prompt_sets = {json.dumps(prompt_conditions(p, cfg["mindcraft"]["self_prompt"]), sort_keys=True)
                   for p in eff_profiles if isinstance(p, dict) and "error" not in p}
    conditions = {
        "label": label,
        "settings": cond_settings,
        "unlisted_settings": {k: eff_settings[k] for k in unlisted},
        "modes": [json.loads(s) for s in sorted(modes_sets)],            # one entry when all agents share modes
        "prompts": [json.loads(s) for s in sorted(prompt_sets)],          # one entry when all agents share prompts
        "model": model_conditions(cfg, model_key, first),
        "keep_alive": cfg["mindcraft"].get("keep_alive"),
        "max_tokens_rule": {k: cfg["lmstudio"].get(k) for k in ("context_length", "enforce_context_limit", "prompt_chars_per_token_floor")},
        "world": {k: cfg["server"].get(k) for k in ("seed", "paper_build", "paper_version")} | {
            "difficulty": cfg["server"]["properties"].get("difficulty"), "view_distance": cfg["server"]["properties"].get("view-distance")},
    }
    code = {"git": _safe(git_state, repo), "worktree": _safe(tree_hash, repo, CODE_PATHS), "deps": _safe(dep_versions, repo),
            "node": _safe(lambda: _run(["node", "-v"]).strip())}
    if bench_root:
        code["bench_files"] = _safe(tree_hash, bench_root, ["stage_a", "stage_b", "common", "mindcraft_patch", "setup", "bench.config.json"])
        code["bench_profiles"] = _safe(tree_hash, bench_root, [str(Path("profiles") / model_key)])
    # condition_id: what the agents experience (settings, modes, prompts, model, world) and the code that runs them;
    # excludes machine state and timestamps.
    ident = {"conditions": {k: v for k, v in conditions.items() if k != "label"},
             "code": {"worktree": code["worktree"], "deps": code["deps"]}}
    return {"condition_id": _sha(json.dumps(ident, sort_keys=True, default=str), 12), "conditions": conditions,
            "code": code, "effective_settings": eff_settings, "machine_at_start": machine_state()}


if __name__ == "__main__":  # dry check: python conditions.py <repo> <model_key> [profile ...]
    import sys
    root = Path(__file__).resolve().parents[4] if len(Path(__file__).resolve().parents) > 4 else Path.cwd()
    bench = Path(os.environ.get("BENCH_ROOT", "<BENCH>"))
    cfg = json.loads((bench / "bench.config.json").read_text())
    repo = Path(sys.argv[1]); key = sys.argv[2]
    profs = sys.argv[3:] or [str(bench / "profiles" / key / "agent_01.json")]
    s = dict(cfg["mindcraft"]["settings_overrides"])
    print(json.dumps(collect_conditions(cfg, key, repo, s, profs, label="dry-check", bench_root=bench), indent=1, default=str))
