#!/usr/bin/env python3
"""Checks for the review-chat live run (build-chat checks plus C2e, C9, C10). usage: analyze_live.py RUN_DIR  -> prints a report, writes RUN_DIR/checks.json"""
import json, re, sys
from pathlib import Path

run = Path(sys.argv[1])
A, B = 'agent_01', 'agent_02'
HEADER = 'Messages since your last turn:'

def jl(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()] if Path(p).exists() else []

stub = [r for r in jl(run / 'stub.jsonl') if r.get('ev') == 'req']
ctrl = [r for r in jl(run / 'stub.jsonl') if r.get('ev') == 'control']
player = jl(run / 'player.jsonl')
bench = {a: jl(run / 'bench' / f'{a}.jsonl') for a in (A, B)}
main = jl(run / 'bench' / 'mindcraft_main.jsonl')
checks = {}
def check(name, ok, detail=''):
    checks[name] = {'ok': bool(ok), 'detail': detail}
    print(('PASS ' if ok else 'FAIL ') + name + (': ' + str(detail) if detail != '' else ''))

conv = {a: sorted([r for r in stub if r['agent'] == a and r['purpose'] == 'conversation'], key=lambda r: r['t_start']) for a in (A, B)}
def text_of(r):
    return '\n'.join(str(m.get('content', '')) for m in r.get('messages', []))
print('requests:', {a: len(conv[a]) for a in (A, B)}, 'memory:', sum(1 for r in stub if r['purpose'] == 'memory'),
      'aborted:', sum(1 for r in stub if r.get('aborted')))

# ---------------------------------------------------------------- C1 nothing wakes
dec = {a: [e for e in bench[a] if e['event'] == 'decision'] for a in (A, B)}
src = {a: {s: sum(1 for e in dec[a] if e['source'] == s) for s in ('self', 'user', 'bot')} for a in (A, B)}
check('C1a every model call is self-prompted (no chat-started call)', all(src[a]['user'] == 0 and src[a]['bot'] == 0 for a in (A, B)), src)
aborted = [(r['agent'], r['purpose'], round(r['t_start'], 1)) for r in stub if r.get('aborted')]
restart_t = next((s['t'] for s in player if s.get('ev') == 'step' and s['name'] == '9_restart'), None)
non_restart_aborts = [x for x in aborted if not (restart_t and x[0] == A and restart_t <= x[2] <= restart_t + 30)]
check('C1b no aborted model request (outside the restart window)', len(non_restart_aborts) == 0, {'aborted': aborted})
ins = {a: [e for e in bench[a] if e['event'] == 'chat_in'] for a in (A, B)}
routes = {a: {} for a in (A, B)}
for a in (A, B):
    for e in ins[a]: routes[a][e['route']] = routes[a].get(e['route'], 0) + 1
check('C1c every chat line and whisper was queued', all(set(routes[a]) <= {'queue'} for a in (A, B)), routes)
stfu_dec = [e['t_wall'] for e in bench[B] if e['event'] == 'decision' and e.get('command') == '!stfu']
convo_ev = [e for a in (A, B) for e in bench[a] if e['event'] in ('self_prompt_stopped',) and e.get('reason') == 'stop_called'
            and not (a == B and any(t <= e['t_wall'] <= t + 3 for t in stfu_dec))]  # !stfu stops the loop itself (C11)
check('C1d no self-prompt pause or stop from chat', len(convo_ev) == 0, len(convo_ev))

# ---------------------------------------------------------------- C2 shown at the next call
sends = []  # (tag, t_send, recipients, expected line)
for p in player:
    if p.get('ev') == 'send' and p.get('tag'):
        if p['channel'] == 'chat':
            shown_text = p['text'] if len(p['text']) <= 160 else p['text'][:160] + '...'
            sends.append((p['tag'], p['t'], [A, B], f"[chat] Steve: {shown_text}"))
        elif p['channel'] == 'whisper':
            sends.append((p['tag'], p['t'], [p['to']], f"[whisper] Steve: {p['text']}"))
