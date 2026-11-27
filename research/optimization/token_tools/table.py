"""usage: python table.py <counts.json> [scenario-suffix, default full_median:typical]  -> markdown tables"""
import json, sys
res = json.load(open(sys.argv[1])); suf = sys.argv[2] if len(sys.argv) > 2 else 'full_median:typical'
for model in ('qwen36', 'andy42'):
    a = {f: next(x for x in res[f] if x['scenario'] == f'{model}:{suf}') for f in ('off', 'on')}
    print(f"\n### {model} {suf}: total off {a['off']['total']} / on {a['on']['total']} tokens")
    print('| section (prompt order) | changes | tokens off | % off | tokens on | % on |\n|---|---|---|---|---|---|')
    for ro, rn in zip(a['off']['rows'], a['on']['rows']):
        assert ro['section'] == rn['section']
        print(f"| {ro['section']} | {ro['kind']} | {ro['tokens']} | {100*ro['tokens']/a['off']['total']:.1f} | {rn['tokens']} | {100*rn['tokens']/a['on']['total']:.1f} |")
    for f in ('off', 'on'):
        sub = {x['section']: x['tokens'] for x in a[f]['sub'] if not x['section'].startswith('DOC!')}
        print(f"{f} sub:", sub)
on = next(x for x in res['on'] if x['scenario'] == f'qwen36:{suf}')
off = next(x for x in res['off'] if x['scenario'] == f'qwen36:{suf}')
offd = {x['section']: x['tokens'] for x in off['sub'] if x['section'].startswith('DOC!')}
docs = sorted([x for x in on['sub'] if x['section'].startswith('DOC!')], key=lambda x: -x['tokens'])
print('\nper-command doc tokens (flag on), largest first; * = also in flag-off set (off tokens)')
print(', '.join(f"{d['section'][3:]} {d['tokens']}" + (f"*({offd[d['section']]})" if d['section'] in offd else '') for d in docs))
print('sum on', sum(d['tokens'] for d in docs), 'sum off', sum(offd.values()), 'n on', len(docs), 'n off', len(offd))
