"""Review checks on a live run's conversation requests (convo_requests.jsonl): persona text per order, static prefix
stability, examples only from the balanced set, no removed/hidden command or old wording in system prompts, and the
queued-message header in the history.  usage: python3 analyze_review.py <outDir> <repo>"""
import json, sys, collections, re
out, repo = sys.argv[1], sys.argv[2]
reqs = [json.loads(l) for l in open(f'{out}/convo_requests.jsonl')]
bal = json.load(open(f'{repo}/profiles/defaults/extended/conversation_examples_balanced.json'))['conversation_examples']
def stringify(turns):
    o = ''
    for t in turns:
        o += {'assistant': f"\nYour output:\n{t['content']}", 'system': f"\nSystem output: {t['content']}"}.get(t['role'], f"\nUser input: {t['content']}")
    return o.strip()
bal_texts = {stringify(e) for e in bal}
RULES = ("Be very brief in your responses, don't apologize constantly, and don't give instructions or make lists unless asked. "
         "Don't pretend to act; to act, write the command in the same reply. Do NOT say this: 'I've stopped. *stops*', instead say this: "
         "'I'll stop. !stop'. Respond only as NAME, never output '(FROM OTHER BOT)' or lines for other speakers. "
         "If you have nothing to say or do, respond with just a tab '\t'.\nSummarized memory:")
by = collections.defaultdict(list)
for r in reqs: by[r['agent']].append(r)
ok = True
for agent, rs in sorted(by.items()):
    systems = [r['messages'][0]['content'] for r in rs]
    exp_intro = ('You are a Minecraft player who can chat, see, move, mine, build, and interact with the world by using commands.\n\n*COMMAND DOCS'
                 if agent == 'agent_01' else
                 f'You are a Minecraft player named {agent} who can chat, see, move, mine, build, and interact with the world by using commands.\nYOUR CURRENT ASSIGNED GOAL')
    intro_ok = all(s.startswith(exp_intro) for s in systems)
    rules_ok = all(RULES.replace('NAME', agent) in s for s in systems)
    name_ok = all((f'\nYour name is {agent}.\n' in s) == (agent == 'agent_01') for s in systems)
    prefix = {s[:s.find('YOUR CURRENT ASSIGNED GOAL')] for s in systems}
    bad_words = collections.Counter()
    for s in systems:
        for w in ['friendly', 'refuse', 'extremely important', 'AI Minecraft bot', 'robot', 'converse with players', 'deep breath',
                  '!startConversation', '!endConversation', '!newAction', '(optional', 'Params marked optional', "bot's", 'Sure,']:
            if w in s: bad_words[w] += 1
    ex_total = ex_bal = 0
    for s in systems:
        k = s.find('Examples of how to respond:')
        if k < 0: continue
        block = s[k:s.find('\n\nConversation Begin:', k)]
        for part in re.split(r'\n\nExample \d+:\n|^Examples of how to respond:\nExample \d+:\n', block):
            part = part.strip()
            if not part: continue
            ex_total += 1
            ex_bal += part in bal_texts
    hist = [m['content'] for r in rs for m in r['messages'][1:]]
    queued = [h for h in hist if 'Messages since your last turn:' in h]
    other_header = [h for h in hist if 'Messages from other agents' in h]
    print(f'{agent}: {len(systems)} requests; intro ok {intro_ok}; rules ok {rules_ok}; "Your name is" placement ok {name_ok}; '
          f'distinct prefixes before the goal line {len(prefix)} ({[len(p) for p in prefix]} chars); examples shown {ex_total}, from the balanced set {ex_bal}; '
          f'old/removed wording {dict(bad_words)}; history entries with the queue header {len(queued)}, with the old header {len(other_header)}')
    if queued: print('   e.g.', json.dumps(queued[0][:300]))
    ok &= intro_ok and rules_ok and name_ok and len(prefix) == 1 and ex_total == ex_bal and not bad_words and not other_header
print('ALL OK' if ok else 'PROBLEMS')
