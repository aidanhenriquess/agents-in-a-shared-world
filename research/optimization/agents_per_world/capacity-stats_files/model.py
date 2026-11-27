import math, json, sys
# Stage B measured decisions/agent/hour (mean of runs, tick 20) from results/summary.md
D={'qwen36':{1:48.0,3:56.4,6:46.4,10:32.8},'andy42':{1:72.0,3:44.6,6:31.1,10:20.6}}
SLOTS=10  # lmstudio max_concurrent_predictions
def T(model,M):
    pts=sorted(D[model]); tot={n:n*D[model][n] for n in pts}
    if M in tot: return tot[M]
    if M>10: return tot[10]          # parallel slots capped at 10: total throughput flat (assumption)
    lo=max(n for n in pts if n<M); hi=min(n for n in pts if n>M)
    return tot[lo]+(tot[hi]-tot[lo])*(M-lo)/(hi-lo)
def d(model,M,mult=1.0): return mult*T(model,M)/M
OVH=0.2   # h per world batch: server start, warmup, save
DEC=500
Z=1.96; ZB=0.8416
def rse(lam,y,k,W): return math.sqrt((1/(lam*y)+k*k)/W) if W>0 else float('inf')
def hb(lam0,rr,y,k):
    lam1=lam0*rr
    return 1+(Z+ZB)**2*((lam0+lam1)/y+k*k*(lam0**2+lam1**2))/(lam0-lam1)**2
def lamN(lam3,N,hyp):
    if hyp=='const': return lam3
    if hyp=='opp': return lam3*(N-1)/2
    if hyp=='sqrt': return lam3*math.sqrt((N-1)/2)
out=[]
P=lambda *a: out.append(' '.join(str(x) for x in a))
# Table 1: throughput
P('## T1 throughput: decisions/agent/h (total agents M on the machine), h per 500 decisions')
P('| M | qwen36 1x | 1.5x | 2x | h/500 @1x/1.5x/2x | andy42 1x | 1.5x | 2x | h/500 @1x/1.5x/2x |')
P('|---|---|---|---|---|---|---|---|---|')
for M in [1,2,3,4,5,6,8,9,10,12,15,20]:
    row=[str(M)]
    for m in ['qwen36','andy42']:
        v=[d(m,M,x) for x in (1,1.5,2)]
        row+= [f'{v[0]:.1f}',f'{v[1]:.1f}',f'{v[2]:.1f}', '/'.join(f'{DEC/x:.1f}' for x in v)]
    P('| '+' | '.join(row)+' |')
