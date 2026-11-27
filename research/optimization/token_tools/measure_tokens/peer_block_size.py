"""Token size of the flag-on peer-message block (agent.js _flushPeerMessages; same text in B and C) built from real chat
lines of Stage B runs, at the measured lines per flush; also without restart/unstuck/mode narration lines (an upper
bound for C, where the unstuck kill is gone: fewer short lines, so the 8 shown lines are longer)."""
import sys, json, re
src = open('windows_abc.py').read(); src = src[:src.index('stats = {}')].replace("os.path.dirname(os.path.abspath(__file__))", "'.'")
ns = {}; exec(compile(src, 'windows_abc', 'exec'), ns)
R = ns['R']
NARR = re.compile(r"^(I'm stuck!|Exiting\.|Hello world! I am|I'm free\.|Picking up item!|Fighting |Hunting |Placing torch|I'm free|Agent process restarted)", re.I)
out = {}
for run in ('qwen36_K10', 'qwen36_K10_rep2', 'andy42_K10', 'andy42_K10_rep2', 'qwen36_K6', 'andy42_K6', 'qwen36_K3', 'andy42_K3'):
    lines = ns['chat_lines'](R + '/' + run)
    P = ns['Peer'](R + '/' + run, 'agent_01'); a = sorted(ns['count']('SYSTEM: ' + P.block()) for _ in range(80))
    P2 = ns['Peer'](R + '/' + run, 'agent_01'); P2.lines = [(u, x) for u, x in P2.lines if not NARR.match(x)]
    b = sorted(ns['count']('SYSTEM: ' + P2.block()) for _ in range(80))
    narr = sum(1 for u, x in lines if NARR.match(x)) / max(len(lines), 1)
    out[run] = {'lines_per_flush': P.lpf, 'block_p50': a[40], 'block_p90': a[72], 'no_narration_p50': b[40], 'no_narration_p90': b[72], 'narration_share': round(narr, 2)}
    print(run, out[run])
json.dump(out, open('peer_block_size.json', 'w'), indent=1)
