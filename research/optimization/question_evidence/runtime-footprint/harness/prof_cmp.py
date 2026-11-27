import json,sys
from collections import defaultdict
sys.path.insert(0,'.')
from prof_analyze import pkg_of
def comp(files):
    agg=defaultdict(float); dur=0
    for f in files:
        p=json.load(open(f)); nodes={n['id']:n for n in p['nodes']}; parent={}
        for n in p['nodes']:
            for c in n.get('children',[]): parent[c]=n['id']
        dur+=(p['endTime']-p['startTime'])/1e6
        cnt=defaultdict(float)
        for s,dt in zip(p['samples'],p['timeDeltas']): cnt[s]+=dt/1000
        for nid,ms in cnt.items():
            nm=nodes[nid]['callFrame']['functionName']
            if nm=='(idle)': continue
            # classify by any frame on stack
            stack=[]; cur=nid
            while cur is not None: stack.append(nodes[cur]['callFrame']); cur=parent.get(cur)
            names=[(c.get('functionName'),c.get('url','')) for c in stack]
            def has(fn,urlpart=''): return any(a==fn and urlpart in b for a,b in names)
            if nm in ('(program)','(garbage collector)'): k=nm
            elif has('shouldPlaceTorch'): k='torch check (modes)'
            elif has('update','modes.js'): k='other modes'
            elif has('monitorMovement'): k='pathfinder (A*)'
            elif has('doPhysics'): k='physics tick'
            elif any('footprint.js' in b for a,b in names): k='instrumentation'
            elif any('protodef' in b or 'minecraft-protocol' in b or 'readable-stream' in b for a,b in names): k='protocol/socket'
            elif any('mineflayer/lib/plugins/entities' in b for a,b in names): k='entity packets'
            else: k='other'
            agg[k]+=ms
    return agg,dur
for label,files in [('base idle',sys.argv[1].split(',')),('opt idle',sys.argv[2].split(',')),('ext idle',sys.argv[3].split(','))]:
    agg,dur=comp(files); tot=sum(agg.values())
    print(f"{label}: busy {tot/dur/10:.2f}% of a core per agent (profile secs {dur:.0f})")
    for k,v in sorted(agg.items(),key=lambda x:-x[1]): print(f"   {k:22s} {v/dur/10:6.3f}%  ({v/tot*100:4.1f}% of busy)")
