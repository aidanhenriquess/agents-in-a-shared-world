import json,sys,re
from collections import defaultdict
sys.path.insert(0, sys.path[0])
from prof_analyze import pkg_of
SKIP={'node-core','(native/builtin)','other',None}
def chain(nodes,parent,nid):
    out=[]
    while nid is not None:
        out.append(nodes[nid]); nid=parent.get(nid)
    return out[::-1]  # root..leaf
entry=defaultdict(float); entry2=defaultdict(float); total=0
for f in sys.argv[1:]:
    p=json.load(open(f)); nodes={n['id']:n for n in p['nodes']}; parent={}
    for n in p['nodes']:
        for c in n.get('children',[]): parent[c]=n['id']
    cnt=defaultdict(float)
    for s,dt in zip(p['samples'],p['timeDeltas']): cnt[s]+=dt/1000
    for nid,ms in cnt.items():
        nm=nodes[nid]['callFrame']['functionName']
        if nm in ('(idle)',): continue
        total+=ms
        if nm in ('(program)','(garbage collector)'): entry[nm]+=ms; continue
        ch=chain(nodes,parent,nid)
        frames=[]
        for n in ch:
            cf=n['callFrame']; po=pkg_of(cf.get('url',''))
            if po and po[0] not in SKIP:
                frames.append((po[0], po[1].split('/')[-1], cf.get('functionName') or '(anon)', cf.get('lineNumber')))
        if not frames: entry[('core-only',)]+=ms; continue
        entry[frames[0]]+=ms
        # second level: first mindcraft frame or first two frames
        entry2[tuple(frames[:3])]+=ms
print('total busy ms',round(total))
for k,v in sorted(entry.items(),key=lambda x:-x[1])[:22]: print(f'{v/total*100:6.1f}%',k)
print('--- top 3-frame entry chains')
for k,v in sorted(entry2.items(),key=lambda x:-x[1])[:22]: print(f'{v/total*100:6.1f}%',' > '.join(f'{a}:{b}:{c}' for a,b,c,d in k))
