"""Claude Haiku 5.5 cost / call-rate projection for the Mindcraft bench, from Stage B logs + documented prices.
Prices (platform.claude.com/docs/en/about-claude/pricing, fetched 2026-11-23; prompts <= 100k tokens):
input $0.10/MTok, 5-min cache write $0.125, cache read $0.01, output $0.50 (thinking is billed as output)."""
import json, glob, os, statistics as st
R = "<BENCH>/results/raw/stageB"
P_IN, P_W5, P_RD, P_OUT = 0.10e-6, 0.125e-6, 0.01e-6, 0.50e-6

# 1) wall time per conversation call that is NOT model time: command-action seconds per conversation call
#    (action_end of 'action:*' labels) + the self-prompter's 2 s cooldown after each command. Memory summaries are
#    sometimes awaited before the next prompt (agent.js:358) and sometimes not (agent.js:386/422/427): counted at 50%.
rows = []
for run in ('qwen36_K1', 'andy42_K1', 'qwen36_K3', 'qwen36_K3_rep2', 'andy42_K3', 'andy42_K3_rep2'):
    meta = json.load(open(f"{R}/{run}/run_meta.json")); k = meta['plan']['k']; t0, t1 = meta['t_measure_start'], meta['t_measure_end']
    conv = mem = 0; conv_lat = mem_lat = 0.0; act = 0.0
    for f in glob.glob(f"{R}/{run}/mindcraft/agent_*.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if not (t0 <= r['t_wall'] <= t1): continue
            if r['event'] == 'action_end' and str(r.get('label', '')).startswith('action:'): act += r.get('duration_s') or 0
            if r['event'] != 'llm_call': continue
            if r.get('purpose') == 'conversation': conv += 1; conv_lat += r.get('latency_s') or 0
            elif r.get('purpose') == 'memory_summary': mem += 1; mem_lat += r.get('latency_s') or 0
    non_llm = act / conv + 2.0
    rows.append((run, conv, mem, round(non_llm, 1), round(mem / conv, 2)))
    print(f"{run:16s} conv calls {conv:4d}  mem calls {mem:3d}  non-model seconds per conv call {non_llm:5.1f}  mem/conv {mem/conv:.2f}")
non_llm = [r[3] for r in rows]; mem_ratio = st.median([r[4] for r in rows])
print(f"non-model s/call: min {min(non_llm)} median {st.median(non_llm)} max {max(non_llm)}; mem/conv median {mem_ratio}")

# 2) projection
def project(non_model_s, lat_conv, lat_mem, mem_ratio):
    return 3600 / (non_model_s + lat_conv + 0.5 * mem_ratio * lat_mem)

# prompt variants, Qwen-tokenizer tokens (median prompts, research/optimization tokens work): total, stable prefix
VARIANTS = {"old commands (flag off)": (3347, 2174), "Tier 1, compact layout (~2.8k docs)": (4200, 2400),
            "Tier 1, full layout": (7622, 6449)}
SCEN = {  # name: (tokenizer factor vs Qwen, conv output tokens incl. thinking, mem output, Haiku latency conv s, mem s, non-model s)
    "low":     (1.0, 300, 500, 6.0, 8.0, max(non_llm)),
    "central": (1.2, 600, 900, 4.0, 5.0, st.median(non_llm)),
    "high":    (1.35, 1000, 1500, 2.5, 3.0, min(non_llm)),
}
MEM_IN = 360
print()
for vname, (tot, stable) in VARIANTS.items():
    for sname, (f, out_c, out_m, lc, lm, nm) in SCEN.items():
        calls = project(nm, lc, lm, mem_ratio); memc = calls * mem_ratio
        tin, tst = tot * f, stable * f
        c_nocache = calls * (tin * P_IN + out_c * P_OUT) + memc * (MEM_IN * f * P_IN + out_m * P_OUT)
        # cached: stable prefix read each call; one 5-min write of the prefix per 5 calls (memory changes ~every 5 turns)
        c_cache = calls * ((tin - tst) * P_IN + tst * P_RD + (tst * (P_W5 - P_RD)) / 5 + out_c * P_OUT) + memc * (MEM_IN * f * P_IN + out_m * P_OUT)
        out_share = calls * out_c * P_OUT / c_cache
        print(f"{vname:38s} {sname:8s} conv calls/agent-h {calls:5.0f} (+{memc:4.0f} mem) | $/agent-h no cache {c_nocache:5.3f} cached {c_cache:5.3f} "
              f"| 10 agents x 4 h: ${40*c_nocache:6.2f} / ${40*c_cache:6.2f} | output share {out_share:.0%} "
              f"| RPM(10 agents) {10*(calls+memc)/60:4.0f} ITPM uncached {10*calls*(tin-tst)/60/1000:5.0f}k OTPM {10*(calls*out_c+memc*out_m)/60/1000:4.0f}k")
