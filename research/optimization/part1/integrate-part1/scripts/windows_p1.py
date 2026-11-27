"""integrate-part1 copy of measure-tokens/windows_abc.py with one more configuration, P1 (Part 1, flag on), built like C
except for the queued-message block: header 'Messages since your last turn:' (chat_routing.js QUEUE_HEADER), mode lines
and scripted lines (Q13: they no longer reach public chat) left out of the chat stream, each message trimmed.
Replay real Stage B histories (read-only) through History's 15/5 window rule for three configurations and pick
representative windows plus the real next window (= the next call of the same agent). Writes scen_<cfg>_<K>.json.
  A  = verify_base, flag off: histories as recorded.
  B  = Tier 1 snapshot, flag on: before each self-prompt message, the peer-message block is its own system entry
       (agent.js:351-355 in B) -- only at K>1.
  C  = snap_post_integrate, flag on: the block is prepended to the self-prompt entry (agent.js:362-369 in C), and an
       action that was interrupted (no result entry in the real history) gets C's interrupted-action entry
       (flow_fixes.js:107-115, without the optional output part).
K1 = all Stage B runs, no peer traffic. K10 = the two K10 runs per model, peer blocks built from that run's real chat
lines (server_console.log), lines per flush measured in peer_rates.json (always > 8 at K10, so the block is full)."""
import json, glob, os, re, sys, random, collections
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
from tok import count, count_chat
R = "<BENCH>/results/raw/stageB"
HERE = os.path.dirname(os.path.abspath(__file__))
PR = json.load(open(os.path.join(HERE, 'peer_rates.json')))
QUERIES = {'!stats', '!inventory', '!nearbyBlocks', '!craftable', '!entities', '!modes', '!savedPlaces', '!getCraftingPlan',
           '!help', '!searchWiki', '!getBlockInfo', '!checkBlueprint', '!checkBlueprintLevel', '!getBlueprint', '!getBlueprintLevel'}

def strict_format(turns):  # port of src/utils/text.js strictFormat (identical in A, B, C)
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

def windows_of(seq, max_messages=15, chunk=5):
    """(window, summaries_so_far) at every assistant turn, as History.add / getHistory would have them."""
    turns = []; out = []; nsum = 0
    for t in seq:
        if t['role'] == 'assistant' and turns:
            out.append((list(turns), nsum))
        turns.append(t)
        if len(turns) >= max_messages:
            del turns[:chunk]
            while turns and turns[0]['role'] == 'assistant': turns.pop(0)
            nsum += 1
    return out, nsum

def is_sp(t): return t['role'] == 'system' and t['content'].startswith('You are self-prompting')
def cmd_of(t):
    m = re.search(r'!(\w+)', t['content']); return '!' + m.group(1) if m else None
def is_result(t):
    return t['role'] == 'system' and not is_sp(t) and not t['content'].startswith(('Recent behaviors log', 'Messages from other agents', 'Messages since your last turn'))

def chat_lines(run):
    out = []
    for l in open(run + '/server_console.log', errors='ignore'):
        m = re.search(r'<(agent_\d+)> (.*)', l)
        if m: out.append((m.group(1), m.group(2).strip()))
    return out

SCRIPTED = re.compile(r"^(I'm on fire!|Placed some water, ahhhh|Found some water, ahhhh|I'm dying!|I'm stuck!|I'm free\.|Aaa! A |Fighting |Hunting |Picking up item!|Could not move \d+ blocks away|Hello world! I am |Exiting\.$|Restarting\.$|Agent did not use command|Shutting up\.)")
class Peer:
    def __init__(self, run, me, p1=False):
        self.p1 = p1
        others = [(u, x) for u, x in chat_lines(run) if u != me]
        self.lines = [(u, x) for u, x in others if not (p1 and SCRIPTED.match(x.strip()))]; self.i = 0
        # P1: the scripted lines no longer arrive, so fewer lines arrive per flush (same rate of the other lines)
        self.kept = len(self.lines) / max(1, len(others))
        self.lpf = max(1, round(PR[os.path.basename(run)]['peer_lines_per_flush'] * (self.kept if p1 else 1)))
    def block(self):  # agent.js _flushPeerMessages (same text in B and C)
        q = [self.lines[(self.i + k) % len(self.lines)] for k in range(self.lpf)]; self.i += self.lpf
        shown = q[-8:]
        txt = 'Messages from other agents since your last turn:\n' + '\n'.join(
            f"[chat] {u}: {x[:160] + '...' if len(x) > 160 else x}" for u, x in shown)
        sk = len(q) - len(shown)
        if sk > 0: txt += f"\n({sk} earlier message{'' if sk == 1 else 's'} not shown; use !readMessageLog for all.)"
        return txt

def transform(seq, cfg, peer):
    out = []
    for i, t in enumerate(seq):
        if is_sp(t) and peer is not None and cfg in ('B', 'C', 'P1'):
            b = peer.block()
            if cfg == 'B': out.append({'role': 'system', 'content': b})
            else: t = {'role': 'system', 'content': b + '\n\n' + t['content']}
        out.append(t)
        if cfg in ('C', 'P1') and t['role'] == 'assistant':
            c = cmd_of(t); nxt = seq[i + 1] if i + 1 < len(seq) else None
            if c and c not in QUERIES and nxt is not None and not is_result(nxt) and not nxt['content'].startswith('Command '):
                out.append({'role': 'system', 'content': f"{c} was interrupted by mode item_collecting after 9 s."})
    return out

