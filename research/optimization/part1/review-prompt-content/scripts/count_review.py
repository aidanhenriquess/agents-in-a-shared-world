"""Token counts (token_tools/tok.py, real tokenizer and chat templates) of flag-on renders: the builder's 'before'
renders (REPO before the prompt-content build, command-defaults' optional params already in) against the reviewer's
renders of today's REPO.  usage: python count_review.py <beforeDir> <nowDir>"""
import json, sys, statistics
sys.path.insert(0, '<BENCH>/research/optimization/token_tools')
import tok
bd, nd = sys.argv[1:3]
print('| model | tree | conversing template | command docs (compact) | examples shown (median) | full call (median) | full call (max) | prefix before the goal line (median) |')
print('|---|---|---|---|---|---|---|---|')
for model in ['qwen36', 'andy42']:
    for name, f in [('before', f'{bd}/before_on_{model}.json'), ('now (review)', f'{nd}/now_on_{model}.json')]:
        v = json.load(open(f))
        res = v['results']
        full = [tok.count_chat(x['messages'], model) for x in res.values()]
        ex = [tok.count(x['examples_text']) for x in res.values()]
        pre = [tok.count(x['system'][:x['system'].find('YOUR CURRENT ASSIGNED GOAL')]) for x in res.values()]
        print(f"| {model} | {name} | {tok.count(v['template'])} | {tok.count(v['command_docs'])} | {round(statistics.median(ex))} | {round(statistics.median(full))} | {max(full)} | {round(statistics.median(pre))} |")
