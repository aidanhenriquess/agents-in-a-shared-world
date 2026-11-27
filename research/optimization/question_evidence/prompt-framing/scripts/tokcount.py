import json, sys, os
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
from tok import count
def stringify(turns):
    res=''
    for t in turns:
        if t['role']=='assistant': res+=f"\nYour output:\n{t['content']}"
        elif t['role']=='system': res+=f"\nSystem output: {t['content']}"
        else: res+=f"\nUser input: {t['content']}"
    return res.strip()
def example_block(exs):
    msg='Examples of how to respond:\n'
    for i,e in enumerate(exs): msg+=f"Example {i+1}:\n{stringify(e)}\n\n"
    return msg
if __name__=='__main__':
    p=sys.argv[1]
    d=json.load(open(p))
    exs=d['conversation_examples'] if isinstance(d,dict) else d
    toks=[count(stringify(e)) for e in exs]
    print('n',len(exs),'total tokens (stringified)',sum(toks),'mean',round(sum(toks)/len(toks),1),'min',min(toks),'max',max(toks))
    for e,t in zip(exs,toks): print(t, e[0]['content'][:80].replace('\n',' '))
