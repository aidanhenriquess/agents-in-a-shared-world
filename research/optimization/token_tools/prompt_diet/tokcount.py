"""usage: python tokcount.py file [file...]  -> Qwen/Andy BPE token count of each file (raw text, no template).
With --docs: also per-command breakdown (lines starting with '!')."""
import sys, os, re
sys.path.insert(0, '<BENCH>/research/optimization/token_tools')
from tok import count
args = [a for a in sys.argv[1:] if not a.startswith('--')]
for f in args:
    t = open(f).read()
    print(f'{count(t):6d} tok {len(t):6d} chars  {f}')
    if '--docs' in sys.argv:
        blocks = re.split(r'\n(?=!\w)', t)
        rows = sorted(((count(b), b.split('(')[0].split(':')[0][:30]) for b in blocks), reverse=True)
        print('  ', ', '.join(f'{n} {k}' for k, n in [(r[1], r[0]) for r in rows]))
