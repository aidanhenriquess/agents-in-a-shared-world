"""Extract from a live run (convo_requests.jsonl): each scripted step's command and the turn that followed it in the
agent's history (its result), the persona lines of the system prompts, the example blocks, and whether the static
prefix stayed the same across calls.  usage: python3 analyze_live.py <outDir>"""
import json, re, sys, collections
out = sys.argv[1]
reqs = [json.loads(l) for l in open(f'{out}/convo_requests.jsonl')]
by_agent = collections.defaultdict(list)
for r in reqs:
    by_agent[r['agent']].append(r)
results = {}
for agent, rs in by_agent.items():
    for r in rs:
        msgs = r['messages']
        for i, m in enumerate(msgs):
            if m['role'] != 'assistant':
                continue
            t = re.search(r'\[(a\d)-(\d+)\] (.*)', m['content'], re.S)
            if not t or i + 1 >= len(msgs):
                continue
            key = (agent, int(t.group(2)))
            if key not in results:
                results[key] = (t.group(3), msgs[i + 1]['content'])
print('==== command results')
for (agent, step), (c, res) in sorted(results.items()):
    print(f'--- {agent} step {step}: {c}\n{res}\n')
print('==== system prompts')
for agent, rs in by_agent.items():
    systems = [r['messages'][0]['content'] for r in rs]
    first = systems[0]
    print(f'--- {agent}: {len(systems)} conversation requests, model {rs[0].get("model")}')
    print('first 2 lines:', json.dumps(first.split('\n')[:1]))
    i = first.find('Your name is')
    j = first.find("Summarized memory:")
    print('persona/rules line:', json.dumps(first[first.find('\n', first.find('Your name is') if i >= 0 else 0):j][:700]))
    # static prefix: up to the first occurrence of "YOUR CURRENT ASSIGNED GOAL" / $SELF_PROMPT position
    def prefix(s):
        k = s.find('YOUR CURRENT ASSIGNED GOAL')
        return s[:k] if k >= 0 else s[:s.find('Summarized memory')]
    pre = set(prefix(s) for s in systems)
    print('distinct static prefixes (up to the goal line):', len(pre), 'chars', [len(p) for p in pre])
    for word in ['friendly', 'refuse', 'extremely important', 'AI Minecraft bot', 'robot', 'converse with players',
                 '!startConversation', '!endConversation', '!newAction', '(optional']:
        n = sum(word in s for s in systems)
        if n:
            print(f'  !! "{word}" in {n} system prompts')
    ex_firsts = collections.Counter()
    for s in systems:
        k = s.find('Examples of how to respond:')
        if k < 0:
            continue
        block = s[k:s.find('Conversation Begin:', k)]
        for mm in re.finditer(r'Example \d+:\n(.*)', block):
            ex_firsts[mm.group(1)[:90]] += 1
    print('example first lines seen:')
    for e, n in ex_firsts.most_common():
        print(f'  {n:3d}  {e}')
