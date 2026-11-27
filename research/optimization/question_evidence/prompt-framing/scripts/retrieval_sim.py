"""Word-overlap (Mindcraft's fallback retriever) simulation of which 2 examples each real history window would get.
Real bench runs used nomic embeddings (not runnable here: no local models); the current-set result is compared with the
logged embedding picks to show how far the proxy is from the real retriever."""
import json, glob, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokcount import stringify, example_block
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
from tok import count
R = "<BENCH>/results/raw/stageB"
def windows_of(seq, max_messages=15, chunk=5):
    turns = []; wins = []
    for t in seq:
        if t['role'] == 'assistant' and turns: wins.append(list(turns))
        turns.append(t)
        if len(turns) >= max_messages:
            del turns[:chunk]
            while turns and turns[0]['role'] == 'assistant': turns.pop(0)
    return wins
def turns_to_text(turns):
    out = ''
    for t in turns:
        if t['role'] != 'assistant':
            c = t['content']; i = c.find(':')
            out += c[i + 1:].strip() + '\n'
    return out.strip()
def words(t): return re.sub(r'[^a-zA-Z ]', '', t).lower().split(' ')
def overlap(a, b):
    w1, w2 = words(a), words(b)
    inter = [w for w in w1 if w in w2]
    return len(inter) / (len(w1) + len(w2) - len(inter))
def load(p):
    d = json.load(open(p)); return d['conversation_examples'] if isinstance(d, dict) else d
sets = {'current': load(sys.argv[1]), 'draft': load(sys.argv[2])}
self_prompt = "You are a player in this Minecraft world. Play the game."
res = {}
for model in ('qwen36', 'andy42'):
    wins = []
    for run in sorted(glob.glob(f"{R}/{model}_K*")):
        if 'capture' in run or 'smoke' in run: continue
        for ag in sorted(glob.glob(run + '/bots/agent_*')):
            for f in sorted(glob.glob(ag + '/histories/*.json')):
                wins += windows_of(json.load(open(f)))
    for name, exs in sets.items():
        texts = [turns_to_text(e) for e in exs]
        freq = collections.Counter(); toks = []
        for w in wins:
            q = turns_to_text(w)
            order = sorted(range(len(exs)), key=lambda i: -overlap(q, texts[i]))  # Python sort is stable, like JS
            sel = order[:2]
            for i in sel: freq[i] += 1
            toks.append(count(example_block([exs[i] for i in sel])))
        n = len(wins)
        res[(model, name)] = (n, sum(toks) / n, [(i + 1, exs[i][0]['content'][:60].replace('\n', ' '), round(100 * c / n, 1)) for i, c in freq.most_common(8)])
for (model, name), (n, mt, top) in res.items():
    print(f"== {model} {name}: windows {n}, mean example-block tokens {mt:.0f}")
    for t in top: print('   ', t)
