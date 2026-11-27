"""Peer-message lines per self-prompt flush, from real Stage B runs (read-only).
lines seen by one agent = public chat lines of the other agents during the run (server_console.log);
flushes = self-prompt messages of that agent (non-empty decisions / assistant-turns-per-self-prompt from its histories).
Flag on (B, C) queues every public chat line of another player and flushes them at the next handleMessage."""
import json, glob, os, re, collections, sys
R = "<BENCH>/results/raw/stageB"
out = {}
for run in sorted(glob.glob(R + '/*_K*')):
    name = os.path.basename(run)
    if any(x in name for x in ('capture', 'smoke')): continue
    K = int(re.search(r'_K(\d+)', name).group(1))
    lines = collections.Counter()
    for l in open(run + '/server_console.log', errors='ignore'):
        m = re.search(r'<(agent_\d+)> (.*)', l)
        if m: lines[m.group(1)] += 1
    total = sum(lines.values())
    dec = collections.Counter(); sp = 0; asst = 0
    for f in glob.glob(run + '/mindcraft/agent_*.jsonl'):
        a = os.path.basename(f)[:-6]
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            if r['event'] == 'decision' and not r.get('empty'): dec[a] += 1
    for ag in glob.glob(run + '/bots/agent_*'):
        seqs = [json.load(open(f)) for f in glob.glob(ag + '/histories/*.json')]
        if os.path.exists(ag + '/memory.json'):
            m = json.load(open(ag + '/memory.json')); seqs.append(m.get('turns') or [])
        for s in seqs:
            for t in s:
                if t['role'] == 'assistant': asst += 1
                elif t['content'].startswith('You are self-prompting'): sp += 1
    per_sp = asst / max(sp, 1)
    seen = [total - lines.get(a, 0) for a in dec]
    flushes = [dec[a] / per_sp for a in dec]
    lpf = sum(seen) / max(sum(flushes), 1e-9)
    out[name] = {'K': K, 'chat_lines': total, 'decisions': sum(dec.values()), 'assistant_turns_per_self_prompt': round(per_sp, 2),
                 'peer_lines_per_flush': round(lpf, 1)}
    print(f"{name:22s} K={K:2d} chat={total:4d} dec={sum(dec.values()):4d} turns/selfprompt={per_sp:.2f} peer lines per flush={lpf:.1f}")
json.dump(out, open('peer_rates.json', 'w'), indent=1)
