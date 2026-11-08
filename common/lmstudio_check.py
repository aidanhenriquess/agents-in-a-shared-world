"""Quick LM Studio sanity check (~1-2 min). Run it after loading a model, before any long benchmark.

  python common/lmstudio_check.py --model qwen36

Checks:
  1. Server reachable at base_url, and the model identifier from bench.config.json is listed.
  2. The embedding model Mindcraft uses is available (otherwise Mindcraft silently falls back to word overlap).
  3. Parallelism probe: 1 request alone vs N at once (default 4) with the same prompt. Serialized requests finish
     staggered (~1x, 2x, 3x ... the single latency) with no throughput gain -> fix `lms load --parallel` before Stage A.
     Batched requests finish together; each is slower than alone (normal, esp. for MoE models), but aggregate tok/s rises.
Writes a JSON record to results/raw/checks/.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchlib import RAW, load_config, lms_ps, lmstudio_models, now_stamp, write_json  # noqa: E402

PROMPT = ("You are a Minecraft player. Describe, in about 120 words, a sensible plan for your first day "
          "in a new survival world. Plain prose, no lists.")


async def one(client: httpx.AsyncClient, url: str, model: str, max_tokens: int) -> dict:
    t0 = time.time()
    r = await client.post(url, json={"model": model, "messages": [{"role": "user", "content": PROMPT}],
                                     "max_tokens": max_tokens, "temperature": 0.0, "stream": False}, timeout=600)
    dt = time.time() - t0
    r.raise_for_status()
    d = r.json()
    return {"latency_s": dt, "completion_tokens": (d.get("usage") or {}).get("completion_tokens"),
            "finish_reason": d["choices"][0].get("finish_reason")}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="model key in bench.config.json (e.g. qwen36, andy42)")
    ap.add_argument("--max-tokens", type=int, default=200)
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()

    cfg = load_config()
    base = cfg["lmstudio"]["base_url"].rstrip("/")
    mcfg = cfg["models"][a.model]
    ident = mcfg["identifier"]
    rec: dict = {"t": now_stamp(), "model_key": a.model, "identifier": ident, "base_url": base}
    ok = True

    snap = lmstudio_models(base)
    rec["lmstudio_models"] = snap
    rec["lms_ps"] = lms_ps()
    ids = [m.get("id") for m in (snap.get("openai_models") or {}).get("data", [])] if isinstance(snap.get("openai_models"), dict) else []
    print(f"[1] server {base}: {'reachable' if ids else 'NOT reachable or no models listed'}")
    if ident not in ids:
        ok = False
        print(f"    ✗ identifier '{ident}' not listed. Load it with: lms load <model> --identifier {ident} --context-length {cfg['lmstudio']['context_length']}")
    else:
        print(f"    ✓ '{ident}' listed")
    emb = cfg["lmstudio"]["embedding_model"]
    if emb not in ids:
        print(f"    ! embedding model '{emb}' not listed (Mindcraft will fall back to word-overlap example selection). Load it or accept the fallback.")
    else:
        print(f"    ✓ embedding model '{emb}' listed")
    if rec["lms_ps"]:
        print("    lms ps:\n" + "\n".join("      " + ln for ln in rec["lms_ps"].strip().splitlines()))

    url = f"{base}/chat/completions"
    async with httpx.AsyncClient() as client:
        print("[2] warm-up request…")
        try:
            await one(client, url, ident, 16)
        except Exception as e:  # noqa: BLE001
            print(f"    ✗ request failed: {e}")
            rec["error"] = str(e)
            write_json(RAW / "checks" / f"lmstudio_check_{a.model}_{rec['t']}.json", rec)
            return 1
        single = await one(client, url, ident, a.max_tokens)
        print(f"    single: {single['latency_s']:.1f}s for {single['completion_tokens']} tokens")
        t0 = time.time()
        res = await asyncio.gather(*[one(client, url, ident, a.max_tokens) for _ in range(a.parallel)])
        wall = time.time() - t0
    n = a.parallel
    s_lat = max(single["latency_s"], 1e-6)
    ratio = wall / s_lat
    lats = sorted(r["latency_s"] for r in res)
    # Serialized requests finish staggered (~1x, 2x, 3x ... single); batched requests finish together.
    spread_ratio = (lats[-1] - lats[0]) / s_lat
    s_tps = (single["completion_tokens"] or 0) / s_lat
    agg_tps = sum(r["completion_tokens"] or 0 for r in res) / max(wall, 1e-6)
    gain = agg_tps / max(s_tps, 1e-6)
    rec.update({"single": single, "parallel_n": n, "parallel_results": res, "parallel_wall_s": wall,
                "wall_ratio_vs_single": ratio, "finish_spread_vs_single": spread_ratio,
                "single_tok_s": s_tps, "aggregate_tok_s": agg_tps, "throughput_gain": gain})
    print(f"[3] {n} concurrent: wall {wall:.1f}s (= {ratio:.2f}x single); finish times {lats[0]:.1f}-{lats[-1]:.1f}s "
          f"(spread {spread_ratio:.2f}x single); output {s_tps:.0f} -> {agg_tps:.0f} tok/s aggregate (x{gain:.2f})")
    if spread_ratio > 0.5 * (n - 1) or gain < 1.15:
        ok = False
        verdict = ("SERIALIZED: requests finish one after another / no throughput gain. "
                   "Check `lms ps` PARALLEL column (lms load --parallel) and engine version.")
    else:
        verdict = (f"PARALLEL: the {n} requests ran together (batched). Per-request speed drops under load, which is "
                   f"expected; aggregate throughput is x{gain:.2f} of a single request.")
    rec["verdict"] = verdict
    print(f"    {verdict}")
    out = RAW / "checks" / f"lmstudio_check_{a.model}_{rec['t']}.json"
    write_json(out, rec)
    print(f"saved {out}")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
