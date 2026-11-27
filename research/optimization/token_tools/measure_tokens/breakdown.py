"""Per-section tokens of one conversing call (prefix differences on the chat-templated text, so rows sum exactly)."""
import json, sys, glob, os
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
import tok
def breakdown(r, model):
    s = r['system']; o = r['off']; rendered = tok.render_chat(r['messages'], model); s0 = rendered.index(s)
    retrieved = r.get('retrieved_text') or ''
    cuts = {'COMMAND_DOCS': o['docs'], 'after_docs (name, goal, persona)': o['docs_end'], 'MEMORY': o['memory'], 'STATS': o['stats'], 'INVENTORY': o['inventory'],
            'EXAMPLES (+Conversation Begin)': o['examples']}
    if retrieved: cuts['retrieved docs (block C)'] = s.index(retrieved, o['inventory'] if o['inventory'] < o['examples'] else o['docs_end'])
    pts = sorted((v, k) for k, v in cuts.items())
    rows = []; prev_pos, prev_name = 0, 'intro line'
    P = lambda i: tok.count(rendered[:s0 + i]) if i is not None else None
    for pos, name in pts + [(len(s), None)]:
        rows.append((prev_name, P(pos) - P(prev_pos))); prev_pos, prev_name = pos, name
    total = tok.count(rendered); sysend = P(len(s))
    rows[0] = (rows[0][0], rows[0][1] + P(0))  # template header goes with the intro line
    rows.append(('HISTORY (+template, generation prompt)', total - sysend))
    return rows, total
out = {}
for f in sorted(glob.glob('renders/r_*.json')):
    d = json.load(open(f)); key = os.path.basename(f)[2:-5]
    for scen in ('full_median', 'median'):
        rows, total = breakdown(d['results'][scen], d['model'])
        out[f'{key}:{scen}'] = {'rows': rows, 'total': total}
json.dump(out, open('breakdown.json', 'w'), indent=1)
for k in ('A_qwen36_K10:full_median', 'B_qwen36_K10:full_median', 'C_qwen36_K10:full_median', 'C_qwen36_K1:full_median', 'A_andy42_K10:full_median', 'C_andy42_K10:full_median'):
    print(k, out[k]['total'], out[k]['rows'])
