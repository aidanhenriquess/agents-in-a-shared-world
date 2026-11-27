"""Token counts (real Qwen3.6/Andy-4.2 tokenizer and chat templates, research/optimization/token_tools/tok.py) of the
flag-on prompts rendered by render_full.mjs: before (snapshot before this build), mine (snapshot + this build's files
only) and now (the shared repo with every agent's work so far).  usage: python count_tokens.py <rendersDir>"""
import json, sys, itertools, statistics
sys.path.insert(0, '<BENCH>/research/optimization/token_tools')
import tok

d = sys.argv[1]
BENCH = '<BENCH>'
REPO = BENCH + '/mindcraft-ce'
SNAP = '<SCRATCH>/part1_prompt/snap_before'


def stringify(turns):
    out = ''
    for t in turns:
        if t['role'] == 'assistant':
            out += f"\nYour output:\n{t['content']}"
        elif t['role'] == 'system':
            out += f"\nSystem output: {t['content']}"
        else:
            out += f"\nUser input: {t['content']}"
    return out.strip()


def pair_block(a, b):
    return 'Examples of how to respond:\n' + f'Example 1:\n{stringify(a)}\n\n' + f'Example 2:\n{stringify(b)}\n\n'


def pool_stats(examples):
    blocks = [tok.count(pair_block(a, b)) for a, b in itertools.permutations(examples, 2)]
    return {'n': len(examples), 'pool_tokens': sum(tok.count(stringify(e)) for e in examples),
            'pair_mean': round(statistics.mean(blocks)), 'pair_min': min(blocks), 'pair_max': max(blocks)}


def prefix(system):
    k = system.find('YOUR CURRENT ASSIGNED GOAL')
    return system[:k]


rows = []
for model in ['qwen36', 'andy42']:
    r = {k: json.load(open(f'{d}/{k}_on_{model}.json')) for k in ['before', 'mine', 'now']}
    for k, v in r.items():
        res = v['results']
        full = {sid: tok.count_chat(x['messages'], model) for sid, x in res.items()}
        sysonly = {sid: tok.count(x['system']) for sid, x in res.items()}
        ex = {sid: tok.count(x['examples_text']) for sid, x in res.items()}
        tpl = v['template']
        rows.append({'model': model, 'tree': k, 'template_tokens': tok.count(tpl), 'docs_tokens': tok.count(v['command_docs']),
                     'examples_selected': ex, 'full_chat': full, 'system_only': sysonly,
                     'prefix_tokens': {sid: tok.count(prefix(x['system'])) for sid, x in res.items()}})
old_examples = json.load(open(SNAP + '/profiles/defaults/_default.json'))['conversation_examples']
new_examples = json.load(open(REPO + '/profiles/defaults/extended/conversation_examples_balanced.json'))['conversation_examples']
draft = json.load(open(BENCH + '/research/optimization/question_evidence/prompt-framing/conversation_examples_balanced.json'))['conversation_examples']
pools = {'old (_default.json, 29)': pool_stats(old_examples), 'draft (question_evidence)': pool_stats(draft),
         'built (result lines corrected)': pool_stats(new_examples)}
json.dump({'rows': rows, 'pools': pools}, open(f'{d}/token_counts.json', 'w'), indent=1)

print('| model | tree | conversing template | command docs | examples shown (median) | system prompt (median) | full call (median) | full call (max) | static prefix (qwen36) |')
print('|---|---|---|---|---|---|---|---|---|')
for x in rows:
    med = lambda m: round(statistics.median(m.values()))
    print(f"| {x['model']} | {x['tree']} | {x['template_tokens']} | {x['docs_tokens']} | {med(x['examples_selected'])} | {med(x['system_only'])} | {med(x['full_chat'])} | {max(x['full_chat'].values())} | {med(x['prefix_tokens'])} |")
print()
print('| example pool | examples | pool tokens | 2-example block mean | min | max |')
print('|---|---|---|---|---|---|')
for k, p in pools.items():
    print(f"| {k} | {p['n']} | {p['pool_tokens']} | {p['pair_mean']} | {p['pair_min']} | {p['pair_max']} |")
print()
for x in rows:
    print(x['model'], x['tree'], 'per scenario full:', x['full_chat'])
