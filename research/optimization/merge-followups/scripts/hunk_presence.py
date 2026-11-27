# Checks, hunk by hunk, whether a unified diff's added lines are present in a tree (stripped-line match, in order).
import sys, re, os
def parse(path):
    files=[]; cur=None; h=None
    for line in open(path, encoding='utf-8', errors='replace'):
        line=line.rstrip('\n')
        if line.startswith('+++ '):
            name=line[4:].split('\t')[0]
            name=re.sub(r'^b/','',name)
            cur={'file':name,'hunks':[]}; files.append(cur); h=None; continue
        if line.startswith('--- ') : continue
        if line.startswith('diff ') or line.startswith('index ') or line.startswith('new file') : continue
        m=re.match(r'^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)',line)
        if m and cur is not None:
            h={'hdr':line,'lines':[]}; cur['hunks'].append(h); continue
        if h is not None and line[:1] in '+- ':
            h['lines'].append(line)
    return files
tree=sys.argv[1]
for p in sys.argv[2:]:
    print('==', os.path.basename(p))
    for f in parse(p):
        fp=os.path.join(tree,f['file'])
        if not os.path.exists(fp):
            print('  MISSING FILE', f['file']); continue
        cur=[l.strip() for l in open(fp,encoding='utf-8',errors='replace').read().split('\n')]
        curset=cur
        for i,h in enumerate(f['hunks']):
            adds=[l[1:].strip() for l in h['lines'] if l.startswith('+') and l[1:].strip()]
            rems=[l[1:].strip() for l in h['lines'] if l.startswith('-') and l[1:].strip()]
            # in-order presence
            pos=0; missing=[]
            for a in adds:
                try:
                    pos=cur.index(a,pos)+1
                except ValueError:
                    if a in cur: missing.append(('out-of-order',a))
                    else: missing.append(('absent',a))
            remain=[r for r in rems if r in cur and r not in adds]
            status='OK' if not missing else 'DIFF'
            print(f"  {f['file']} hunk {i+1} {h['hdr'][:40]} adds={len(adds)} {status}" + (f" removed-still-present={len(remain)}" if remain else ''))
            for k,a in missing[:6]: print('     ',k,':',a[:150])
            for r in remain[:3]: print('      still-present-removed:', r[:150])
