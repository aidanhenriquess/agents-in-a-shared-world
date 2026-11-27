#!/usr/bin/env python3
"""Checks for the review-chat flag-off live smoke run (extended_commands false: the original routing).
usage: analyze_off.py RUN_DIR -> prints a report, writes RUN_DIR/checks.json"""
import json, sys
from pathlib import Path

run = Path(sys.argv[1])
A, B = 'agent_01', 'agent_02'

def jl(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()] if Path(p).exists() else []

stub = [r for r in jl(run / 'stub.jsonl') if r.get('ev') == 'req']
player = jl(run / 'player.jsonl')
bench = {a: jl(run / 'bench' / f'{a}.jsonl') for a in (A, B)}
mc_log = (run / 'mindcraft.log').read_text(errors='ignore') if (run / 'mindcraft.log').exists() else ''
checks = {}
def check(name, ok, detail=''):
    checks[name] = {'ok': bool(ok), 'detail': detail}
    print(('PASS ' if ok else 'FAIL ') + name + (': ' + str(detail) if detail != '' else ''))

conv = {a: sorted([r for r in stub if r['agent'] == a and r['purpose'] == 'conversation'], key=lambda r: r['t_start']) for a in (A, B)}
def text_of(r):
    return '\n'.join(str(m.get('content', '')) for m in r.get('messages', []))
public = [p for p in player if p.get('ev') == 'chat' and p['from'] in (A, B)]
print('requests:', {a: len(conv[a]) for a in (A, B)}, 'agent public lines:', len(public))

srv = (run / 'server_out.log').read_text(errors='ignore') if (run / 'server_out.log').exists() else ''
# the agents can be in game before Steve joins, so the server's chat log is the record of what was chatted
check('OFF1 the spawn line is chatted by both agents (server chat log)', all(f'<{a}> Hello world! I am {a}' in srv for a in (A, B)),
      [l.strip()[-60:] for l in srv.splitlines() if 'Hello world' in l])
o1 = sum(1 for a in (A, B) for r in conv[a] if '#o1' in text_of(r))
check('OFF2 public chat is dropped while another agent is connected (no prompt holds it)', o1 == 0, o1)
o2_send = next((p['t'] for p in player if p.get('tag') == 'o2'), 0)
o2_calls = [r for r in conv[A] if '#o2' in text_of(r)]
o2_msgs = [m for r in o2_calls[:1] for m in r.get('messages', []) if '#o2' in str(m.get('content', ''))]
user_dec = [e for e in bench[A] if e['event'] == 'decision' and e['source'] == 'user' and e['t_wall'] >= o2_send]
check('OFF3 a whisper starts a model call (decision source user), history line without a "[whisper]" mark',
      o2_calls and user_dec and o2_msgs and o2_msgs[0].get('content') == 'Steve: psst agent_01 #o2',
      {'calls': len(o2_calls), 'user_decisions': len(user_dec), 'line': o2_msgs[0].get('content') if o2_msgs else None})
o3 = [r for r in conv[B] if '(FROM OTHER BOT)hi from agent_01 #o3' in text_of(r)]
bot_dec = [e for e in bench[B] if e['event'] == 'decision' and e['source'] == 'bot']
check('OFF4 the MindServer conversation path is used: "(FROM OTHER BOT)" message, decision source bot, MindServer relay',
      o3 and bot_dec and 'agent_01 sending message to agent_02' in mc_log,
      {'calls_with_tag': len(o3), 'bot_decisions': len(bot_dec), 'relayed': mc_log.count(' sending message to ')})
check('OFF5 a whispered !stats runs at once and its replies are chatted', any(p['from'] == A and p['text'].strip() == '*Steve used stats*' for p in public),
      [p['text'][:40] for p in public if 'used stats' in p['text'] or 'STATS' in p['text']])
check('OFF6 the self-prompter stop line is chatted', any(p['from'] == B and p['text'].startswith('Agent did not use command in the last 3') for p in public),
      [p['text'][:60] for p in public if p['text'].startswith('Agent did not')])
new_ev = {a: sorted({e['event'] for e in bench[a] if e['event'] in ('chat_in', 'chat_queue_shown', 'scripted_line', 'shut_up_ended')}) for a in (A, B)}
blocks = sum(1 for a in (A, B) for r in conv[a] if 'Messages since your last turn:' in text_of(r) or 'Messages from other agents' in text_of(r))
check('OFF7 nothing of the new routing: no chat_in / chat_queue_shown / scripted_line / shut_up_ended events, no message block',
      not any(new_ev.values()) and blocks == 0, {'events': new_ev, 'blocks': blocks})
print('agent public lines:', [p['text'][:50] for p in public][:40])
(run / 'checks.json').write_text(json.dumps({'checks': checks}, indent=1))
print('ALL PASS' if all(c['ok'] for c in checks.values()) else 'SOME FAIL', sum(c['ok'] for c in checks.values()), '/', len(checks))
