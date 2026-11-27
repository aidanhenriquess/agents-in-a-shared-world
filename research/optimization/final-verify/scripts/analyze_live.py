"""Summarise a live_run.mjs output folder: restarts, command results (text or not), mode interruptions, event schema vs a
past Stage B run (results/raw, read only).   python3 analyze_live.py <outDir> [pastRunDir]"""
import json, sys, glob, os, collections

out = sys.argv[1]
past = sys.argv[2] if len(sys.argv) > 2 else None
ev = collections.defaultdict(list)
for f in sorted(glob.glob(os.path.join(out, 'mindcraft', '*.jsonl'))):
    for line in open(f):
        try:
            r = json.loads(line)
        except Exception:
            continue
        ev[r['agent']].append(r)
res = {}
main = ev.get('mindcraft_main', [])
res['process_exits'] = [r for r in main if r['event'] == 'agent_process_exit']
res['process_restarts'] = [r for r in main if r['event'] == 'agent_process_restart']
for a in ('agent_01', 'agent_02'):
    rs = ev.get(a, [])
    c = collections.Counter(r['event'] for r in rs)
    cmds = [r for r in rs if r['event'] == 'command_result']
    no_text = [r for r in cmds if r.get('result') is None or str(r.get('result')).strip() == '']
    modes = [r for r in rs if r['event'] == 'mode_activation']
    res[a] = {
        'events': dict(c),
        'agent_start': c.get('agent_start', 0), 'clean_kill': [r.get('msg') for r in rs if r['event'] == 'clean_kill'],
        'pids': sorted({r['pid'] for r in rs}),
        'commands': len(cmds), 'commands_without_text': [(r['command'], r.get('result')) for r in no_text],
        'mode_activations': [(r['mode'], r.get('interrupted_action')) for r in modes],
        'mode_interrupted_commands': [(r['mode'], r.get('interrupted_action')) for r in modes if r.get('interrupted_action')],
        'decisions': c.get('decision', 0),
        'decisions_unknown_command': [(r.get('command')) for r in rs if r['event'] == 'decision' and r.get('command') and r.get('command_exists') is False],
        'discarded': [r.get('when') for r in rs if r['event'] == 'response_discarded'],
    }
    print(f"\n===== {a}: {len(cmds)} command results, {len(no_text)} without text, agent_start={c.get('agent_start', 0)}, pids={res[a]['pids']}")
    for r in cmds:
        txt = str(r.get('result')).replace('\n', ' / ')
        print(f"  {r['command']:<24} {txt[:300]}")
    print('  mode activations:', res[a]['mode_activations'])
    print('  events:', dict(c))
print('\nprocess exits:', len(res['process_exits']), 'restarts:', len(res['process_restarts']))
# event schema vs a past Stage B run
if past:
    pk = collections.defaultdict(set)
    for f in glob.glob(os.path.join(past, 'mindcraft', '*.jsonl')):
        for line in open(f):
            try:
                r = json.loads(line)
            except Exception:
                continue
            pk[r['event']] |= set(r)
    nk = collections.defaultdict(set)
    for a, rs in ev.items():
        for r in rs:
            nk[r['event']] |= set(r)
    print('\nevent schema vs', past)
    sch = {}
    for e in sorted(set(pk) | set(nk)):
        miss = sorted(pk[e] - nk[e]) if e in nk else None
        new = sorted(nk[e] - pk[e]) if e in pk else None
        state = 'only in past run' if e not in nk else ('new event' if e not in pk else 'same fields' if not miss and not new else 'fields differ')
        sch[e] = {'state': state, 'missing_now': miss, 'new_now': new}
        print(f"  {e:<26} {state:<18} missing={miss} new={new}")
    res['schema'] = sch
json.dump(res, open(os.path.join(out, 'analysis.json'), 'w'), indent=1, default=str)
