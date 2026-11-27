"""Command usage from Mindcraft bench logs (read-only).
usage: python3 -I usage.py <results_raw_dir> <out_dir>
Sources per run: mindcraft_console.log ("<agent> full response to <src>: \"\"...\"\"" blocks, in order) and
mindcraft/<agent>.jsonl (decision / command_result / action_end / clean_kill events, in order).
Responses are parsed with Mindcraft's own regexes (commands/index.js at 0cbe67b)."""
import json, os, re, sys, glob, collections

RAW, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

# same regexes as src/agent/commands/index.js
CMD_RE = re.compile(r'!(\w+)(?:\(((?:-?\d+(?:\.\d+)?|true|false|"[^"]*")(?:\s*,\s*(?:-?\d+(?:\.\d+)?|true|false|"[^"]*"))*)\))?')
ARG_RE = re.compile(r'-?\d+(?:\.\d+)?|true|false|"[^"]*"')
RESP_RE = re.compile(r'^(agent_\d+) full response to (.*?): ""(.*?)""$', re.S | re.M)

# old command set at 0cbe67b: name -> number of params (all required); 4 blueprint commands are blocked (not in docs)
OLD = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'old_commands.json')))
OLD_PARAMS = {c['name']: c['nparams'] for c in OLD}
OLD_ACTION = {c['name']: c['is_action'] for c in OLD}
BLOCKED = {'!checkBlueprint', '!checkBlueprintLevel', '!getBlueprint', '!getBlueprintLevel'}
IN_DOCS = {n for n in OLD_PARAMS if n not in BLOCKED}

PARSE_ERR = re.compile(r'^(Command .* was given \d+ args|Error: Param|Invalid (block|item|block or item) type|.* is not a command\.|Command is incorrectly formatted)')

def classify_result(cmd, res, interrupted_by):
    """-> (outcome, error_class). outcome in ok, fail, parse_error, interrupted, killed"""
    if res is None:
        return ('killed', interrupted_by) if interrupted_by == 'clean_kill' else ('interrupted', interrupted_by or 'unknown')
    r = res.strip()
    if PARSE_ERR.match(r):
        m = re.match(r'Command .* was given (\d+) args, but requires (\d+) args', r)
        if m: return 'parse_error', f'argcount given {m.group(1)} need {m.group(2)}'
        if r.startswith('Invalid'): return 'parse_error', 'invalid block/item name'
        if r.startswith('Error: Param'): return 'parse_error', re.sub(r"'.*?'", "'P'", r)[:60]
        return 'parse_error', r[:60]
    low = r.lower()
    body = re.sub(r'^action output:\s*', '', low)
    fail_pats = [
        ('exception', r"code threw exception"),
        ('path_fail', r"(path not found|no path|cannot reach|can't reach|unable to reach|path .* (fail|stuck)|stuck at|failed to reach|took to+ long|unreachable|could not reach|pathfinding stopped)"),
        ('tool', r"(right tools? to|need a better tool|cannot dig|can't dig)"),
        ('needs_table', r"(requires a crafting table|crafting table is required)"),
        ('no_resources', r"(do not have the resources|don't have enough|not enough|you do not have|you don't have|do not have any|don't have any|have no )"),
        ('not_found', r"(could not find|couldn't find|no .* (found|nearby|in this world)|not found|nothing to|there is no|there are no|no chest|no furnace|no bed|no tables)"),
        ('cannot_craft', r"(cannot craft|can't craft|no recipe|is not craftable|cannot be crafted)"),
        ('place_fail', r"(cannot place|can't place|failed to place|no suitable|nothing to place against)"),
        ('player_missing', r"(could not find player|player .* not found|is not a bot|not in game|no player|not online|cannot start conversation)"),
        ('not_allowed', r"(not allowed|notify the user|is disabled)"),
        ('timeout', r"(timed out|timeout)"),
        ('generic_fail', r"(failed|error|unable|cannot|can't|could not|couldn't|invalid)"),
    ]
    for name, pat in fail_pats:
        if re.search(pat, body):
            # some progress made (collected/crafted > 0) -> partial
            if re.search(r'(collected [1-9]\d* |crafted [1-9]\d*)', body):
                return 'partial', name
            return 'fail', name
    if body.strip() == '':
        return 'ok', 'empty_output'
    return 'ok', ''

def parse_args(argstr):
    return ARG_RE.findall(argstr) if argstr else []

