"""Stage A: LLM-only throughput with N simulated Mindcraft agents (no Minecraft).

  python stage_a/bench_llm.py --model qwen36                 # N in {1,3,6,10}, 2 min warm-up + 10 min each
  python stage_a/bench_llm.py --model qwen36 --n 3 --warmup 20 --measure 60 --label smoke   # quick smoke test

Each simulated agent: starts from a real captured Mindcraft prompt (stage_a/templates/<model>/*.json, produced by
run_stage_b.py --capture-prompts), sends a streaming chat request, appends the reply + ~300 tokens of fake game state,
waits think_time_s (1 s), repeats. History is capped like Mindcraft (max_messages) and kept under the context length.
The numbers in the system prompt's stats/inventory section are perturbed each turn, because in real Mindcraft that
section changes every call (so it breaks prefix caching at the same spot). With the default prompt order that section
sits before the command docs; with prompt_order "static_first" (Qwen) it sits after them, and the docs stay cacheable.
Each simulated agent uses its own name (agent_01 in the captured prompt -> agent_NN), like the real profiles.
Each request sends max_tokens = context_length - ceil(prompt_chars / 3.0) (lmstudio.enforce_context_limit), because
LM Studio does not stop a reply at the loaded context; the same rule is in the Mindcraft patch. After the window,
in-flight requests get stage_a.drain_s to finish, then are cancelled and logged as in_flight_at_end.

Per request -> results/raw/stageA/<model>_N<n>/requests.jsonl ; system stats -> sys_stats.csv ; meta.json
meta.json also records the run's conditions (common/conditions.py; QUESTIONS.md Q20): the sha256 of each template,
the model with its LM Studio load flags (`lms ps --json` rows, `lms version`, `lms runtime ls`), the bench file
hashes and a condition_id. Templates captured before 2026-11-25 come from the old setup (extended_commands off).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import RAW, ROOT, lms_ps, lms_ps_json, lms_run, lmstudio_models, load_config, on_ac_power, start_caffeinate, unique_dir, write_json  # noqa: E402
import conditions  # noqa: E402  (common/conditions.py: condition record)
from sysmon import SysMon  # noqa: E402

ITEMS = ["oak_log", "cobblestone", "dirt", "oak_planks", "stick", "wooden_pickaxe", "stone_pickaxe", "coal",
         "raw_iron", "torch", "crafting_table", "bread", "apple", "wheat_seeds", "furnace", "iron_ingot", "sand", "gravel"]
BLOCKS = ["grass_block", "dirt", "stone", "oak_log", "oak_leaves", "water", "sand", "coal_ore", "iron_ore",
          "short_grass", "andesite", "granite", "birch_log", "gravel", "copper_ore"]
ENTITIES = ["cow", "sheep", "pig", "chicken", "zombie", "skeleton", "creeper", "spider"]
VERBS = ["Collected", "Placed", "Crafted", "Smelted", "Picked up", "Moved to", "Failed to reach", "Mined"]
CMD_RE = re.compile(r"![a-zA-Z]+")


def fake_state(target_tokens: int, chars_per_token: float) -> str:
    """~target_tokens of plausible Mindcraft 'system' feedback text."""
    target_chars = int(target_tokens * chars_per_token)
    parts = ["Action output:"]
    while sum(len(p) for p in parts) < target_chars * 0.55:
        parts.append(f"{random.choice(VERBS)} {random.randint(1, 16)} {random.choice(ITEMS)} at "
                     f"x:{random.randint(-300, 300)}, y:{random.randint(50, 90)}, z:{random.randint(-300, 300)}.")
    parts.append("\nINVENTORY: " + ", ".join(f"{random.choice(ITEMS)}: {random.randint(1, 64)}" for _ in range(8)))
    parts.append("\nNEARBY_BLOCKS: " + ", ".join(random.sample(BLOCKS, 8)))
    parts.append("\nNEARBY_ENTITIES: " + ", ".join(random.sample(ENTITIES, 3)))
    parts.append(f"\nPosition: x: {random.uniform(-300, 300):.2f}, y: {random.uniform(50, 90):.2f}, z: {random.uniform(-300, 300):.2f}"
                 f"\nHealth: {random.randint(8, 20)} / 20\nHunger: {random.randint(8, 20)} / 20")
    text = " ".join(parts)
    while len(text) < target_chars:
        text += f" {random.choice(VERBS)} {random.choice(ITEMS)}."
    return text[:max(target_chars, 200)] + ("\nYou are self-prompting with the goal: 'You are a player in this Minecraft world. "
                                            "Play the game.'. Your next response MUST contain a command with this syntax: !commandName. Respond:")


def perturb_system(sys_prompt: str) -> str:
    """Randomize numbers in the dynamic STATS/INVENTORY part, mimicking a real call. That part starts at
    "Summarized memory" and ends at the command docs (default order) or at the examples (static_first order)."""
    a = sys_prompt.find("Summarized memory")
    ends = [i for i in (sys_prompt.find("*COMMAND DOCS", max(a, 0)), sys_prompt.find("Examples of how to respond", max(a, 0))) if i > a]
    if a < 0 or not ends:
        a, b = 0, len(sys_prompt) // 4
    else:
        b = min(ends)
    mid = re.sub(r"\d+(?:\.\d+)?", lambda m: str(max(0, int(float(m.group()) + random.randint(-3, 3)))), sys_prompt[a:b])
    return sys_prompt[:a] + mid + sys_prompt[b:]


def load_templates(tdir: Path) -> list[dict]:
    out = []
    for f in sorted(tdir.glob("*.json")):
        d = json.loads(f.read_text())
        req = d.get("request") or {}
        msgs = req.get("messages") or []
        if not msgs or msgs[0].get("role") != "system":
            continue
        out.append({"file": f.name, "system": msgs[0]["content"], "turns": msgs[1:],
                    "prompt_tokens": (d.get("usage") or {}).get("prompt_tokens")})
    return out


async def stream_chat(client: httpx.AsyncClient, url: str, body: dict) -> dict:
    t0 = time.time()
    ttft_any = ttft_content = None
    content, reasoning = [], []
    usage, finish, n_chunks = None, None, 0
    async with client.stream("POST", url, json=body, timeout=httpx.Timeout(900.0, connect=10.0)) as r:
        if r.status_code != 200:
            txt = (await r.aread()).decode(errors="replace")[:300]
            raise RuntimeError(f"HTTP {r.status_code}: {txt}")
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                ev = json.loads(data)
            except json.JSONDecodeError:
                continue
            if ev.get("usage"):
                usage = ev["usage"]
            for ch in ev.get("choices") or []:
                delta = ch.get("delta") or {}
                c = delta.get("content")
                rz = delta.get("reasoning_content") or delta.get("reasoning")
                if (c or rz) and ttft_any is None:
                    ttft_any = time.time() - t0
                if c:
                    if ttft_content is None:
                        ttft_content = time.time() - t0
                    content.append(c)
                if rz:
                    reasoning.append(rz)
                if c or rz:
                    n_chunks += 1
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
    return {"t_start": t0, "t_end": time.time(), "content": "".join(content), "reasoning": "".join(reasoning),
            "usage": usage, "finish_reason": finish, "ttft_s": ttft_any, "ttft_content_s": ttft_content, "n_chunks": n_chunks}


async def agent_loop(i: int, n: int, ctx: dict, out, t_warm_end: float, t_end: float) -> None:
    cfg, templates = ctx["cfg"], ctx["templates"]
    sa = cfg["stage_a"]
    tmpl = templates[i % len(templates)]
    name = f"agent_{i + 1:02d}"  # captured prompts are agent_01's; real agents differ only by name
    turns = [dict(m, content=m["content"].replace("agent_01", name)) if isinstance(m.get("content"), str) else dict(m)
             for m in tmpl["turns"]]
    cpt = 3.6  # chars per token, recalibrated from real usage
    budget = cfg["lmstudio"]["context_length"] - sa["output_reserve_tokens"]
    await asyncio.sleep(random.uniform(0, 2.0))  # de-synchronize agent starts
    while time.time() < t_end:
        sys_src = templates[random.randrange(len(templates))]["system"]
        system = perturb_system(sys_src.replace("agent_01", name))
        turns = turns[-sa["max_history_messages"]:]
        while turns and (len(system) + sum(len(str(m.get("content", ""))) for m in turns)) / cpt > budget:
            turns = turns[1:]
        if turns and turns[0].get("role") == "assistant":
            turns = turns[1:]
        body = {"model": ctx["identifier"], "messages": [{"role": "system", "content": system}] + turns,
                "stream": True, "stream_options": {"include_usage": True}, "stop": sa["stop"], **ctx["params"]}
        prompt_chars = len(system) + sum(len(str(m.get("content", ""))) for m in turns)
        if sa.get("max_tokens"):
            body["max_tokens"] = sa["max_tokens"]
        elif ctx["max_tokens_for"]:
            body["max_tokens"] = ctx["max_tokens_for"](prompt_chars)
        rec = {"agent": f"sim_{i + 1:02d}", "N": n, "model": ctx["model_key"], "identifier": ctx["identifier"],
               "n_messages": len(body["messages"]), "prompt_chars": prompt_chars, "max_tokens": body.get("max_tokens")}
        t_req = time.time()
        try:
            res = await stream_chat(ctx["client"], ctx["url"], body)
            u = res["usage"] or {}
            lat = res["t_end"] - res["t_start"]
            out_tok = u.get("completion_tokens") or res["n_chunks"]
            gen_time = lat - (res["ttft_s"] or 0)
            rec.update({
                "ok": True, "t_start": res["t_start"], "t_end": res["t_end"],
                "phase": "warmup" if res["t_start"] < t_warm_end else "measure",
                "prompt_tokens": u.get("prompt_tokens"), "output_tokens": out_tok,
                "output_tokens_source": "usage" if u.get("completion_tokens") else "chunk_count",
                "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                "ttft_s": res["ttft_s"], "ttft_content_s": res["ttft_content_s"], "latency_s": lat,
                "output_tok_per_s": (out_tok / gen_time) if gen_time > 0 and out_tok else None,
                "finish_reason": res["finish_reason"], "hit_context_limit": res["finish_reason"] == "length",
                "has_command": bool(CMD_RE.search(res["content"])),
                "content_chars": len(res["content"]), "reasoning_chars": len(res["reasoning"]),
            })
            if u.get("prompt_tokens"):
                cpt = max(2.0, min(6.0, prompt_chars / u["prompt_tokens"]))
            reply = re.sub(r"<think>[\s\S]*?</think>", "", res["content"]).strip() or "\t"
            turns.append({"role": "assistant", "content": reply})
            turns.append({"role": "user", "content": "SYSTEM: " + fake_state(sa["filler_tokens"], cpt)})
        except asyncio.CancelledError:
            # cut off after the drain period: record that this agent was still waiting (e.g. a runaway reply)
            now = time.time()
            rec.update({"ok": False, "in_flight_at_end": True, "t_start": t_req, "t_end": now, "elapsed_s": now - t_req,
                        "phase": "warmup" if t_req < t_warm_end else "measure"})
            out.write(json.dumps(rec) + "\n")
            out.flush()
            raise
        except Exception as e:  # noqa: BLE001
            now = time.time()
            rec.update({"ok": False, "t_start": now, "t_end": now, "phase": "warmup" if now < t_warm_end else "measure",
                        "error": str(e)[:300]})
            await asyncio.sleep(2)
        out.write(json.dumps(rec) + "\n")
        out.flush()
        await asyncio.sleep(sa["think_time_s"])


async def run_n(n: int, ctx: dict, warmup: int, measure: int) -> dict:
    run_dir = unique_dir(RAW / "stageA" / (f"{ctx['model_key']}_N{n}" + (f"_{ctx['label']}" if ctx["label"] else "")))
    try:  # the condition record (lms calls, hashes) is taken before the clock starts; it must never stop a run
        cond = conditions.stage_a_conditions(ctx["cfg"], ctx["model_key"], [ctx["tdir"] / t["file"] for t in ctx["templates"]],
                                             label=ctx["label"], bench_root=ROOT, lms_ps_json=lms_ps_json, lms_run=lms_run)
    except Exception as e:  # noqa: BLE001
        cond = {"conditions_error": f"{type(e).__name__}: {e}"}
    mon = SysMon(run_dir / "sys_stats.csv", ctx["cfg"]["sysmon_interval_s"])
    mon.start()
    t0 = time.time()
    t_warm_end, t_end = t0 + warmup, t0 + warmup + measure
    meta = {"stage": "A", "model": ctx["model_key"], "identifier": ctx["identifier"], "N": n, "warmup_s": warmup,
            "measure_s": measure, "t_start": t0, "t_measure_start": t_warm_end, "t_measure_end": t_end,
            "templates": [t["file"] for t in ctx["templates"]], "stage_a_config": ctx["cfg"]["stage_a"],
            "lmstudio": ctx["cfg"]["lmstudio"], "lms_ps": lms_ps(), "lmstudio_models": lmstudio_models(ctx["cfg"]["lmstudio"]["base_url"])}
    meta.update(cond)
    write_json(run_dir / "meta.json", meta)
    print(f"\n=== N={n}: warm-up {warmup}s + measure {measure}s -> {run_dir}")
    with open(run_dir / "requests.jsonl", "a") as out:
        tasks = [asyncio.create_task(agent_loop(i, n, ctx, out, t_warm_end, t_end)) for i in range(n)]
        # in-flight requests get drain_s to finish (only requests ending inside the window count anyway)
        done, pending = await asyncio.wait(tasks, timeout=warmup + measure + ctx["cfg"]["stage_a"].get("drain_s", 900))
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.wait(pending)
    mon.stop()
    meta["t_finished"] = time.time()
    write_json(run_dir / "meta.json", meta)

    rows = [json.loads(x) for x in open(run_dir / "requests.jsonl")]
    m = [r for r in rows if r.get("ok") and r["phase"] == "measure" and r["t_end"] <= t_end]
    lat = [r["latency_s"] for r in m]
    p50 = statistics.median(lat) if lat else float("nan")
    errors = sum(1 for r in rows if not r.get("ok") and not r.get("in_flight_at_end"))
    capped = sum(1 for r in rows if r.get("hit_context_limit"))
    cut = sum(1 for r in rows if r.get("in_flight_at_end"))
    print(f"    measured requests: {len(m)}  errors: {errors}  p50 latency: {p50:.1f}s  "
          f"decisions/agent/h: {len(m) / n / (measure / 3600):.0f}  hit 16k limit: {capped}  cut off at end: {cut}")
    return {"n": n, "p50": p50, "count": len(m), "calls_per_h": len(m) / (measure / 3600) if measure else float("nan")}


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--n", type=int, nargs="*", default=None)
    ap.add_argument("--warmup", type=int, default=None)
    ap.add_argument("--measure", type=int, default=None)
    ap.add_argument("--templates", default=None, help="dir of captured prompts (default stage_a/templates/<model>)")
    ap.add_argument("--label", default="", help="e.g. smoke; runs labelled smoke/capture are left out of the summary")
    a = ap.parse_args()
    cfg = load_config()
    sa = cfg["stage_a"]
    mcfg = cfg["models"][a.model]
    tdir = Path(a.templates) if a.templates else ROOT / "stage_a" / "templates" / a.model
    templates = load_templates(tdir)
    if not templates:
        print(f"✗ no templates in {tdir}. Capture real prompts first:\n"
              f"  python stage_b/run_stage_b.py --model {a.model} --k 1 --warmup 0 --measure 300 --capture-prompts 5 --label capture")
        return 1
    print(f"templates ({len(templates)}): " + ", ".join(f"{t['file']}[{t['prompt_tokens']} tok]" for t in templates))
    if on_ac_power() is False:
        print("! running on battery — plug in for real runs")
    caff = start_caffeinate()
    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=64, max_keepalive_connections=64)) as client:
        lm = cfg["lmstudio"]
        max_tokens_for = None
        if lm.get("enforce_context_limit"):
            def max_tokens_for(prompt_chars: int) -> int:
                return max(256, lm["context_length"] - math.ceil(prompt_chars / lm["prompt_chars_per_token_floor"]))
        ctx = {"cfg": cfg, "templates": templates, "tdir": tdir, "client": client, "model_key": a.model, "identifier": mcfg["identifier"],
               "max_tokens_for": max_tokens_for,
               "params": mcfg.get("params", {}), "label": a.label, "url": cfg["lmstudio"]["base_url"].rstrip("/") + "/chat/completions"}
        results = []
        ns = a.n or sa["n_values"]
        for j, n in enumerate(ns):
            results.append(await run_n(n, ctx, sa["warmup_s"] if a.warmup is None else a.warmup,
                                       sa["measure_s"] if a.measure is None else a.measure))
            base = results[0]
            # Serialized serving keeps total calls/h flat as N grows; batching raises it (each call gets slower,
            # which is expected — especially for MoE models — so per-call latency alone is not the signal).
            if base["n"] == 1 and n >= 3 and base["calls_per_h"] > 0:
                gain = results[-1]["calls_per_h"] / base["calls_per_h"]
                if gain < 1.25:
                    print(f"  ⚠ total calls/h at N={n} is only {gain:.2f}x N=1 — looks SERIALIZED. "
                          "Check `lms ps` PARALLEL column (lms load --parallel) before continuing.")
            if j < len(ns) - 1:
                await asyncio.sleep(sa["pause_between_n_s"])
    if caff:
        caff.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