for r in stub:
    m = re.match(r'!sendMessage\("(\w+)", "(.*)"\)$', str(r.get('reply', '')))
    if r.get('purpose') == 'conversation' and m:
        to, text = m.groups()
        tag = re.search(r'#(\w+)', text).group(1)
        recips = [x for x in (A, B) if x != r['agent']] if to == 'all' else [to]
        sends.append((tag, r['t_end'], recips, f"[{'chat' if to == 'all' else 'whisper'}] {r['agent']}: {text}"))
burst_tags = {f'k{i:02d}' for i in range(1, 21)}
results = []
for tag, t, recips, line in sends:
    for a in recips:
        after = [r for r in conv[a] if r['t_start'] > t + 0.3]
        first = after[0] if after else None
        found = next((r for r in after if f'#{tag}' in text_of(r)), None)
        in_first = bool(first and f'#{tag}' in text_of(first))
        line_ok = bool(found and line in text_of(found))
        before = [r for r in conv[a] if r['t_start'] < t - 0.05 and f'#{tag}' in text_of(r)]
        results.append({'tag': tag, 'to': a, 'in_first_call_after': in_first, 'line_exact': line_ok,
                        'delay_s': round(found['t_start'] - t, 1) if found else None, 'seen_before_send': len(before)})
nonburst = [x for x in results if x['tag'] not in burst_tags]
check('C2a each message is in the first model call the recipient starts after it arrives (players and agents)',
      all(x['in_first_call_after'] and x['line_exact'] and x['seen_before_send'] == 0 for x in nonburst),
      [x for x in nonburst])
# the block format in every prompt that has one
blocks = []
for a in (A, B):
    for r in conv[a]:
        for m in r.get('messages', []):
            c = str(m.get('content', ''))
            i = c.find(HEADER)
            while i != -1:
                rest = c[i + len(HEADER) + 1:].split('\n\n')[0].split('\n')
                blocks.append((a, r['t_start'], rest))
                i = c.find(HEADER, i + 1)
bad = [b for b in blocks if not (1 <= len([l for l in b[2] if not l.startswith('(')]) <= 8 and
       all(re.match(r'^\[(chat|whisper)\] \w+: ', l) or re.match(r'^\(\d+ earlier messages? not shown; use !readMessageLog for all\.\)$', l) for l in b[2]))]
check('C2b every queued block: header, 1-8 lines "[chat|whisper] name: text", optional "(N earlier ... !readMessageLog ...)"', not bad and blocks,
      {'blocks': len(blocks), 'bad': bad[:3]})