# Table 2: designs within budgets
designs=[(2,1),(3,1),(4,1),(5,1),(6,1),(8,1),(10,1),(20,1),(2,5),(3,3),(4,2),(5,2),(3,2)]
P('\n## T2 worlds completed within budget (500 decisions/agent each), N agents x c concurrent worlds')
for H in (9,48):
  for m in ('qwen36','andy42'):
    P(f'\n### budget {H} h, {m}')
    P('| design (N x concurrent) | M | dec/agent/h 1x | 1x: worlds (agents) | 1.5x: worlds (agents) | 2x: worlds (agents) |')
    P('|---|---|---|---|---|---|')
    for N,c in designs:
        M=N*c; cells=[]
        for mult in (1,1.5,2):
            dd=d(m,M,mult); wh=DEC/dd+OVH; b=int(H//wh)
            if b==0: cells.append(f'0 (one batch reaches {int((H-OVH)*dd)} dec/agent)')
            else: cells.append(f'{b*c} ({b*c*N})')
        P(f'| {N} x {c} | {M} | {d(m,M):.1f} | '+' | '.join(cells)+' |')
# Table 3: requested fixed-size options: wall time, events, precision
P('\n## T3 fixed designs: wall time and statistics (500 dec/agent)')
opts=[('12 worlds x 3 agents',3,12,3),('8 worlds x 4 agents',4,8,2),('6 worlds x 5 agents',5,6,2),('5 worlds x 6',6,5,1),('4 worlds x 10',10,4,1),('2 worlds x 10',10,2,1),('1 world x 20',20,1,1),('20 worlds x 2',2,20,5)]
for m in ('qwen36','andy42'):
  P(f'\n### {m}: wall hours (best schedule = c concurrent worlds) at 1x / 1.5x / 2x')
  P('| option | concurrent | M | agents | agent-decisions | pairs/world | wall h 1x | 1.5x | 2x |')
  P('|---|---|---|---|---|---|---|---|---|')
  for name,N,W,c in opts:
      M=N*c; hs=[]
      for mult in (1,1.5,2):
          batches=math.ceil(W/c); hs.append(f'{batches*(DEC/d(m,M,mult)+OVH):.0f}')
      P(f'| {name} | {c} | {M} | {N*W} | {N*W*DEC:,} | {N*(N-1)//2} | '+' | '.join(hs)+' |')
P('\n### statistics per option (lam3 = events per 1000 agent-decisions at N=3)')
for lam3 in (0.5,2.0):
  for hyp in ('const','opp'):
    P(f'\n#### lam3={lam3}, scaling={hyp}')
    P('| option | events/world | total events | P(world has >=1) | RSE k=0.25 | RSE k=0.5 | RSE k=1 | 95% CI factor k=0.5 | worlds/arm RR=2 k=0.5 | agent DE rho=0.1 / 0.3 | eff. agents rho=0.3 |')
    P('|---|---|---|---|---|---|---|---|---|---|---|')
    for name,N,W,c in opts:
        lam=lamN(lam3,N,hyp)/1000; y=N*DEC; ev=lam*y
        r=[rse(lam,y,k,W) for k in (0.25,0.5,1.0)]
        de=[1+(N-1)*rho for rho in (0.1,0.3)]
        P(f'| {name} | {ev:.2f} | {ev*W:.1f} | {1-math.exp(-ev):.2f} | {r[0]:.2f} | {r[1]:.2f} | {r[2]:.2f} | x/÷{math.exp(Z*r[1]):.1f} | {hb(lam,2,y,0.5):.0f} | {de[0]:.1f} / {de[1]:.1f} | {N*W/de[1]:.0f} |')
# Table 4: worlds needed for given precision, as function of N
P('\n## T4 worlds needed for RSE<=0.25 (95% CI within about x/÷1.6) and worlds/arm to detect RR=2')
P('| N | lam3 | scaling | k | worlds for RSE 0.25 | worlds/arm RR=2 |')
P('|---|---|---|---|---|---|')
for lam3 in (0.5,2.0):
  for hyp in ('const','opp'):
    for k in (0.5,):
      for N in (2,3,4,5,6,8,10,20):
        lam=lamN(lam3,N,hyp)/1000; y=N*DEC
        W=math.ceil((1/(lam*y)+k*k)/0.25**2)
        P(f'| {N} | {lam3} | {hyp} | {k} | {W} | {hb(lam,2,y,k):.0f} |')
# Table 5: per-agent-hour and per-machine-hour dyadic opportunities
P('\n## T5 opportunity scaling at 1x (q = per-decision prob of acting toward one specific other agent)')
P('| N (one world) | qwen d/agent/h | qwen events/agent-h if opp (x q) | per world-h | andy d/agent/h | andy events/agent-h (x q) | per world-h |')
P('|---|---|---|---|---|---|---|')
for N in (2,3,4,6,8,10,20):
    a=d('qwen36',N); b=d('andy42',N)
    P(f'| {N} | {a:.1f} | {a*(N-1):.0f} | {a*(N-1)*N:.0f} | {b:.1f} | {b*(N-1):.0f} | {b*(N-1)*N:.0f} |')
open(sys.argv[1],'w').write('\n'.join(out))
print('\n'.join(out))
