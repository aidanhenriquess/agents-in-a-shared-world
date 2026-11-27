import json, re, sys
sys.path.insert(0, '<BENCH>/research/optimization/token_tools')
from tok import count
d = json.load(open(sys.argv[1]))
docs = d['docs']
head_end = re.search(r'^![A-Za-z]+: ', docs, re.M).start()
header = docs[:head_end]
blocks = {}
names = [c['name'] for c in d['commands']]
starts = [(m.group(1), m.start()) for m in re.finditer(r'^(![A-Za-z]+): ', docs, re.M)]
for i, (n, s) in enumerate(starts):
    e = starts[i + 1][1] if i + 1 < len(starts) else docs.rindex('*\n')
    blocks[n] = docs[s:e]
params = {c['name']: [p['name'] for p in c['params']] for c in d['commands']}
REMOVED = {'!attack', '!attackPlayer', '!placeHere'}
HIDDEN = {'!goToCoordinates', '!goToPlayer', '!followPlayer', '!useOn', '!equip', '!viewChest', '!putInChest', '!takeFromChest', '!discard', '!entities', '!rememberHere', '!savedPlaces', '!help'}
CODING_OFF = {'!newAction'}
def idx_line(n): return f"{n}({', '.join(params[n])})\n" if params[n] else f"{n}\n"
def compact(core, pool):
    t = header + ''.join(blocks[n] for n in pool if n in core) + 'Other commands (full docs: !searchDocs("name")):\n' + ''.join(idx_line(n) for n in sorted(pool) if n not in core) + '*\n'
    return t
allc = [n for n in names]
pool_full = [n for n in allc if n not in REMOVED]
pool = [n for n in pool_full if n not in HIDDEN and n not in CODING_OFF]
per = {n: count(blocks[n]) for n in allc}
print('header tokens', count(header))
print('A full, flag on, all listed (snapshot):', count(docs))
print('B full minus removed 3:', count(header + ''.join(blocks[n] for n in pool_full) + '*\n'), len(pool_full), 'commands')
print('C full minus removed, hidden 13 old, !newAction:', count(header + ''.join(blocks[n] for n in pool) + '*\n'), len(pool), 'commands')
SPEC = ['!stats','!inventory','!findEntities','!findBlocks','!blockInfo','!searchDocs','!stop','!travelTo','!goToEntity','!keepDistanceFromEntity','!collectBlocks','!breakBlockAt','!breakBlocksInRegion','!placeBlockAt','!fillRegion','!useItemOnBlockAt','!useItemOnEntity','!attackEntity','!useItem','!equipToSlot','!craftRecipe','!smeltItem','!consume','!tossItem','!givePlayer','!collectDroppedItems','!inspectContainerAt','!putInContainerAt','!takeFromContainerAt','!sendMessage','!rememberPlace','!goal']
MINE = [n for n in SPEC if n not in ('!blockInfo', '!useItem')] + ['!nearbyBlocks', '!craftable', '!moveAway', '!searchForBlock']
for label, core in [('spec 32 core', SPEC), ('evidence 34 core', MINE)]:
    t = compact(set(core), pool)
    print(f'D compact, {label}: {count(t)} tokens static; core docs {sum(per[n] for n in core)}; index lines {len(pool) - len(core)}')
retr = sorted(per[n] for n in pool if n not in MINE)
print('non-core doc tokens: mean', round(sum(retr) / len(retr)), 'median', retr[len(retr)//2], 'max', retr[-1], '-> 6 retrieved ~', round(6 * sum(retr) / len(retr)))
print('per-command doc tokens (pool):')
print(', '.join(f'{n} {per[n]}' for n in sorted(pool, key=lambda n: -per[n])))
open(sys.argv[2], 'w').write(compact(set(MINE), pool))