old_hdr = sum(1 for a in (A, B) for r in conv[a] if 'Messages from other agents' in text_of(r) or '(FROM OTHER BOT)' in text_of(r))
check('C2c no agents-only header and no "(FROM OTHER BOT)" tag', old_hdr == 0, old_hdr)
# burst: all 20 queued by both; the block after the release shows the newest burst lines and counts the rest
rel = next((c['t'] for c in ctrl if c.get('hold') is False), None)
burst_sends = [p['t'] for p in player if p.get('ev') == 'send' and p.get('tag', '').startswith('k')]
burst_res = {}
for a in (A, B):
    burst_in = [e for e in ins[a] if e['from'] == 'Steve' and burst_sends and burst_sends[0] - 0.5 <= e['t_wall'] <= burst_sends[-1] + 1]
    # the first call of this agent whose prompt holds the burst; its block, and the flush event right before it
    first = next((r for r in conv[a] if '#k20' in text_of(r)), None)
    blk = None
    if first:
        for m in first.get('messages', []):
            c = str(m.get('content', ''))
            j = c.find('#k20')
            if j != -1:
                i = c.rfind(HEADER, 0, j)
                blk = c[i:].split('\n\n')[0].split('\n')
    shown = [l for l in (blk or [])[1:] if not l.startswith('(')]
    shown_burst = [re.search(r'#(k\d\d)', l).group(1) for l in shown if re.search(r'#(k\d\d)', l)]
    more = next((l for l in (blk or []) if l.startswith('(')), None)
    n_more = int(re.match(r'\((\d+)', more).group(1)) if more else 0
    qs = [e for e in bench[a] if e['event'] == 'chat_queue_shown' and first and e['t_wall'] <= first['t_start']]
    q = qs[-1] if qs else None
    first_after_burst = next((r for r in conv[a] if burst_sends and r['t_start'] > burst_sends[-1] + 0.3), None)
    burst_res[a] = {'queued_events': len(burst_in), 'shown_lines': len(shown), 'shown_burst': shown_burst, 'more_line': more,
                    'flush_event': q and {'queued': q['queued'], 'shown': q['shown']},
                    'first_call_with_burst_is_first_call_after_burst': bool(first and first_after_burst and first['id'] == first_after_burst['id'])}
    # review-chat: timing-robust form. An agent whose action ends during the burst starts a call mid-burst (held by the
    # stub), so the burst can be split over two calls. Every call from the burst's start up to the one that holds k20:
    # its block (newest entry) shows at most 8 lines, the newest ones, and counts the rest (count = queued - shown of the
    # flush right before it); together the calls show or count all 20.
    calls = []
    for r in conv[a]:
        if burst_sends and r['t_start'] > burst_sends[0]:
            calls.append(r)
            if '#k20' in text_of(r): break
    split = []
    covered = 0
    for r in calls:
        last = str(r['messages'][-1].get('content', '')) if r.get('messages') else ''
        i = last.rfind(HEADER)
        if i == -1: continue
        b = last[i:].split('\n\n')[0].split('\n')[1:]
        sl = [l for l in b if not l.startswith('(')]
        ml = next((l for l in b if l.startswith('(')), None)
        nm = int(re.match(r'\((\d+)', ml).group(1)) if ml else 0
        fe = [e for e in bench[a] if e['event'] == 'chat_queue_shown' and e['t_wall'] <= r['t_start']]
        fe = fe[-1] if fe else None
        tags = [re.search(r'#(k\d\d)', l).group(1) for l in sl if re.search(r'#(k\d\d)', l)]
        split.append({'call_t': round(r['t_start'] - burst_sends[0], 2), 'shown': len(sl), 'burst_tags': tags, 'more': nm,
                      'flush': fe and [fe['queued'], fe['shown']]})
        covered += len(tags) + nm
    burst_res[a]['calls'] = split
    k20_first = results and any(x['tag'] == 'k20' and x['to'] == a and x['in_first_call_after'] for x in results)
    ok = (len(burst_in) == 20 and split and all(c['shown'] <= 8 and c['flush'] and c['more'] == c['flush'][0] - c['shown']
          and c['burst_tags'] == sorted(c['burst_tags']) for c in split) and covered >= 20 and 'k20' in split[-1]['burst_tags']
          and k20_first)
    check(f'C2d burst of 20 ({a}): all queued; next call shows the newest 8, counts the rest, points to !readMessageLog', ok, burst_res[a])

# ---------------------------------------------------------------- C3 message log
def readlog_text(a):
    for r in conv[a]:
        for m in r.get('messages', []):
            c = str(m.get('content', ''))
            if 'message(s), newest first:' in c:
                return c
    return ''
exp = {A: {'h1', 'h2', 'b1', 'h3', 'h5', 'h6', 'h7'} | burst_tags, B: {'h1', 'a1', 'h3', 'h6', 'h7'} | burst_tags}
for a in (A, B):
    txt = readlog_text(a)
    missing = sorted(t for t in exp[a] if f'#{t}' not in txt)
    check(f'C3a !readMessageLog ({a}) lists every message it received', txt and not missing, {'missing': missing, 'chars': len(txt)})
for a in (A, B):
    mp = run / 'cwd' / 'bots' / a / 'memory.json'
    ml = json.loads(mp.read_text()).get('message_log', []) if mp.exists() else []
    tags = {m.group(1) for e in ml for m in [re.search(r'#(\w+)', e.get('text', ''))] if m}
    want = exp[a] | ({'h4'} if a == A else set())
    missing = sorted(want - tags)
    check(f'C3b saved message log ({a}, memory.json) has every message', ml and not missing, {'entries': len(ml), 'missing': missing})

