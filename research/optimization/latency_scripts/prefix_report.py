#!/usr/bin/env python3
"""Prompt-prefix stability per agent, from the mock server's request log (needs --log-bodies).

  python3 prefix_report.py <mock_requests.jsonl> [more.jsonl ...] [--tokenizer <tokenizer.json>] [--block 256]

For each conversation request: tokens of the rendered chat (ChatML), longest common prefix (LCP) with the same agent's
previous conversation request, the MLX-style reusable part (LCP rounded down to --block tokens; LM Studio's MLX engine
logged reuse in 256-token steps), the uncached remainder, and the prompt section where the two prompts first differ.
llama.cpp with this hybrid model reused nothing in the Stage B logs, so for andy42 "uncached" = total.
Uses the Qwen tokenizer when the `tokenizers` package and the tokenizer file exist, else chars / 3.6.
"""
import json
import os
import sys

MARKERS = ['*COMMAND DOCS', 'Your name is', 'YOUR CURRENT ASSIGNED GOAL', "Summarized memory", '\nSTATS', 'NEARBY_ENTITIES',
           'NEARBY_BLOCKS', '\nINVENTORY', 'Examples of how to respond', 'Conversation Begin:']


def pct(a, p):
    if not a:
        return None
    a = sorted(a)
    k = (len(a) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(a) - 1)
    return round(a[f] + (a[c] - a[f]) * (k - f), 1)


def render(messages):
    s = ''.join(f"<|im_start|>{m['role']}\n{m['content'] if isinstance(m['content'], str) else json.dumps(m['content'])}<|im_end|>\n" for m in messages)
    return s + '<|im_start|>assistant\n'


def section_at(text, pos):
    sys_end = text.find('<|im_end|>')
    if pos > sys_end >= 0:
        return 'turns (history)'
    best, best_i = 'intro', -1
    for m in MARKERS:
        i = text.find(m)
        if 0 <= i <= pos and i > best_i:
            best, best_i = m.strip(), i
    return best


def main():
    args = sys.argv[1:]
    tok_path = os.path.expanduser('~/.lmstudio/models/mc-bench/Qwen3.6-35B-A3B-MLX-4bit-fp16/tokenizer.json')
    block = 256
    if '--tokenizer' in args:
        i = args.index('--tokenizer'); tok_path = args[i + 1]; del args[i:i + 2]
    if '--block' in args:
        i = args.index('--block'); block = int(args[i + 1]); del args[i:i + 2]
    enc = None
    try:
        from tokenizers import Tokenizer
        if os.path.exists(tok_path):
            tk = Tokenizer.from_file(tok_path)
            enc = lambda s: tk.encode(s, add_special_tokens=False).ids
    except Exception:  # noqa: BLE001
        enc = None
    print(f"tokenizer: {'Qwen ' + tok_path if enc else 'chars/3.6 estimate'}; reuse block {block}")
    for path in args:
        recs = [json.loads(l) for l in open(path) if l.strip()]
        recs = [r for r in recs if r.get('messages') and r.get('purpose') == 'conversation' and not r.get('aborted')]
        recs.sort(key=lambda r: r['t'])
        prev = {}
        tot, lcp_l, unc, sections, turn_tok, sys_tok = [], [], [], {}, [], []
        for r in recs:
            text = render(r['messages'])
            ids = enc(text) if enc else None
            ntok = len(ids) if ids is not None else round(len(text) / 3.6)
            sys_text = render(r['messages'][:1])
            sys_n = len(enc(sys_text)) if enc else round(len(sys_text) / 3.6)
            p = prev.get(r['agent'])
            if p is not None:
                ptext, pids = p
                n = min(len(text), len(ptext)); i = 0
                while i < n and text[i] == ptext[i]:
                    i += 1
                if ids is not None:
                    m = min(len(ids), len(pids)); j = 0
                    while j < m and ids[j] == pids[j]:
                        j += 1
                else:
                    j = round(i / 3.6)
                cached = (j // block) * block
                tot.append(ntok); lcp_l.append(j); unc.append(ntok - cached)
                sys_tok.append(sys_n); turn_tok.append(ntok - sys_n)
                sec = section_at(text, i)
                sections[sec] = sections.get(sec, 0) + 1
            prev[r['agent']] = (text, ids)
        n = len(tot)
        print(f"== {path}")
        if not n:
            print('   no consecutive conversation requests with bodies (start the mock with --log-bodies)')
            continue
        print(f"   calls={n} prompt_tok p50={pct(tot,50)} p90={pct(tot,90)} | system p50={pct(sys_tok,50)} turns p50={pct(turn_tok,50)} p90={pct(turn_tok,90)}")
        print(f"   LCP with own previous call p50={pct(lcp_l,50)} | MLX uncached (block {block}) p50={pct(unc,50)} p90={pct(unc,90)} mean={sum(unc)/n:.0f}"
              f" | llama.cpp (no reuse) mean={sum(tot)/n:.0f}")
        print('   first difference in: ' + ', '.join(f"{k} {v / n:.0%}" for k, v in sorted(sections.items(), key=lambda kv: -kv[1])))


if __name__ == '__main__':
    main()