def sequences(model, K):
    runs = [r for r in sorted(glob.glob(f"{R}/{model}_K*")) if 'capture' not in r and 'smoke' not in r]
    if K == 10: runs = [r for r in runs if os.path.basename(r) in (f'{model}_K10', f'{model}_K10_rep2')]
    for run in runs:
        for ag in sorted(glob.glob(run + '/bots/agent_*')):
            seqs = [json.load(open(f)) for f in sorted(glob.glob(ag + '/histories/*.json'))]
            if os.path.exists(ag + '/memory.json'):
                m = json.load(open(ag + '/memory.json'))
                if m.get('turns'): seqs.append(m['turns'] + [{'role': 'assistant', 'content': '.'}])
            yield run, os.path.basename(ag), seqs

SYS = [{'role': 'system', 'content': 'x'}]
BASE = count_chat(SYS + [{'role': 'user', 'content': '_'}]) - count('<|im_start|>user\n_<|im_end|>\n')
def htok(w): return count_chat(SYS + strict_format(w)) - BASE

def pct(a, p):
    a = sorted(a); k = (len(a) - 1) * p / 100; f = int(k); c = min(f + 1, len(a) - 1); return round(a[f] + (a[c] - a[f]) * (k - f))

stats = {}
for model in ('qwen36', 'andy42'):
    for K in (1, 10):
        for cfg in ('C', 'P1'):
            random.seed(7)
            rows = []; n_entries = 0; n_asst = 0; n_sum = 0; n_int = 0
            for run, ag, seqs in sequences(model, K):
                peer = Peer(run, ag, cfg == 'P1') if K > 1 else None
                for s in seqs:
                    ts = transform(s, cfg, peer)
                    n_entries += sum(1 for t in ts if t['content'] != '.' or t['role'] != 'assistant')
                    n_asst += sum(1 for t in ts if t['role'] == 'assistant' and t['content'] != '.')
                    n_int += sum(1 for t in ts if 'was interrupted by mode' in t['content'])
                    ws, ns = windows_of(ts); n_sum += ns
                    for j, (w, nsum) in enumerate(ws):
                        nxt = ws[j + 1] if j + 1 < len(ws) else None
                        rows.append({'tok': htok(w), 'n': len(w), 'w': w,
                                     'next': nxt[0] if nxt else None,
                                     'next_after_summary': bool(nxt and nxt[1] > nsum),
                                     'between': ts[ts.index(w[-1]) + 1: ts.index(w[-1]) + 3] if False else None})
            toks = [r['tok'] for r in rows]
            full = sorted([r for r in rows if r['n'] >= 12], key=lambda r: r['tok'])
            srt = sorted(rows, key=lambda r: r['tok'])
            q = lambda lst, p: lst[int(p * (len(lst) - 1))]
            picks = {'median': q(srt, 0.5), 'full_median': q(full, 0.5), 'full_p90': q(full, 0.9)}
            # consecutive calls of the same agent: the window and the real next window
            def between(r):
                return r['next'][len(r['w']):] if r['next'] is not None and not r['next_after_summary'] else None
            act, qry = [], []
            for r in rows:
                b = between(r)
                if not b or b[0]['role'] != 'assistant' or r['next'][:len(r['w'])] != r['w']: continue
                c = cmd_of(b[0])
                if c is None: continue
                (qry if c in QUERIES else act).append(r)
            if act: picks['pair_action'] = q(sorted(act, key=lambda r: r['tok']), 0.5)
            if qry: picks['pair_query'] = q(sorted(qry, key=lambda r: r['tok']), 0.5)
            after = [r for r in rows if r['next'] is not None and r['next_after_summary']]
            if after: picks['pair_summary'] = q(sorted(after, key=lambda r: r['tok']), 0.5)
            key = f"{model}:{cfg}:K{K}"
            stats[key] = {'windows': len(rows), 'hist_tok_p50': pct(toks, 50), 'hist_tok_p90': pct(toks, 90), 'hist_tok_max': max(toks),
                          'full_p50': pct([r['tok'] for r in full], 50), 'full_p90': pct([r['tok'] for r in full], 90),
                          'n_entries_p50': pct([r['n'] for r in rows], 50),
                          'entries_per_decision': round(n_entries / max(n_asst, 1), 3),
                          'summaries_per_decision_rule': round(n_sum / max(n_asst, 1), 3),
                          'interrupted_entries_per_decision': round(n_int / max(n_asst, 1), 3),
                          'pick_tokens': {k: v['tok'] for k, v in picks.items()}}
            if cfg in ('C', 'P1'): json.dump([r['w'] for r in rows], open(f'allwin_{model}_{cfg}_K{K}.json', 'w'))
            json.dump({k: {'turns': v['w'], 'next_turns': v['next'], 'next_after_summary': v['next_after_summary'], 'hist_tok': v['tok']}
                       for k, v in picks.items()}, open(f'scen_{model}_{cfg}_K{K}.json', 'w'))
            print(key, json.dumps(stats[key]))
json.dump(stats, open('window_stats.json', 'w'), indent=1)