# ---------------------------------------------------------------- C4 scripted lines
agent_lines = [p for p in player if p.get('ev') == 'chat' and p['from'] in (A, B)]
pat = re.compile(r'^(Hello world! I am|Exiting\.$|Restarting\.$|Agent did not use command|\*\w+ used |Shutting up\.)')
leaked = [p['text'] for p in agent_lines if pat.search(p['text'])]
check('C4a no scripted line in public chat (spawn, cleanKill, self-prompt stop, typed-command replies)', not leaked,
      {'agent_public_lines': len(agent_lines), 'leaked': leaked})
srv = (run / 'server_out.log').read_text(errors='ignore') if (run / 'server_out.log').exists() else ''
srv_lines = [l for l in srv.splitlines() if re.search(r'<agent_0[12]> ', l)]
srv_leaked = [l.strip()[-80:] for l in srv_lines if re.search(r'<agent_0[12]> (Hello world! I am|Exiting\.|Restarting\.|Agent did not use command|\*\w+ used |Shutting up\.)', l)]
check('C4c the server chat log has no scripted line from an agent (covers the time before Steve joined)', srv and srv_lines and not srv_leaked,
      {'agent_chat_lines': len(srv_lines), 'leaked': srv_leaked})
sl = {a: [(e['kind'], e['text'][:60]) for e in bench[a] if e['event'] == 'scripted_line'] for a in (A, B)}
kinds = {a: sorted({k for k, _ in sl[a]}) for a in (A, B)}
check('C4b the scripted lines are in the log', {'spawn', 'clean_kill', 'typed_command_reply'} <= set(kinds[A]) and {'spawn', 'self_prompt_stopped'} <= set(kinds[B]), sl)

# ---------------------------------------------------------------- C5 typed !stop not run; C6 operator UI; C7 restart
stops = [e for a in (A, B) for e in bench[a] if e['event'] == 'command_result' and e.get('command') == '!stop']
check('C5 a player\'s typed "!stop" is a queued message, not run', not stops and all(x['in_first_call_after'] for x in results if x['tag'] == 'h3'), len(stops))
ui_t = next((p['t'] for p in player if p.get('ev') == 'send' and p.get('channel') == 'ui'), None)
ui_lines = [e['text'][:40] for e in bench[A] if e['event'] == 'scripted_line' and e['kind'] == 'typed_command_reply' and ui_t and ui_t <= e['t_wall'] <= ui_t + 5]
ui_dec = [e for e in dec[A] if ui_t and ui_t <= e['t_wall'] <= ui_t + 1 and e['source'] != 'self']
check('C6 operator UI message still reaches the agent (typed !stats ran without a model call; replies to the log)',
      any(l.startswith('*ADMIN used stats*') for l in ui_lines) and any('STATS' in l for l in ui_lines) and not ui_dec, {'log': ui_lines})
starts = [e for e in bench[A] if e['event'] == 'agent_start']
kill = [e for e in bench[A] if e['event'] == 'clean_kill']
restarted = [e for e in main if e['event'] == 'agent_process_restart']
reconvo = sum(1 for r in conv[A] if 'You have restarted' in text_of(r))
check('C7 !restart: process restarted, no "You have restarted" message, h4 shown after the restart',
      len(starts) == 2 and kill and restarted and reconvo == 0 and any(x['tag'] == 'h4' and x['to'] == A and x['in_first_call_after'] for x in results),
      {'agent_start': len(starts), 'clean_kill': [k['msg'] for k in kill], 'restarts': len(restarted), 'reconvo': reconvo})
stopped = [e for e in bench[B] if e['event'] == 'self_prompt_stopped']
kept = [e for e in bench[B] if e['event'] == 'self_prompt_restart']
check('C8 three replies without a command: the loop stopped (line to the log) and keep-alive restarted it', stopped and kept,
      {'stopped': [e.get('reason') for e in stopped], 'restarts': len(kept)})

# ---------------------------------------------------------------- review additions
# C2e a whispered !command is queued (not run) and a 235-character line is cut to 160 + '...'
inv = [e for e in bench[A] if e['event'] == 'command_result' and e.get('command') == '!inventory']
h5 = [x for x in results if x['tag'] == 'h5']
h7 = [x for x in results if x['tag'] == 'h7']
check('C2e whispered "!inventory" queued, not run; a long line is shown cut to 160 characters',
      not inv and h5 and all(x['in_first_call_after'] and x['line_exact'] for x in h5 + h7) and len(h7) == 2,
      {'inventory_runs': len(inv), 'h5': h5, 'h7': h7})
