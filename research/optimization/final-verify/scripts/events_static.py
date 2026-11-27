import re,sys,os,collections
def scan(root):
    ev=collections.defaultdict(set)
    for d,_,fs in os.walk(os.path.join(root,'src')):
        for f in fs:
            if not f.endswith('.js'): continue
            t=open(os.path.join(d,f),encoding='utf8').read()
            for m in re.finditer(r"benchLog\(\s*'([a-z_]+)'\s*,\s*\{([^;]*?)\}\s*\)", t, re.S):
                keys=tuple(sorted(set(re.findall(r"(?:^|[,{]\s*)(\.\.\.[A-Za-z_()]+|[A-Za-z_]+)\s*(?=[:,]|$)", m.group(2)))))
                ev[m.group(1)].add((os.path.relpath(os.path.join(d,f),root),keys))
            for m in re.finditer(r"benchLog\(\s*'([a-z_]+)'\s*\)", t): ev[m.group(1)].add((f,()))
            for m in re.finditer(r"\blog\(\s*'([a-z_]+)'", t): ev['(via log) '+m.group(1)].add((os.path.relpath(os.path.join(d,f),root),()))
    return ev
a=scan(sys.argv[1]); b=scan(sys.argv[2])
print('events in base:',sorted(a)); print('events in now :',sorted(b))
print('missing in now:',sorted(set(a)-set(b))); print('new in now:',sorted(set(b)-set(a)))
for e in sorted(set(a)&set(b)):
    ka={k for _,k in a[e]}; kb={k for _,k in b[e]}
    if not ka<=kb: print('FIELDS CHANGED',e,'base',ka,'now',kb)
