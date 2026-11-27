# Counts command USAGE in assistant ('gpt') turns of sampled Andy training rows (untrusted data; parsed only).
import json, glob, re, sys, collections
CMD_RE = re.compile(r'!(\w+)(?:\(((?:-?\d+(?:\.\d+)?|true|false|"[^"]*")(?:\s*,\s*(?:-?\d+(?:\.\d+)?|true|false|"[^"]*"))*)\))?')
OLD = {c['name'] for c in json.load(open(sys.argv[2]))}
NEW = set(json.load(open(sys.argv[3])))
for prefix in sorted(set(f.rsplit('.', 2)[0] for f in glob.glob(sys.argv[1] + '/*.json'))):
    rows = []
    for f in glob.glob(prefix + '.*.json'):
        try: rows += [r['row'] for r in json.load(open(f)).get('rows', [])]
        except Exception as e: print('bad', f, e)
    use = collections.Counter(); kinds = collections.Counter(); gpt_turns = 0; with_cmd = 0; think = 0; docs_rows = 0
    system_docs = 0
    for r in rows:
        conv = r['conversations']
        text_all = ' '.join(t['value'] for t in conv)
        if 'COMMAND DOCS' in text_all: docs_rows += 1
        first = conv[0]['value'] if conv else ''
        if 'memory by summarizing' in first: kinds['memory_summary'] += 1
        elif 'Generate' in first and 'code' in first.lower() and 'javascript' in first.lower(): kinds['coding'] += 1
        else: kinds['conversation'] += 1
        for t in conv:
            if t['from'] != 'gpt': continue
            gpt_turns += 1
            v = t['value']
            if '<think>' in v: think += 1
            body = v.split('</think>')[-1]
            m = CMD_RE.search(body)
            if m:
                with_cmd += 1; use['!' + m.group(1)] += 1
    print(f'== {prefix.split("/")[-1]}: rows {len(rows)}, kinds {dict(kinds)}, rows containing "COMMAND DOCS": {docs_rows}, gpt turns {gpt_turns}, with <think> {think}, with command {with_cmd}')
    tot = sum(use.values())
    print('top commands used (share of command turns):')
    print('  ' + ', '.join(f'{k} {v} ({100*v/tot:.1f}%)' for k, v in use.most_common(40)))
    print('  not in 0cbe67b command set:', ', '.join(f'{k} {v}' for k, v in use.most_common() if k not in OLD))
    print('  in new Tier 1 set:', ', '.join(f'{k} {v}' for k, v in use.most_common() if k in NEW))
