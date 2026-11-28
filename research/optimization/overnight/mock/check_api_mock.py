#!/usr/bin/env python3
"""Checks for validate_api_mock.sh (one scenario's output folder). Prints ok/FAIL lines; exit 1 if anything failed.

  CHECK_FAKE_KEY=<the fake key> python check_api_mock.py <scenario> <out_dir> <fake_api_stats.json> [<mock_lms_events.jsonl>]

Scenarios: main, guard_boundary, guard_mid, key_leak, no_lmstudio, rate_limits, smoke_transient, cache_layout,
no_embedding. The fake key comes from the environment and is never printed or written.
"""
from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
BENCH = KIT.parent.parent.parent
sys.path.insert(0, str(KIT))
import api_kit  # noqa: E402

FAILS: list[str] = []


def check(cond, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


def port_free(port: int) -> bool:
    """No listener (the kit's and run_stage_b's test: SO_REUSEADDR, so TIME_WAIT sockets of closed connections do not
    count)."""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def run_metas(out: Path) -> dict:
    return {p.parent.relative_to(out).as_posix(): json.loads(p.read_text())
            for p in sorted(out.glob("**/stageB/*/run_meta.json")) + sorted(out.glob("_set_aside/*/run_meta.json"))
            if "/tree/" not in p.as_posix()}


def common(out: Path, key: str, scenario: str) -> dict:
    state = json.loads((out / "state.json").read_text())
    log = (out / "kit_log.txt").read_text()
    # the key: never on disk (except in the key_leak scenario, where it must be found)
    hits = api_kit.scan_for_secret(out, key)
    if scenario == "key_leak":
        check(bool(hits), f"the leaked key was found on disk by an independent scan ({len(hits)} file(s): {hits[:4]})")
    else:
        check(hits == [], f"the fake API key is in no file under the output folder (independent scan; {hits[:4]})")
    scans = state.get("key_scans") or []
    check(len(scans) >= 2, f"the kit scanned the output folder for the key {len(scans)} times")
    # no real endpoint anywhere
    texts = "".join(p.read_text(errors="replace") for p in list((out / "configs").glob("*.json"))
                    + list((out / "profiles").glob("**/*.json")))
    check("anthropic.com" not in texts and ":1234" not in texts, "configs and profiles name neither api.anthropic.com nor :1234")
    for name, meta in run_metas(out).items():
        snap = meta.get("config_snapshot") or {}
        api = (snap.get("_kit") or {}).get("api") or {}
        check(api.get("base_url", "").startswith("http://127.0.0.1:") and key not in json.dumps(meta),
              f"{name}: run_meta API base URL is the fake server, no key in run_meta")
    for p in (25623, 8623):
        check(port_free(p), f"nothing left listening on {p}")
    return {"state": state, "log": log}


def api_meta_checks(name: str, meta: dict, emb_available: bool, params: dict | None = None) -> None:
    snap = meta.get("config_snapshot") or {}
    cond = meta.get("conditions") or {}
    am = meta.get("api_model") or {}
    lm = meta.get("lmstudio_load") or {}
    check(am.get("model") == "claude-haiku-5-5" and am.get("provider") == "anthropic"
          and am.get("params") == (params or {"output_config": {"effort": "medium"}})
          and (am.get("embedding") or {}).get("available") is emb_available,
          f"{name}: api_model block (model, params, embedding available={emb_available}) {am.get('embedding')}")
    check((cond.get("model") or {}).get("load_flags", {}).get("method") == "api"
          and (cond.get("model") or {}).get("identifier") == "claude-haiku-5-5"
          and (cond.get("max_tokens_rule") or {}).get("api") == "anthropic"
          and str(lm.get("lms_ps_row", "")).startswith("N/A") and str(meta.get("lms_ps", "")).startswith("N/A")
          and str(meta.get("concurrency_setting_as_recorded", "")).startswith("N/A")
          and snap.get("lmstudio", {}).get("enforce_context_limit") is False,
          f"{name}: LM Studio-only records say N/A (load flags, lms ps, concurrency, max_tokens rule, no context cap)")
    check("_note" in (meta.get("lmstudio_models") or {}) and "claude-haiku-5-5" not in json.dumps(
        ((meta.get("lmstudio_models") or {}).get("openai_models") or {})),
          f"{name}: run_meta has LM Studio's real listing (the preflight entry is not recorded)")
    check(not meta.get("conditions_error") and meta.get("condition_id"), f"{name}: condition record complete "
          f"(condition_id {meta.get('condition_id')})")


# conversation_examples "fixed" (mindcraft-ce/src/models/ext/prompt_content.js FIXED_EXAMPLE_FIRST_TURNS), as the fake API
# logs them: the first line of "Example 1:" and "Example 2:" (src/utils/text.js stringifyTurns)
FIXED_FIRST_LINES = ["System output: You are self-prompting with the goal: 'Make iron ingots'. Respond:",
                     "System output: Messages since your last turn:"]
NO_EMB = {"haiku55_high_cache_noex": "none", "haiku55_high_cache_fixedex": "fixed"}


def no_embedding_checks(out: Path, state: dict, log: str, steps: dict, metas: dict) -> None:
    """haiku55_high_cache_noex / _fixedex (api_models.json embedding: null, on_settings conversation_examples none /
    fixed), K2 ON trials with the mock LM Studio running: LM Studio (the mock standing in for 127.0.0.1:1234) gets no
    request at all, from the kit, the bench runner or Mindcraft."""
    want = [f"smoke-{m}-K1-on" for m in NO_EMB] + [f"B-{m}-K2-on" for m in NO_EMB]
    check(all(steps.get(s, {}).get("status") == "done" for s in want), f"all steps done {[(s, steps.get(s, {}).get('status')) for s in want]}")
    check("ALL DONE" in log and "failed steps: none" in log, "kit finished with no failed step")
    lst = json.loads((out / "mock_lms_stats.json").read_text()) if (out / "mock_lms_stats.json").exists() else {}
    check(lst.get("requests") == 0 and lst.get("embeddings") == 0 and lst.get("chat") == 0 and not lst.get("loaded"),
          f"mock LM Studio (standing in for 127.0.0.1:1234) got no request at all: {lst.get('requests')} requests "
          f"{lst.get('by_path')}, {lst.get('embeddings')} embeddings, loaded {lst.get('loaded')}")
    pw = (out / "port1234_watch.txt").read_text() if (out / "port1234_watch.txt").exists() else ""
    # listen mode: every connection; lsof mode (LM Studio was running): connections of node or python processes
    conns = [ln for ln in pw.splitlines() if ln.startswith("CONNECTION")
             or (ln.startswith("LSOF") and len(ln.split()) > 2 and ln.split()[2].lower().startswith(("node", "python")))]
    check(pw.startswith("MODE") and not conns,
          f"127.0.0.1:1234: no connection during the scenario ({pw.splitlines()[0] if pw else 'no watch file'}; {conns[:2]})")
    lms_lines = [ln for ln in log.splitlines() if "]   lms " in ln or ln.startswith("  lms ")]
    check(not lms_lines and "[OK] LM Studio: not used" in log, f"the kit ran no lms command and says LM Studio is not used {lms_lines[:2]}")
    # haiku55_high_cache's params as api_models.json has them (since 2026-11-27 with timeout_ms / max_retries)
    lay = api_kit.load_api_models()["models"]["haiku55_high_cache"]["params"]
    ids = {}
    for m, mode in NO_EMB.items():
        prof = sorted((out / "profiles" / "api" / m).glob("agent_*.json"))
        ps = [json.loads(p.read_text()) for p in prof]
        check(len(ps) == 10 and all("embedding" not in p and p["model"] == {"api": "anthropic", "model": "claude-haiku-5-5",
              "params": lay, "url": (state.get("args") or {}).get("mock_anthropic")} for p in ps),
              f"{m}: 10 profiles with no embedding block, model block of haiku55_high_cache")
        for name, meta in metas.items():
            if f"/{m}_K" not in "/" + name:
                continue
            api_meta_checks(name, meta, False, lay)
            cm = (meta.get("conditions") or {}).get("model") or {}
            eff = meta.get("effective_settings") or {}
            pci = (eff.get("gates") or {}).get("promptContentInfo") or {}
            lm = meta.get("lmstudio_load") or {}
            check(cm.get("embedding_available") is False and cm.get("embedding_configured") is False
                  and ((meta.get("api_model") or {}).get("embedding") or {}).get("configured") is False
                  and str(lm.get("embedding_ps_row", "")).startswith("N/A: no embedding model")
                  and "no embedding model" in str(meta.get("lms_ps")),
                  f"{name}: embedding not configured and not available, LM Studio records N/A (not used)")
            check((meta.get("settings_json") or {}).get("conversation_examples") == mode
                  and (eff.get("merged") or {}).get("conversation_examples") == mode
                  and (meta.get("conditions") or {}).get("settings", {}).get("conversation_examples") == mode
                  and pci.get("conversation_examples_mode") == mode,
                  f"{name}: conversation_examples {mode} in settings_json, effective_settings, conditions and the "
                  f"promptContentInfo gate {pci.get('conversation_examples_mode')}")
            if name.startswith("stageB/"):
                ids[m] = meta.get("condition_id")
            run = out / name
            ev = [json.loads(x) for p in sorted((run / "mindcraft").glob("*.jsonl")) for x in p.read_text().splitlines()
                  if x.strip()]
            emb_ev = [e for e in ev if e.get("event") == "embedding_cache"]
            ce = [e for e in ev if e.get("event") == "conversation_examples"]
            n_agents = len(list((run / "mindcraft").glob("agent_*.jsonl")))
            check(not emb_ev and len(ce) >= n_agents > 0 and all(e.get("mode") == mode and e.get("embedding_model") is False for e in ce),
                  f"{name}: agent logs: no embedding_cache event, {len(ce)} conversation_examples events "
                  f"(mode {mode}, embedding_model false)")
            con = (run / "mindcraft_console.log").read_text(errors="replace") if (run / "mindcraft_console.log").exists() else ""
            bad = [x for x in ("Error with embedding model", "selected examples:", "127.0.0.1:1234", "embeddings")
                   if x in con]
            check(con and "Received." in con and not bad,
                  f"{name}: Mindcraft console has API replies and no embedding activity or example selection {bad}")
    check(len(ids) == 2 and len(set(ids.values())) == 2, f"the two entries get different condition_ids {ids}")
    # what the fake API received: no examples at all for _noex, the same two on every call for _fixedex
    reqs = [json.loads(x) for x in (out / "mock_api_requests.jsonl").read_text().splitlines() if x.strip()]
    spans = {}
    for name, meta in metas.items():
        for m in NO_EMB:
            if f"/{m}_K" in "/" + name:
                spans[name] = (m, meta.get("started") or 0, meta.get("t_end") or 1e18)
    seen = {m: [] for m in NO_EMB}
    for r in reqs:
        if r.get("purpose") != "conversation":
            continue
        for _, (m, t0, t1) in spans.items():
            if t0 <= r.get("t", 0) <= t1:
                seen[m].append(r.get("examples"))
    noex, fixed = seen["haiku55_high_cache_noex"], seen["haiku55_high_cache_fixedex"]
    check(noex and all(e is None for e in noex), f"fake API: {len(noex)} _noex conversation requests, none with an "
          "\"Examples of how to respond:\" block")
    check(fixed and all(e == FIXED_FIRST_LINES for e in fixed),
          f"fake API: {len(fixed)} _fixedex conversation requests, each with the same two examples "
          f"{sorted({json.dumps(e) for e in fixed})[:3]}")


def main() -> int:
    scenario, out, stats_p = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    events_p = Path(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else None
    key = os.environ.get("CHECK_FAKE_KEY", "")
    if "FAKE" not in key:
        sys.exit("CHECK_FAKE_KEY must be the fake key")
    stats = json.loads(stats_p.read_text()) if stats_p.exists() and stats_p.read_text().strip() else {}
    print(f"== {scenario}: {out}")
    c = common(out, key, scenario)
    state, log = c["state"], c["log"]
    steps = state.get("steps", {})
    metas = run_metas(out)
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0 and not stats.get("bad_requests"),
          f"fake API: {stats.get('key_ok')} requests with the right key, {stats.get('key_bad')} with another, "
          f"no rejected request shape {stats.get('bad_requests')}")
    if events_p and events_p.exists():
        ev = [json.loads(x) for x in events_p.read_text().splitlines() if x.strip()]
        loads = [e for e in ev if e.get("kind") == "load"]
        if scenario == "no_embedding":
            check(not ev, f"mock LM Studio: no load, unload or other event ({len(ev)} events)")
        else:
            check(loads and all(e.get("modelKey") == "text-embedding-nomic-embed-text-v1.5" for e in loads),
                  f"mock LM Studio: {len(loads)} loads, all of them the embedding model (no LLM ever loaded)")
    if scenario == "main":
        want = ["smoke-haiku55-K1-on", "B-haiku55-K10-on", "B-haiku55-K10-off", "B-haiku55-K3-off", "B-haiku55-K3-on"]
        check(all(steps.get(s, {}).get("status") == "done" for s in want), f"all API steps done {[(s, steps.get(s, {}).get('status')) for s in want]}")
        check("ALL DONE" in log and "failed steps: none" in log, "kit finished with no failed step")
        prof = out / "profiles" / "api" / "haiku55"
        src = BENCH / "profiles" / "qwen36"
        bad = []
        for p in sorted(prof.glob("agent_*.json")):
            a, b = json.loads(p.read_text()), json.loads((src / p.name).read_text())
            if a["model"] != {"api": "anthropic", "model": "claude-haiku-5-5", "params": {"output_config": {"effort": "medium"}},
                              "url": (state.get("args") or {}).get("mock_anthropic")}:
                bad.append(p.name)
            b["embedding"]["url"] = a["embedding"]["url"]
            if {k: v for k, v in a.items() if k != "model"} != {k: v for k, v in b.items() if k != "model"}:
                bad.append(p.name + " (other keys)")
        check(len(list(prof.glob("agent_*.json"))) == 10 and not bad, f"10 profiles = qwen36 with the model block replaced {bad}")
        for name, meta in metas.items():
            if name.startswith("stageB/") or name.startswith("smoke/"):
                api_meta_checks(name, meta, True)
        on = metas.get("stageB/haiku55_K10_on", {}).get("condition_id")
        off = metas.get("stageB/haiku55_K10_off", {}).get("condition_id")
        on3 = metas.get("stageB/haiku55_K3_on", {}).get("condition_id")
        check(on and off and on != off and on == on3, f"condition_id: ON {on} == ON K3 {on3}, OFF {off} differs")
        so_on = metas.get("stageB/haiku55_K10_on", {}).get("settings_json", {})
        so_off = metas.get("stageB/haiku55_K10_off", {}).get("settings_json", {})
        check(so_on.get("extended_commands") is True and so_off.get("extended_commands") is False
              and so_off.get("chat_routing") == "stock", "ON arm = new setup, OFF arm = pure old setup")
        check(stats.get("refusals") == 1 and int((stats.get("by_status") or {}).get("429", 0)) > 0,
              f"fake API sent one refusal and some 429s ({stats.get('by_status')})")
        cmp = (out / "comparison.md").read_text()
        csv_head = (out / "comparison.csv").read_text().splitlines()[0]
        need = ["## Anthropic API per trial", "$/agent-h", "cache-read share", "refusals", "429", "529", "5xx", "retries",
                "p50 req s", "p95 req s", "API spend in these nights"]
        check(all(x in cmp for x in need), f"comparison.md has the API table ({[x for x in need if x not in cmp]} missing)")
        check(all(x in csv_head for x in ["api_usd_per_agent_h", "api_cache_read_share", "api_refusals", "api_http_429",
                                          "api_http_529", "api_http_5xx", "api_retries", "api_p50_request_latency_s",
                                          "api_p95_request_latency_s"]) and "decisions_per_agent_hour" in csv_head,
              "comparison.csv keeps its columns and adds the api_* columns")
        rows = [ln for ln in cmp.splitlines() if ln.startswith("| ") and "haiku55_K" in ln and ("| trial |" in ln or "| smoke |" in ln)]
        check(len(rows) >= 5, f"API table rows for the 4 trials and the smoke trial ({len(rows)})")
        check("cost guard:" in log and "API spend tonight" in log and "-> run" in log, "cost guard lines in kit_log.txt")
        check(all(c in cmp for c in ("429 share", "retries/call", "throttled")) and "api_throttled" in csv_head,
              "comparison has the throttle columns (429 share, retries/call, throttled)")
        rl = ((state.get("api") or {}).get("rate_limits") or {}).get("haiku55") or {}
        check((rl.get("limits_per_min") or {}).get("requests") == 4000 and [p["decision"] for p in rl.get("projections", [])] == ["ok", "ok"]
              and "rate limits (haiku55) from the smoke trial's headers" in cmp,
              f"rate limits read from the fake's headers (Start tier) and projected for K10 and K3: fine {rl.get('limits_per_min')}")
        recs = [json.loads(x) for p in out.glob("stageB/*/mindcraft/*.jsonl") for x in p.read_text().splitlines()
                if '"llm_call"' in x]
        check(recs and sum(1 for r in recs if isinstance(r.get("ratelimit"), dict)) / len(recs) > 0.9,
              f"llm_call records carry the anthropic-ratelimit-* headers ({len(recs)} records)")
    elif scenario == "guard_boundary":
        check(steps.get("smoke-haiku55-K1-on", {}).get("status") == "done", "smoke trial ran")
        sk = [s for s, v in steps.items() if s.startswith("B-") and v.get("status") == "skipped"
              and "pair skipped" in (v.get("note") or "")]
        check(len(sk) == 4, f"the cost guard skipped both pairs (all 4 trials) after the smoke trial: {sk}")
        check("pair skipped" in log and "-> skip" in log, "kit_log says why, per pair")
        check((out / "comparison.md").exists(), "the analysis still ran")
    elif scenario == "guard_mid":
        st = steps.get("B-haiku55-K10-on", {})
        check(st.get("status") == "failed" and "cost guard" in log and "[cost guard]" in log,
              f"the cost guard stopped B-haiku55-K10-on during the trial ({st.get('status')})")
        spent = (state.get("api") or {}).get("spent_usd")
        cap = (state.get("api") or {}).get("max_usd")
        check(spent is not None and cap is not None, f"spend recorded: ${spent} of cap ${cap}")
        check(any("cost_guard" in p.name or "api_halted" in p.name for p in (out / "_set_aside").glob("*")),
              "the stopped trial was set aside (moved, not deleted)")
        check("will retry" not in log.split("### START B-haiku55-K10-on")[-1], "no retry after a cost-guard stop")
        lines = [ln for ln in log.splitlines() if "-> sending SIGINT" in ln]
        check(bool(lines), f"clean stop (SIGINT, like a deadline): {lines[:1]}")
    elif scenario == "key_leak":
        check(state.get("key_leak") and "API KEY FOUND ON DISK" in log, "the kit's scan found the key and logged it loudly")
        check(key not in log, "the loud message names the files, not the key")
        check("### STOPPED" in log, "the night stopped")
    elif scenario == "rate_limits":
        for s in ("B-haiku55-K10-on", "B-haiku55-K10-off"):
            check(steps.get(s, {}).get("status") == "skipped" and (steps[s].get("note") or "").startswith("rate limits: at K=10"),
                  f"{s} skipped for the rate limits ({(steps.get(s) or {}).get('note', '')[:120]})")
        check(all(steps.get(s, {}).get("status") == "done" for s in ("B-haiku55-K3-off", "B-haiku55-K3-on")), "the K3 pair ran")
        check("!!! RATE LIMITS (haiku55 K=10)" in log and "the K=10 pair is SKIPPED" in log, "loud warning in kit_log.txt")
        cmp = (out / "comparison.md").read_text()
        check("over 150% of a limit: pair skipped" in cmp and "rate limits (haiku55) from the smoke trial's headers: requests 60/min" in cmp,
              "the analysis shows the limits, the projection and the skipped pair")
        rl = state["api"]["rate_limits"]["haiku55"]
        check(rl["limits_per_min"]["requests"] == 60 and rl["projections"][0]["k"] == 10 and rl["projections"][0]["decision"] == "skip",
              f"state.json records it (K10 worst share {rl['projections'][0]['worst_share']}, K3 {rl['projections'][1]['worst_share']})")
    elif scenario == "smoke_transient":
        sm = steps.get("smoke-haiku55-K1-on", {})
        check("runs once more after" in log and "### FAILED smoke-haiku55-K1-on" in log, "the first smoke attempt failed on 529s only and was retried")
        check(sm.get("status") == "done" and sm.get("attempt") == 2, f"the second smoke attempt passed ({sm.get('status')}, attempt {sm.get('attempt')})")
        check(steps.get("B-haiku55-K3-on", {}).get("status") == "done" and not (state.get("api") or {}).get("halt"),
              "the API steps went on (no stop)")
        check(stats.get("outage_529", 0) > 0, f"the fake API answered {stats.get('outage_529')} requests with 529 during the outage")
    elif scenario == "no_lmstudio":
        check(steps.get("smoke-haiku55-K1-on", {}).get("status") == "done", "smoke trial ran without LM Studio")
        check(any("LM Studio is not reachable" in w for w in state.get("warnings", [])), "warning recorded in state.json")
        for name, meta in metas.items():
            api_meta_checks(name, meta, False)
            lm = meta.get("lmstudio_load") or {}
            check(str(lm.get("embedding_ps_row", "")).startswith("N/A") and str(lm.get("lms_version", "")).startswith("N/A"),
                  f"{name}: no lms call recorded as N/A")
        lms_lines = [ln for ln in log.splitlines() if "]   lms " in ln]
        check(not lms_lines, f"the kit ran no lms command while LM Studio was unreachable {lms_lines[:2]}")
        con = "".join(p.read_text(errors="replace") for p in out.glob("smoke/stageB/*/mindcraft_console.log"))
        check("Received." in con, "Mindcraft got API replies with no embedding server (word-overlap fallback)")
    elif scenario == "cache_layout":
        # haiku55 (default layout) and haiku55_cache (params.prompt_layout state_after_history), one K3 ON trial each
        want = ["smoke-haiku55-K1-on", "smoke-haiku55_cache-K1-on", "B-haiku55-K3-on", "B-haiku55_cache-K3-on"]
        check(all(steps.get(s, {}).get("status") == "done" for s in want), f"all steps done {[(s, steps.get(s, {}).get('status')) for s in want]}")
        check("ALL DONE" in log and "failed steps: none" in log, "kit finished with no failed step")
        lay = {"output_config": {"effort": "medium"}, "prompt_layout": "state_after_history"}
        prof = out / "profiles" / "api" / "haiku55_cache"
        blocks = [json.loads(p.read_text())["model"] for p in sorted(prof.glob("agent_*.json"))]
        check(len(blocks) == 10 and all(b == {"api": "anthropic", "model": "claude-haiku-5-5", "params": lay,
                                               "url": (state.get("args") or {}).get("mock_anthropic")} for b in blocks),
              f"10 haiku55_cache profiles with params.prompt_layout {blocks[:1]}")
        for name, meta in metas.items():
            cache = "haiku55_cache" in name
            api_meta_checks(name, meta, True, lay if cache else None)
            cm = (meta.get("conditions") or {}).get("model") or {}
            check((cm.get("params") or {}).get("prompt_layout") == ("state_after_history" if cache else None),
                  f"{name}: conditions.model.params.prompt_layout = {(cm.get('params') or {}).get('prompt_layout')}")
        ids = {n: m.get("condition_id") for n, m in metas.items() if n.startswith("stageB/")}
        check(len(ids) == 2 and len(set(ids.values())) == 2, f"the two layouts get different condition_ids {ids}")
        reqs = [json.loads(x) for x in (out / "mock_api_requests.jsonl").read_text().splitlines() if x.strip()]
        lay_reqs = [r for r in reqs if r.get("system_messages")]
        conv_lay = [r for r in lay_reqs if r.get("purpose") == "conversation"]
        check(conv_lay and len(conv_lay) == len(lay_reqs) and all(r.get("last_role") == "system" and r.get("system_blocks") == 2
                                                                 and r.get("breakpoints") == 3 for r in conv_lay),
              f"fake API: {len(conv_lay)} conversation requests in the state_after_history shape (2 static system blocks, "
              "3 breakpoints, the per-call system message last); no other request has a system message")
        check(any(r.get("purpose") == "conversation" and not r.get("system_messages") for r in reqs)
              and any(r.get("purpose") == "memory_summary" and not r.get("system_messages") for r in reqs),
              "default-layout conversation requests and every memory summary keep the old shape")
        calls = {}
        for run in ("haiku55_K3_on", "haiku55_cache_K3_on"):
            recs = [json.loads(x) for p in (out / "stageB" / run / "mindcraft").glob("*.jsonl") for x in p.read_text().splitlines()
                    if '"llm_call"' in x]
            calls[run] = recs
        cl = [r for r in calls["haiku55_cache_K3_on"] if r.get("ok") and r.get("purpose") == "conversation"]
        cd = [r for r in calls["haiku55_K3_on"] if r.get("ok") and r.get("purpose") == "conversation"]
        check(cl and all(r.get("prompt_layout") == "state_after_history" and r.get("cache_breakpoints") == 3 for r in cl)
              and all("prompt_layout" not in r for r in cd)
              and all("prompt_layout" not in r for r in calls["haiku55_cache_K3_on"] if r.get("purpose") != "conversation"),
              f"llm_call records: {len(cl)} state_after_history conversation calls (prompt_layout, 3 breakpoints); none elsewhere")
        grow = [r for r in cl if (r.get("cache_read_input_tokens") or 0) > 0 and (r.get("cache_read_input_tokens") or 0)
                > min(x.get("cache_read_input_tokens") or 0 for x in cl if (x.get("cache_read_input_tokens") or 0) > 0)]
        check(len(grow) > len(cl) / 4,
              f"the history is read from the cache: {len(grow)} of {len(cl)} calls read more than the static part alone")
        cmp = (out / "comparison.md").read_text()
        check("## Prompt layout (Anthropic API): state_after_history vs default" in cmp
              and "**Δ state_after_history vs default**" in cmp and "state_after_history (haiku55_cache)" in cmp,
              "comparison.md has the Prompt layout table with the Δ row")
        check("| layout |" in cmp, "the API per-trial table has the layout column")
    elif scenario == "no_embedding":
        no_embedding_checks(out, state, log, steps, metas)
    print(f"== {scenario}: {'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