def run_model(run):
    name = os.path.basename(run)
    return 'qwen36' if name.startswith('qwen36') else ('andy42' if name.startswith('andy42') else None)

def collect(run, category):
    model = run_model(run); name = os.path.basename(run)
    con = open(os.path.join(run, 'mindcraft_console.log'), errors='replace').read()
    resps = collections.defaultdict(list)
    for m in RESP_RE.finditer(con):
        resps[m.group(1)].append({'src': m.group(2), 'text': m.group(3)})
    rows = []
    for jf in sorted(glob.glob(os.path.join(run, 'mindcraft', 'agent_*.jsonl'))):
        agent = os.path.basename(jf)[:-6]
        ev = [json.loads(l) for l in open(jf) if l.strip()]
        decisions = [e for e in ev if e['event'] == 'decision']
        rlist = resps.get(agent, [])
        if len(decisions) != len(rlist):
            print(f'WARN {name} {agent}: {len(decisions)} decisions vs {len(rlist)} console responses', file=sys.stderr)
        # walk events; attach next command_result (same pid) to the decision
        di = 0
        pending = None
        for idx, e in enumerate(ev):
            if e['event'] == 'decision':
                resp = rlist[di] if di < len(rlist) else None
                di += 1
                row = {'run': name, 'category': category, 'model': model, 'agent': agent, 'pid': e['pid'], 't': e['t_wall'],
                       'source': e['source'], 'empty': e['empty'], 'command': e['command'], 'exists': e['command_exists'],
                       'is_action': e['is_action'], 'text': resp['text'] if resp else None, 'outcome': None, 'err': None,
                       'result': None, 'nargs': None, 'args': None}
                if resp and e['command']:
                    m = CMD_RE.search(resp['text'])
                    if m and '!' + m.group(1) == e['command']:
                        a = parse_args(m.group(2))
                        row['nargs'] = len(a); row['args'] = a
                        row['raw_call'] = m.group(0)
                        # text after command name: '(' present but regex failed to match args (eg single quotes, unquoted)
                        after = resp['text'][m.end():m.end() + 1]
                        row['paren_unparsed'] = (m.group(2) is None and after == '(')
                if e['command'] and e['command_exists']:
                    pending = row
                elif e['command'] and not e['command_exists']:
                    row['outcome'] = 'hallucinated'
                elif e['empty']:
                    row['outcome'] = 'empty'
                else:
                    row['outcome'] = 'no_command'
                rows.append(row)
            elif e['event'] == 'command_result' and pending is not None and e['command'] == pending['command']:
                res = e['result']
                interrupted_by = None
                if res is None:
                    # look ahead: was the action killed or interrupted by a mode/new message?
                    for f in ev[idx + 1: idx + 6]:
                        if f['event'] == 'clean_kill': interrupted_by = 'clean_kill'; break
                    if not interrupted_by:
                        for f in reversed(ev[max(0, idx - 8): idx]):
                            if f['event'] == 'mode_activation': interrupted_by = 'mode:' + f['mode']; break
                            if f['event'] == 'response_discarded': interrupted_by = 'new_message'; break
                pending['outcome'], pending['err'] = classify_result(pending['command'], res, interrupted_by)
                pending['result'] = res
                pending = None
            elif e['event'] == 'clean_kill' and pending is not None:
                pending['outcome'], pending['err'] = 'killed', 'clean_kill_before_result'
                pending = None
            elif e['event'] == 'agent_start' and pending is not None:
                pending['outcome'], pending['err'] = 'killed', 'process_restart_before_result'
                pending = None
        if pending is not None and pending['outcome'] is None:
            pending['outcome'] = 'no_result_end_of_run'
        for row in rows:
            if row['agent'] == agent and row['outcome'] is None:
                row['outcome'] = 'not_executed'
    return rows

runs = []
for cat, pat in [('stageB', 'stageB/*'), ('superseded', '_superseded_no_ctx_cap_20261109/stageB/*'), ('interrupted', '_interrupted/stageB/*')]:
    for r in sorted(glob.glob(os.path.join(RAW, pat))):
        if os.path.exists(os.path.join(r, 'mindcraft_console.log')) and glob.glob(os.path.join(r, 'mindcraft', 'agent_*.jsonl')):
            runs.append((r, cat))
allrows = []
for r, cat in runs:
    allrows += collect(r, cat)
with open(os.path.join(OUT, 'decisions.jsonl'), 'w') as f:
    for row in allrows:
        f.write(json.dumps(row) + '\n')
print('runs', len(runs), 'decisions', len(allrows))
