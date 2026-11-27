import csv,sys,statistics as st
from collections import defaultdict
for run in sys.argv[1:]:
    rows=defaultdict(list)
    for r in csv.DictReader(open(f"{run}/proc.csv")):
        if r['role']=='agent': rows[r['pid']].append((float(r['t']),float(r['cpu_s']),int(r['rss_b'])))
    t_first=min(v[0][0] for v in rows.values())
    s15=[];s30=[];r30=[]
    for pid,v in rows.items():
        if v[0][0] < t_first+3: born_late=False
        else: born_late=True
        t0=v[0][0]
        a=[x for x in v if x[0]-t0<=16]; b=[x for x in v if x[0]-t0<=31]
        if len(b)>=6:
            s15.append(a[-1][1]); s30.append(b[-1][1]); r30.append(b[-1][2]/2**20)
    print(run.split('/')[-1], 'procs',len(rows),'cpu_s@~15s med',round(st.median(s15),2),'cpu_s@~30s med',round(st.median(s30),2),'rss@30s med',round(st.median(r30)))
