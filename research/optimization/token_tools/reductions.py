"""usage: python reductions.py <render_off.json> <render_on.json> [scenario-suffix]
Simulates candidate prompt reductions on the rendered prompts and counts tokens saved per call (real tokenizer).
Text rewrites here are size simulations only (truncation / reformatting), not proposed wording."""
import json, sys, os, re, glob, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tok import count
off, on = (json.load(open(p)) for p in sys.argv[1:3]); suf = sys.argv[3] if len(sys.argv) > 3 else 'full_median:typical'
R = lambda d, m: next(r for r in d['results'] if r['scenario'] == f'{m}:{suf}')
def sec(r, name):
    x = next(x for x in r['sections'] if x['name'] == name); return r['system'][x['start']:x['end']]
def docs_of(r):
    return {x['name'][3:]: r['system'][x['start']:x['end']] for x in r['sections'] if x.get('doc')}
def header_of(r): return sec(r, 'DOCS.header')
out = {}
for flag, d in (('off', off), ('on', on)):
    r = R(d, 'qwen36'); docs = docs_of(r); full = sec(r, 'COMMAND_DOCS'); T0 = count(full)
    res = {'docs_tokens': T0, 'n': len(docs)}
    # 1) description cap at 220 chars (size simulation: truncate description, keep params)
    def parts(t):
        name, rest = t.split(':', 1); desc, _, params = rest.partition('\nParams:\n')
        return name, desc.strip(), params
    capped = header_of(r) + ''.join(f"{n}: {ds[:220]}" + (f"\nParams:\n{p}" if p else '\n') for n, ds, p in map(parts, docs.values()))
    long_desc = [(n, len(ds)) for n, ds, p in map(parts, docs.values()) if len(ds) > 220]
    res['desc_over_220'] = len(long_desc); res['cap220_saves'] = T0 - count(capped)
    # 2) compact one-line param format: !name(p1:type, p2:type): desc p1: pdesc; p2: pdesc
    def compact(t):
        n, ds, p = parts(t)
        ps = [re.match(r'(\w+): \((\w+)\) ?(.*)', l) for l in p.strip().split('\n') if l.strip()]
        ps = [m for m in ps if m]
        sig = f"{n}({', '.join(m.group(1) + ':' + m.group(2) for m in ps)})" if ps else n
        pd = ' '.join(f"{m.group(1)}: {m.group(3)}" for m in ps if m.group(3))
        return f"{sig}: {ds}" + (f" {pd}" if pd else '') + '\n'
    comp = header_of(r) + ''.join(compact(t) for t in docs.values())
    res['compact_params_saves'] = T0 - count(comp)
    # 3) params-without-descriptions (signature + command description only)
    def sig_only(t):
        n, ds, p = parts(t)
        ps = [re.match(r'(\w+): \((\w+)\)', l) for l in p.strip().split('\n') if l.strip()]
        return f"{n}({', '.join(m.group(1) + ':' + m.group(2) for m in ps if m)}): {ds}\n"
    res['sig_plus_desc_saves'] = T0 - count(header_of(r) + ''.join(sig_only(t) for t in docs.values()))
    # 4) selection.md sec.4 compact layout (flag on only): core full + one-line index + k retrieved
    CORE = '!stats !inventory !findEntities !findBlocks !blockInfo !searchDocs !stop !travelTo !goToEntity !keepDistanceFromEntity !collectBlocks !breakBlockAt !breakBlocksInRegion !placeBlockAt !fillRegion !useItemOnBlockAt !useItemOnEntity !attackEntity !useItem !equipToSlot !craftRecipe !smeltItem !consume !tossItem !givePlayer !collectDroppedItems !inspectContainerAt !putInContainerAt !takeFromContainerAt !sendMessage !rememberPlace !goal'.split()
    core = [n for n in CORE if n in docs]; rest = [n for n in docs if n not in core]
    def idx(t):
        n, ds, p = parts(t); ps = [re.match(r'(\w+): ', l) for l in p.strip().split('\n') if l.strip()]
        return f"{n}({', '.join(m.group(1) for m in ps if m)})"
    A = ''.join(docs[n] for n in core); B = 'Other commands (use !searchDocs("name") for details): ' + ', '.join(idx(docs[n]) for n in sorted(rest)) + '\n'
    restTok = sorted(count(docs[n]) for n in rest)
    res['layout'] = {'core_found': len(core), 'core_missing': [n for n in CORE if n not in docs], 'n_rest': len(rest),
        'A_core_tokens': count(header_of(r) + A), 'B_index_tokens': count(B), 'mean_rest_doc': round(statistics.mean(restTok)) if restTok else 0,
        'A_compact_core_tokens': count(header_of(r) + ''.join(compact(docs[n]) for n in core))}
    L = res['layout']; L['total_k3'] = L['A_core_tokens'] + L['B_index_tokens'] + 3 * L['mean_rest_doc']
    L['total_k6'] = L['A_core_tokens'] + L['B_index_tokens'] + 6 * L['mean_rest_doc']
    L['total_compact_k3'] = L['A_compact_core_tokens'] + L['B_index_tokens'] + 3 * L['mean_rest_doc']
    L['saves_k3'] = T0 - L['total_k3']; L['saves_compact_k3'] = T0 - L['total_compact_k3']
    # blocked / unusable in bench: !newAction (allow_insecure_coding false), !restart, !clearChat, !help(dup of docs)
    res['unusable_docs_tokens'] = {n: count(docs[n]) for n in ('!newAction', '!restart', '!clearChat', '!help', '!searchWiki') if n in docs}
    out[flag] = res
