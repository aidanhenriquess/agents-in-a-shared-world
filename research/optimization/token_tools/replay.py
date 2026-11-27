"""Replay real agent histories (results/raw/stageB/*/bots/*/histories + memory.json) through Mindcraft's History
window rule (max_messages 15, chunk 5) and measure the history part of each conversation prompt with the real tokenizer.
Writes windows.json (sampled windows for rendering) and prints the stats."""
import json, glob, os, sys, collections, random
sys.path.insert(0, os.path.dirname(__file__))
from tok import count, count_chat
R = "<BENCH>/results/raw/stageB"
OUT = os.path.dirname(__file__)

def strict_format(turns):
    msgs = []; prev = None
    for t in turns:
        role, content = t['role'], t['content'].strip()
        if role == 'system':
            role = 'user'; content = 'SYSTEM: ' + content
        if role == prev and role == 'assistant':
            msgs.append({'role': 'user', 'content': '_'}); msgs.append({'role': role, 'content': content})
        elif role == prev:
            msgs[-1] = {'role': role, 'content': msgs[-1]['content'] + '\n' + content}
        else:
            msgs.append({'role': role, 'content': content})
        prev = role
    if msgs and msgs[0]['role'] != 'user': msgs.insert(0, {'role': 'user', 'content': '_'})
    if not msgs: msgs.append({'role': 'user', 'content': '_'})
    return msgs

def label(t):
    c = t['content']
    if t['role'] == 'assistant': return 'assistant_reply'
    if c.startswith('You are self-prompting with the goal'): return 'self_prompt_instruction'
    if c.startswith('Recent behaviors log'): return 'behavior_log'
    if c.startswith('Messages from other agents'): return 'peer_messages'
    if 'does not exist' in c or 'was given' in c or 'requires' in c and 'args' in c: return 'command_error'
    if c.startswith('Action output') or c.startswith('Code output'): return 'action_output'
    if c.lstrip().startswith(('STATS', 'INVENTORY', 'NEARBY', 'CRAFTABLE', 'CRAFTING', 'SAVED', 'MODES')): return 'query_output'
    return 'other_system'

def windows_of(seq, max_messages=15, chunk=5):
    turns = []; wins = []
    for t in seq:
        if t['role'] == 'assistant' and turns:
            wins.append(list(turns))
        turns.append(t)
        if len(turns) >= max_messages:
            del turns[:chunk]
            while turns and turns[0]['role'] == 'assistant': turns.pop(0)
    return wins

SYS = [{'role': 'system', 'content': 'x'}]
base = count_chat(SYS + [{'role': 'user', 'content': '_'}]) - count('<|im_start|>user\n_<|im_end|>\n')
res = collections.defaultdict(list); bylabel = collections.defaultdict(lambda: collections.Counter())
allwins = collections.defaultdict(list)
for model in ('qwen36', 'andy42'):
    for run in sorted(glob.glob(f"{R}/{model}_K*")):
        if 'capture' in run or 'smoke' in run: continue
        for ag in sorted(glob.glob(run + '/bots/agent_*')):
            seqs = [json.load(open(f)) for f in sorted(glob.glob(ag + '/histories/*.json'))]
            if os.path.exists(ag + '/memory.json'):
                m = json.load(open(ag + '/memory.json'))
                if m.get('turns'): seqs.append(m['turns'] + [{'role': 'assistant', 'content': '.'}])
            for seq in seqs:
                for w in windows_of(seq):
                    msgs = strict_format(w)
                    n = count_chat(SYS + msgs) - base
                    res[model].append((n, len(msgs), len(w)))
                    allwins[model].append(w)
                    for t in w:
                        bylabel[model][label(t)] += count(t['content'].strip()) + (3 if t['role'] == 'system' else 0)

def pct(a, p):
    a = sorted(a); k = (len(a) - 1) * p / 100; f = int(k); c = min(f + 1, len(a) - 1); return round(a[f] + (a[c] - a[f]) * (k - f))
summary = {}
for model, rows in res.items():
    toks = [r[0] for r in rows]; nm = [r[1] for r in rows]; nt = [r[2] for r in rows]
    tot = sum(bylabel[model].values())
    summary[model] = {'n_windows': len(rows), 'hist_tokens_p10': pct(toks, 10), 'p50': pct(toks, 50), 'p90': pct(toks, 90), 'max': max(toks),
                      'mean': round(sum(toks) / len(toks)), 'n_msgs_p50': pct(nm, 50), 'n_turns_p50': pct(nt, 50), 'n_turns_max': max(nt),
                      'share_by_label': {k: round(v / tot, 3) for k, v in bylabel[model].most_common()}}
    # windows with full (>=12 turn) state
    full = [r[0] for r in rows if r[2] >= 12]
    summary[model]['full_window_tokens_p50'] = pct(full, 50) if full else None
    summary[model]['full_window_tokens_p90'] = pct(full, 90) if full else None
    summary[model]['n_full'] = len(full)
print(json.dumps(summary, indent=1))
# pick representative windows: the median-token window, and the median among full windows
pick = {}
for model in res:
    rows = sorted(zip([r[0] for r in res[model]], [r[2] for r in res[model]], allwins[model]), key=lambda x: x[0])
    med = rows[len(rows) // 2]
    full = [r for r in rows if r[1] >= 12]
    fmed = full[len(full) // 2] if full else med
    f90 = full[int(len(full) * 0.9)] if full else med
    pick[model] = {'median': med[2], 'full_median': fmed[2], 'full_p90': f90[2], 'tokens': [med[0], fmed[0], f90[0]]}
json.dump({'summary': summary, 'pick': pick}, open(OUT + '/windows.json', 'w'))
