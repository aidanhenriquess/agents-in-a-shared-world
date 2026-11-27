import re, sys, glob, collections, json
root=sys.argv[1]
out={}
for model in ["qwen36","andy42"]:
    halluc=collections.Counter(); n_resp=0; n_with_pick=0; halluc_with_pick=collections.Counter(); halluc_no_pick=collections.Counter()
    n_no_pick=0
    cmd_counts=collections.Counter(); oak_plank=0; oak_plank_with=0
    startconv=[]; tell=collections.Counter()
    lines_all=[]
    for f in sorted(glob.glob(f"{root}/stageB/{model}_K*/mindcraft_console.log")):
        lines=open(f,errors='replace').read().split('\n')
        sel=[]; pending=None
        i=0
        while i<len(lines):
            l=lines[i]
            if l.startswith('selected examples:'):
                sel=[]
                j=i+1
                while j<len(lines) and lines[j].startswith('Example: '):
                    sel.append(lines[j][9:]); j+=1
                i=j; continue
            if l.startswith('Generated response:'):
                # collect response until 'full response' line
                j=i+1; buf=[l[len('Generated response:'):]]
                while j<len(lines) and ' full response to ' not in lines[j] and not lines[j].startswith('selected examples:'):
                    buf.append(lines[j]); j+=1
                resp='\n'.join(buf)
                n_resp+=1
                haspick=any('Get a wooden pickaxe' in s for s in sel)
                if haspick: n_with_pick+=1
                else: n_no_pick+=1
                cmds=re.findall(r'!(\w+)\(?', resp)
                for c in cmds: cmd_counts[c]+=1
                if 'oak_plank"' in resp or "oak_plank'" in resp:
                    oak_plank+=1; oak_plank_with+=haspick
                for c in set(cmds):
                    if c in ('collectBlock','craftItem'):
                        (halluc_with_pick if haspick else halluc_no_pick)[c]+=1
                if 'startConversation' in resp and len(startconv)<8: startconv.append(resp.strip()[:300])
                i=j; continue
            m=re.match(r'Agent hallucinated command: (!\w+)', l)
            if m: halluc[m.group(1)]+=1
            i+=1
    out[model]=dict(n_resp=n_resp,n_with_pickaxe_example=n_with_pick,n_without=n_no_pick,
        halluc=halluc.most_common(15), invalid_from_example_with=dict(halluc_with_pick), invalid_from_example_without=dict(halluc_no_pick),
        oak_plank=oak_plank, oak_plank_with_example=oak_plank_with, top_cmds=cmd_counts.most_common(30), startconv=startconv)
print(json.dumps(out,indent=1))