# per-call state compaction (same text both flags)
r = R(off, 'qwen36')
st = sec(r, 'STATS'); inv = sec(r, 'INVENTORY')
modes = st[st.index('Agent Modes:'):st.index('\nNEARBY_ENTITIES') if '\nNEARBY_ENTITIES' in st else None]
on_modes = [m for m in re.findall(r'- (\w+)\((ON|OFF)\)', modes)]
modes_c = 'Modes on: ' + ', '.join(m for m, s in on_modes if s == 'ON') + '\n'
nb = st[st.index('NEARBY_BLOCKS'):]
nb_items = [l[2:] for l in nb.split('\n') if l.startswith('- ') and ':' not in l]
nb_rest = [l[2:] for l in nb.split('\n') if l.startswith('- ') and ':' in l]
nb_c = 'NEARBY_BLOCKS: ' + ', '.join(nb_items) + '\n' + '; '.join(nb_rest)
core = st[:st.index('Agent Modes:')]
core_c = re.sub(r'\n- ', '\n', core)
out['state'] = {'stats_core': count(core), 'stats_core_dash_removed': count(core_c), 'modes': count(modes), 'modes_compact': count(modes_c),
                'nearbyBlocks': count(nb), 'nearbyBlocks_compact': count(nb_c), 'inventory': count(inv)}
# examples
ex = sec(r, 'EXAMPLES'); parts_ex = ex.split('\nExample 2:\n')
out['examples'] = {'two_examples': count(ex), 'example1_pickaxe': count(parts_ex[0]), 'example2': count('Example 2:\n' + parts_ex[1])}
prof = json.load(open('<BENCH>/mindcraft-ce/profiles/defaults/_default.json'))
def stringify(turns):
    s = ''
    for t in turns:
        if t['role'] == 'assistant': s += f"\nYour output:\n{t['content']}\n"
        elif t['role'] == 'system': s += f"\nSystem output: {t['content']}\n"
        else: s += f"\nUser input: {t['content']}\n"
    return s.strip()
ext = [count(stringify(e)) for e in prof['conversation_examples']]
out['examples']['per_example_tokens'] = {'mean': round(statistics.mean(ext)), 'min': min(ext), 'max': max(ext)}
# self-prompt instruction repeated in history; persona; docs header
sp = "You are self-prompting with the goal: 'You are a player in this Minecraft world. Play the game.'. Your next response MUST contain a command with this syntax: !commandName. Respond:"
hist = r['messages'][1:]
out['history'] = {'self_prompt_msg_tokens': count('SYSTEM: ' + sp), 'occurrences_in_window': sum(m['content'].count('You are self-prompting with the goal') for m in hist),
                  'history_tokens_text_only': sum(count(m['content']) for m in hist), 'n_messages': len(hist)}
pers = sec(r, 'SELF_PROMPT')
s = r['system']; i = s.index(" Be a friendly"); j = s.index("Summarized memory:")
out['persona_tokens'] = count(s[i:j]); out['docs_header_off'] = count(header_of(R(off, 'qwen36'))); out['docs_header_on'] = count(header_of(R(on, 'qwen36')))
# peer-message block (flag on): realistic block built from real chat lines of a K10 run
lines = []
for l in open('<BENCH>/results/raw/stageB/qwen36_K10/server_console.log', errors='ignore'):
    m = re.search(r'<(agent_\d+)> (.*)', l)
    if m: lines.append(f"[chat] {m.group(1)}: {m.group(2).strip()[:160]}")
blocks = []
for k in range(0, len(lines) - 13, 13):
    b = 'Messages from other agents since your last turn:\n' + '\n'.join(lines[k + 5:k + 13]) + '\n(5 earlier messages not shown; use !readMessageLog for all.)'
    blocks.append(count('SYSTEM: ' + b))
out['peer_block_tokens_K10'] = {'p50': sorted(blocks)[len(blocks) // 2], 'max': max(blocks), 'n_sampled': len(blocks)}
print(json.dumps(out, indent=1))
