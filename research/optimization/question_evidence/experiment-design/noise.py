"""Run-to-run and within-run noise of decisions/agent/hour (Stage B), to size an ablation matrix. Pure stdlib."""
import json, glob, os, statistics as st
R = "<BENCH>/results/raw/stageB"
for run in sorted(os.listdir(R)):
    if any(x in run for x in ('capture', 'smoke')): continue
    meta = json.load(open(f"{R}/{run}/run_meta.json")); k = meta['plan']['k']
    t0, t1 = meta['t_measure_start'], meta['t_measure_end']
    bins = [0]*6; per_agent = {}
    for f in glob.glob(f"{R}/{run}/mindcraft/agent_*.jsonl"):
        a = os.path.basename(f)[:-6]; per_agent[a] = 0
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            if r['event'] == 'decision' and not r.get('empty') and t0 <= r['t_wall'] <= t1:
                bins[min(int((r['t_wall']-t0)//300), 5)] += 1; per_agent[a] += 1
    rate = [b/k*12 for b in bins]  # per agent-hour in each 5-min bin
    half1 = sum(bins[:3])/k*4; half2 = sum(bins[3:])/k*4
    pa = [v*2 for v in per_agent.values()]
    print(f"{run:22s} K{k:<2} full {sum(bins)/k*2:6.1f}  halves {half1:6.1f}/{half2:6.1f}  5min-bins {[round(x) for x in rate]}  per-agent sd {st.pstdev(pa):5.1f} (n={len(pa)})")
