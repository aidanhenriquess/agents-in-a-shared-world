import json, sys, collections, re
rows=[json.loads(l) for l in open(sys.argv[1])]
cats=sys.argv[2].split(',')
rows=[r for r in rows if r['category'] in cats]
OLD=json.load(open(sys.argv[3])); OLDP={c['name']:c['nparams'] for c in OLD}
out=[]
def P(s=''): out.append(s)
for model in ['qwen36','andy42']:
    R=[r for r in rows if r['model']==model]
    disc=[r for r in R if r['outcome']=='empty']
    turns=[r for r in R if r['outcome']!='empty']
    cmd=[r for r in turns if r['command']]
    P(f'### {model}: {len(set(r["run"] for r in R))} runs, {len(R)} decision events, {len(disc)} discarded (aborted/empty), {len(turns)} model turns, {len(cmd)} turns with a command ({100*len(cmd)/len(turns):.1f}%)')
    P()
    P('| command | calls | % of turns | ok | partial | fail | parse err | interrupted | killed (restart) | not run | success % of results | top errors |')
    P('|---|---|---|---|---|---|---|---|---|---|---|---|')
    by=collections.defaultdict(list)
    for r in cmd: by[r['command']].append(r)
    for c in sorted(by, key=lambda c:-len(by[c])):
        L=by[c]; oc=collections.Counter(r['outcome'] for r in L)
        res=oc['ok']+oc['partial']+oc['fail']+oc['parse_error']
        succ=f"{100*(oc['ok']+oc['partial'])/res:.0f}" if res else '-'
        errs=collections.Counter(r['err'] for r in L if r['outcome'] in ('fail','parse_error','partial'))
        top='; '.join(f'{k} {v}' for k,v in errs.most_common(3))
        name=c if c in OLDP else c+' (not in docs)'
        if oc['hallucinated']: P(f'| {name} | {len(L)} | {100*len(L)/len(turns):.1f} | - | - | - | - | - | - | - | - | does not exist |'); continue
        P(f"| {name} | {len(L)} | {100*len(L)/len(turns):.1f} | {oc['ok']} | {oc['partial']} | {oc['fail']} | {oc['parse_error']} | {oc['interrupted']} | {oc['killed']} | {oc['not_executed']+oc['no_result_end_of_run']} | {succ} | {top} |")
    P()
    hal=collections.Counter(r['command'] for r in cmd if r['outcome']=='hallucinated')
    P(f'Names not in the docs ({sum(hal.values())} calls, {100*sum(hal.values())/len(cmd):.1f}% of command turns): ' + ', '.join(f'{k} {v}' for k,v in hal.most_common()))
    P()
    ac=collections.Counter()
    for r in cmd:
        if r['outcome']=='parse_error': ac[(r['command'], r['err'], (r.get('raw_call') or '')[:60])]+=1
    P('Argument errors: ' + '; '.join(f'{k[0]} {k[1]} e.g. `{k[2]}` x{v}' for k,v in ac.most_common()))
    P()
    pu=[r for r in cmd if r.get('paren_unparsed')]
    P(f'Calls whose "(" args did not match the arg regex (parsed as 0 args): {len(pu)} ' + '; '.join(set((r['text'] or '')[-70:].replace('\n',' ') for r in pu[:6])))
    P()
print('\n'.join(out))
