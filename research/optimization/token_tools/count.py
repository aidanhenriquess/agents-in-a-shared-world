"""usage: python count.py <render_off.json> <render_on.json> [out.json]
Token breakdown of rendered prompts (render.mjs output) with the real tokenizer. Section tokens are attributed by
prefix differences (tokens(system[:end]) - tokens(system[:start])), so they sum exactly to the system prompt."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tok import count, count_chat
# when each part changes: static = same for every agent and call; agent = per agent, fixed; summary = changes at each
# memory summarization (~every 5 turns); call = can change every call
KIND = {'COMMAND_DOCS': 'static', 'SELF_PROMPT': 'agent', 'MEMORY': 'summary', 'STATS': 'call', 'INVENTORY': 'call',
        'EXAMPLES': 'call', 'intro': 'static', 'name_line': 'agent', 'persona': 'agent', 'memory_label': 'agent',
        'convo_begin': 'static', 'gap': 'call'}
def segments(r):
    s = r['system']; top = sorted([x for x in r['sections'] if not x.get('sub')], key=lambda x: x['start'])
    segs = []; pos = 0
    for x in top:
        if x['start'] > pos: segs.append(('gap', pos, x['start']))
        segs.append((x['name'], x['start'], x['end'])); pos = x['end']
    if pos < len(s): segs.append(('gap', pos, len(s)))
    named = []
    for name, a, b in segs:
        if name == 'gap':
            t = s[a:b]
            if t.startswith('You are an AI Minecraft bot'): name = 'intro'
            elif 'Your name is' in t and len(t) < 40: name = 'name_line'
            elif "Summarized memory:'" in t and 'friendly' in t: name = 'persona'
            elif t.strip() in ("Summarized memory:''", "Summarized memory:'"): name = 'memory_label'
            elif "Summarized memory:'" in t: name = 'memory_label'
            elif 'Conversation Begin' in t: name = 'convo_begin'
            elif t.strip() in ("'", ''): name = 'memory_label'
        named.append((name, a, b))
    return named
def prefix_tokens(s, cuts):
    return {c: count(s[:c]) for c in sorted(set(cuts))}
def analyse(r):
    model = r['model']; s = r['system']
    segs = segments(r)
    subs = [x for x in r['sections'] if x.get('sub')]
    cuts = [0, len(s)] + [a for _, a, _ in segs] + [b for _, _, b in segs] + [x['start'] for x in subs] + [x['end'] for x in subs]
    P = prefix_tokens(s, cuts)
    total = count_chat(r['messages'], model)
    sys_only = count_chat([r['messages'][0], {'role': 'user', 'content': '_'}], model) - count('<|im_start|>user\n_<|im_end|>\n')
    tmpl = sys_only - P[len(s)]
    hist = total - sys_only
    rows = [{'section': n, 'tokens': P[b] - P[a], 'kind': KIND.get(n, 'call')} for n, a, b in segs]
    rows.append({'section': 'chat_template+gen_prompt', 'tokens': tmpl, 'kind': 'static'})
    rows.append({'section': 'HISTORY(messages)', 'tokens': hist, 'kind': 'call', 'n_messages': len(r['messages']) - 1})
    sub = [{'section': x['name'], 'tokens': P[x['end']] - P[x['start']]} for x in subs]
    # cacheable prefix: tokens before the first part that changes per call or per summary
    first_var = min(a for n, a, b in segs if KIND.get(n, 'call') in ('call', 'summary'))
    first_call = min(a for n, a, b in segs if KIND.get(n, 'call') == 'call')
    return {'model': model, 'scenario': r['scenario'], 'total': total, 'system': P[len(s)], 'history': hist,
            'rows': rows, 'sub': sub, 'n_commands': r['n_commands'],
            'stable_prefix_tokens': P[first_var], 'stable_until_stats': P[first_call],
            'mem_prompt': count_chat(r['mem_messages'], model), 'br_prompt': count_chat(r['br_messages'], model),
            'coding_prompt': count_chat(r['coding_messages'], model) if not r['coding_messages'][0]['content'].startswith('ERROR') else None}
def main():
    off, on = (json.load(open(p)) for p in sys.argv[1:3])
    res = {'off': [analyse(r) for r in off['results']], 'on': [analyse(r) for r in on['results']]}
    for flag in ('off', 'on'):
        for a in res[flag]:
            print(f"[{flag}] {a['scenario']:28s} total={a['total']:5d} system={a['system']:5d} history={a['history']:4d} "
                  f"stable_prefix={a['stable_prefix_tokens']:5d} until_stats={a['stable_until_stats']:5d} mem={a['mem_prompt']} br={a['br_prompt']} coding={a['coding_prompt']} cmds={a['n_commands']}")
    if len(sys.argv) > 3: json.dump(res, open(sys.argv[3], 'w'), indent=1)
if __name__ == '__main__': main()
