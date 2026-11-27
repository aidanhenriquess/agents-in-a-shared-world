import json, sys, glob, collections
sys.path.insert(0, sys.argv[2])
from tokcount import stringify, example_block
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
from tok import count
exs=json.load(open(sys.argv[1]))['conversation_examples']
first={e[0]['content']:e for e in exs}
root="<BENCH>/results/raw/stageB"
for model in ['qwen36','andy42']:
    tot=[]; pairs=collections.Counter()
    for f in glob.glob(f"{root}/{model}_K*/mindcraft_console.log"):
        lines=open(f,errors='replace').read().split('\n')
        for i,l in enumerate(lines):
            if l.startswith('selected examples:'):
                sel=[]
                j=i+1
                while j<len(lines) and lines[j].startswith('Example: '):
                    sel.append(lines[j][9:]); j+=1
                ex=[first.get(s) for s in sel]
                if all(ex) and ex:
                    tot.append(count(example_block(ex)))
                    pairs[tuple(s[:30] for s in sel)]+=1
    tot.sort()
    print(model,'prompts',len(tot),'mean example-block tokens',round(sum(tot)/len(tot),1),'median',tot[len(tot)//2],'p90',tot[int(len(tot)*.9)])
    for k,v in pairs.most_common(5): print('  ',v,k)
