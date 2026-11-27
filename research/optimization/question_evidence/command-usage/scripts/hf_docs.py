# Which command names are listed in the COMMAND DOCS of sampled Andy training rows (untrusted data; parsed only).
import json, glob, re, sys, collections
OLD = {c['name'] for c in json.load(open(sys.argv[2]))}
NEW_ONLY = set(json.load(open(sys.argv[3]))) - OLD
for prefix in sorted(set(f.rsplit('.', 2)[0] for f in glob.glob(sys.argv[1] + '/*.json'))):
    rows = []
    for f in glob.glob(prefix + '.*.json'):
        try: rows += [r['row'] for r in json.load(open(f)).get('rows', [])]
        except Exception: pass
    sets = collections.Counter(); listed = collections.Counter(); n = 0; desc_variants = collections.defaultdict(collections.Counter)
    for r in rows:
        t = ' '.join(x['value'] for x in r['conversations'])
        i = t.find('COMMAND DOCS')
        if i < 0: continue
        docs = t[i:i + 20000]
        end = docs.find('\n*\n'); docs = docs[:end] if end > 0 else docs
        names = re.findall(r'^(![A-Za-z]+): (.*)$', docs, re.M)
        if not names: continue
        n += 1
        s = frozenset(x[0] for x in names)
        sets[len(s)] += 1
        for nm, d in names:
            listed[nm] += 1; desc_variants[nm][d[:200]] += 1
    print(f'== {prefix.split("/")[-1]}: rows with parsed docs {n}; number of commands listed per row: {sorted(sets.items())}')
    print('  listed in >=1 row but not in 0cbe67b:', sorted(set(listed) - OLD))
    print('  0cbe67b commands never listed:', sorted(OLD - set(listed)))
    print('  Tier 1 names listed:', sorted(set(listed) & NEW_ONLY))
    print('  % of doc rows listing each 0cbe67b command (lowest 12):', sorted(((round(100*listed[c]/n), c) for c in OLD))[:12])
    multi = {k: len(v) for k, v in desc_variants.items() if len(v) > 1}
    print('  commands with >1 description variant:', sorted(multi.items(), key=lambda x: -x[1])[:15])
    for k in ('!goToCoordinates', '!collectBlocks', '!viewChest', '!attack'):
        print('   ', k, [(v, d[:110]) for d, v in desc_variants[k].most_common(3)])
