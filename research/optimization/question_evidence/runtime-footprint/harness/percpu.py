import csv,sys,json,statistics as st
from collections import defaultdict
for run in sys.argv[1:]:
    meta=json.load(open(run+'/meta.json')); t0,t1=meta['t_measure_start'],meta['t_measure_end']
    rows=defaultdict(list)
    for r in csv.DictReader(open(run+'/proc.csv')):
        if r['role']=='agent': rows[(r['name'],r['pid'])].append((float(r['t']),float(r['cpu_s'])))
    rates=[]; restarted=set(n for (n,p) in rows if sum(1 for (m,q) in rows if m==n)>1)
    for (n,pid),v in rows.items():
        if n in restarted: continue
        w=[x for x in v if t0<=x[0]<=t1]
        if len(w)<2: continue
        rates.append((w[-1][1]-w[0][1])/(w[-1][0]-w[0][0])*100)
    print(f"{run.split('/')[-1]:18s} agents_no_restart {len(rates):2d} median_cpu% {st.median(rates):.2f} mean {st.mean(rates):.2f} min {min(rates):.2f} max {max(rates):.2f}")
