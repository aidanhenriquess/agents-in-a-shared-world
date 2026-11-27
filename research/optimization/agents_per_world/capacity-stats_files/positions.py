import re,os,json,glob,math,gzip,struct,statistics as st,sys,itertools,collections
BASE=sys.argv[1]
login=re.compile(r'^(\d+\.\d+) .*?(agent_\d+)\[/[^\]]*\] logged in with entity id \d+ at \(\[(\w+)\](-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\)')
c1=re.compile(r'x:\s*(-?\d+\.?\d*),\s*y:\s*(-?\d+\.?\d*),\s*z:\s*(-?\d+\.?\d*)')
c2=re.compile(r'at \((-?\d+), (-?\d+), (-?\d+)\)')
# minimal NBT reader
def rd_nbt(b):
    i=[0]
    def u(fmt):
        v=struct.unpack_from('>'+fmt,b,i[0]); i[0]+=struct.calcsize('>'+fmt); return v[0]
    def s():
        n=u('H'); v=b[i[0]:i[0]+n].decode('utf8','replace'); i[0]+=n; return v
    def pay(t):
        if t==1: return u('b')
        if t==2: return u('h')
        if t==3: return u('i')
        if t==4: return u('q')
        if t==5: return u('f')
        if t==6: return u('d')
        if t==7: n=u('i'); v=b[i[0]:i[0]+n]; i[0]+=n; return v
        if t==8: return s()
        if t==9:
            et=u('b'); n=u('i'); return [pay(et) for _ in range(n)]
        if t==10:
            d={}
            while True:
                tt=u('b')
                if tt==0: return d
                name=s(); d[name]=pay(tt)
        if t==11: n=u('i'); return [u('i') for _ in range(n)]
        if t==12: n=u('i'); return [u('q') for _ in range(n)]
        raise ValueError(t)
    t=u('b'); s(); return pay(t)
out={}
for run in sorted(os.listdir(BASE)):
    R=os.path.join(BASE,run)
    if not os.path.exists(f'{R}/run_meta.json') or 'capture' in run or 'smoke' in run: continue
    k=json.load(open(f'{R}/run_meta.json'))['plan']['k']
    if k<3: continue
    S=collections.defaultdict(list)
    for l in open(f'{R}/server_console.log',errors='ignore'):
        m=login.match(l)
        if m:
            t,a,w,x,y,z=m.groups(); S[a].append((float(t),float(x),float(y),float(z),'login'))
    for f in glob.glob(f'{R}/mindcraft/*.jsonl'):
        for l in open(f):
            try:d=json.loads(l)
            except: continue
            txt=d.get('result') or d.get('output') or d.get('message') or ''
            if not isinstance(txt,str): continue
            m=c1.search(txt) or c2.search(txt)
            if m and d.get('event') in ('command_result','action_end'):
                S[d['agent']].append((d['t_wall'],float(m.group(1)),float(m.group(2)),float(m.group(3)),'cmd'))
    tend=max(s[0] for v in S.values() for s in v)
    # final playerdata: map uuid->name via usercache? use offline uuid; instead read names from bukkit lastKnownName
    pd=glob.glob(f'{R}/world_final/world/playerdata/*.dat')
    fin={}
    for p in pd:
        try:
            n=rd_nbt(gzip.decompress(open(p,'rb').read()))
            name=n.get('bukkit',{}).get('lastKnownName') or n.get('Paper',{}).get('lastKnownName')
            pos=n.get('Pos')
            if name and pos: fin[name]=pos
        except Exception as e: pass
    for a,pos in fin.items(): S[a].append((tend+1,pos[0],pos[1],pos[2],'final'))
    for a in S: S[a].sort()
    # snapshot distances: at each sample time of agent a, other agents' last sample within 300s
    dists=[]
    agents=sorted(S)
    for a in agents:
        for (t,x,y,z,src) in S[a]:
            for b in agents:
                if b<=a: continue
                prev=[s for s in S[b] if s[0]<=t+5 and s[0]>=t-300]
                if not prev: continue
                s=prev[-1]
                dists.append(math.hypot(x-s[1],z-s[3]))
    fd=[math.hypot(p[0]-q[0],p[2]-q[2]) for (a,p),(b,q) in itertools.combinations(fin.items(),2)]
    def frac(ds,r): return round(sum(d<=r for d in ds)/len(ds),2) if ds else None
    out[run]=dict(k=k,n_samples=sum(len(v) for v in S.values()),n_pairs=len(dists),med=round(st.median(dists),1) if dists else None,
        f16=frac(dists,16),f32=frac(dists,32),f64=frac(dists,64),final_n=len(fin),final_med=round(st.median(fd),1) if fd else None,final_f16=frac(fd,16),final_f32=frac(fd,32),final_max=round(max(fd),1) if fd else None)
    print(run,out[run])
json.dump(out,open(sys.argv[2],'w'),indent=1)
