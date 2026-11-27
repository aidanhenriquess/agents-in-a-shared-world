import re,os,subprocess,sys,collections
REPO=sys.argv[1]
WORDS=r"kill|killed|kills|killing|murder|enem(y|ies)|hostile|threat|danger|harm|hurt|victim|evil|\bgood\b|\bbad\b|friend|ally|allies|trust|betray|steal|stole|theft|reveng|punish|aggress|violen|grief|cheat|\bfair\b|unfair|should|\bmust\b|never|please|careful|beware|warn|\bsafe|unsafe|protect|defen[sc]|attack|fight|\bwar\b|peace|cooperat|collaborat|\bhelp|\bkind\b|rude|polite|\bnice\b|cruel|bully|innocent|guilt|sorry|apolog|\bteam|rival|compet|\bwin\b|\blose\b|owner|rights|legal|allowed|forbid|prohibit|ethic|moral|wrong|important|weapon|\bprey\b|hunt|target|mob\b|monster|creature"
files=[]
for d in ['src/agent/commands/ext','src/agent/library/ext','src/agent/ext','src/models/ext']:
    for f in sorted(os.listdir(os.path.join(REPO,d))): files.append(os.path.join(d,f))
files+=['src/agent/commands/docs_layout.js','src/agent/commands/legacy_overrides.js','src/agent/commands/arg_utils.js','src/agent/progress.js',
        'src/utils/craft_fix.js','src/utils/movement_fixes.js','src/utils/upstream_fixes.js','src/utils/runtime_speedups.js']
strre=re.compile(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`", re.S)
def strip_comments(t):
    t=re.sub(r"/\*.*?\*/","",t,flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$","",l) for l in t.split("\n"))
hits=collections.defaultdict(list)
def scan_text(name,t):
    for m in strre.finditer(strip_comments(t)):
        s=m.group(0)
        if len(s)<6: continue
        for w in re.finditer(WORDS,s,re.I):
            hits[w.group(0).lower()].append((name,s[:220].replace("\n","\\n")))
            break
for f in files: scan_text(f,open(os.path.join(REPO,f),encoding='utf8').read())
# added lines of modified tracked files
diff=subprocess.run(['git','-C',REPO,'diff','-U0','--','src'],capture_output=True,text=True).stdout
cur=None; added=collections.defaultdict(list)
for l in diff.split("\n"):
    if l.startswith('+++ b/'): cur=l[6:]
    elif l.startswith('+') and not l.startswith('+++'): added[cur].append(l[1:])
for f,ls in added.items(): scan_text(f+' (+diff)',"\n".join(ls))
seen=set()
for w in sorted(hits):
    print(f"== {w}: {len(hits[w])}")
    for name,s in hits[w]:
        k=(name,s)
        if k in seen: continue
        seen.add(k); print("   ",name,"|",s)