# C9 the MindServer agent-to-agent conversation path is not used
mc_log = (run / 'mindcraft.log').read_text(errors='ignore') if (run / 'mindcraft.log').exists() else ''
via_ms = mc_log.count(' sending message to ')
direct = sum(1 for a in (A, B) for e in ins[a] if e.get('via') == 'mindserver')
check('C9 no message went through the MindServer conversation path', via_ms == 0 and direct == 0 and 'You have restarted' not in mc_log,
      {'mindserver_chat_messages': via_ms, 'received_via_mindserver': direct})
# C10 a message during a 20 s action neither stops it nor starts a call; it is shown in the first call after the action
stay_cmd = next((r for r in conv[B] if r.get('reply') == '!stay(20)'), None)
stay_res = next((e for e in bench[B] if e['event'] == 'command_result' and e.get('command') == '!stay'
                 and stay_cmd and e['t_wall'] > stay_cmd['t_end']), None)
stayed = float(re.search(r'Stayed for ([\d.]+) seconds', stay_res['result']).group(1)) if stay_res and stay_res.get('result') else None
calls_during = [round(r['t_start'], 1) for r in conv[B] if stay_cmd and stay_res and stay_cmd['t_end'] + 0.5 < r['t_start'] < stay_res['t_wall'] - 0.2]
h6 = next((x for x in results if x['tag'] == 'h6' and x['to'] == B), None)
h6_send = next((p['t'] for p in player if p.get('ev') == 'send' and p.get('tag') == 'h6'), None)
check('C10 a message during a 20 s action: the action ran to the end, no call started during it, the message is in the first call after it',
      stayed is not None and stayed >= 19.9 and not calls_during and h6 and h6['in_first_call_after'] and h6['line_exact']
      and stay_res and h6_send and stay_cmd['t_end'] < h6_send < stay_res['t_wall'],
      {'stayed_s': stayed, 'calls_during_action': calls_during, 'h6': h6,
       'h6_sent_during_action': bool(stay_res and h6_send and stay_cmd['t_end'] < h6_send < stay_res['t_wall'])})

# C11 !stfu: silenced until a message is queued, then model calls resume (the queue starts no call itself)
if stfu_dec:
    t = stfu_dec[0]
    ended = [e['t_wall'] for e in bench[B] if e['event'] == 'shut_up_ended' and e['t_wall'] > t]
    calls_after = [r['t_start'] for r in conv[B] if r['t_start'] > t + 0.5]
    stfu_line = [e for e in bench[B] if e['event'] == 'scripted_line' and e.get('kind') == 'stfu']
    first_call = calls_after[0] if calls_after else None
    check('C11 !stfu: no call until a queued message ends the silence, then calls resume; "Shutting up." to the log',
          ended and first_call and first_call > ended[0] and stfu_line and 'Shutting up.' not in srv,
          {'shut_up_ended_after_s': round(ended[0] - t, 1) if ended else None,
           'first_call_after_s': round(first_call - t, 1) if first_call else None, 'calls_in_30s': len([c for c in calls_after if c < t + 30]),
           'stfu_logged': len(stfu_line)})
else:
    check('C11 !stfu: no call until a queued message ends the silence, then calls resume; "Shutting up." to the log', False, 'no !stfu decision')

delays = [x['delay_s'] for x in nonburst if x['delay_s'] is not None]
print('awareness delays s (send -> first call containing it):', sorted(delays))
print('agent public lines:', [p['text'][:50] for p in agent_lines][:40])
(run / 'checks.json').write_text(json.dumps({'checks': checks, 'results': results, 'burst': burst_res, 'routes': routes,
                                             'decision_sources': src, 'scripted_lines': sl, 'delays': delays}, indent=1))
print('ALL PASS' if all(c['ok'] for c in checks.values()) else 'SOME FAIL', sum(c['ok'] for c in checks.values()), '/', len(checks))
