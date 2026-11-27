import json, sys
sys.path.insert(0, '<BENCH>/research/optimization/token_tools')
from tok import count
d = json.load(open(sys.argv[1]))
b, a = d['before'], d['after']
print('full docs (flag on, all commands):', count(b['full']), '->', count(a['full']), 'delta', count(a['full']) - count(b['full']), '| chars', len(b['full']), '->', len(a['full']))
for n in b['per']:
    print(f"{n:22s} docs {count(b['per'][n]):4d} -> {count(a['per'][n]):4d}  delta {count(a['per'][n]) - count(b['per'][n]):+d}")
calls = [('!attackEntity("zombie", 0, 30)', '!attackEntity("zombie")'), ('!attackEntity("agent_03", 6, 60)', '!attackEntity("agent_03", 6, 60)'),
         ('!tossItem("bread", "3", "here")', '!tossItem("bread", "3")'), ('!tossItem("bread", "3", "agent_02")', '!tossItem("bread", "3", "agent_02")'),
         ('!collectDroppedItems("*", 16)', '!collectDroppedItems("*")'), ('!findEntities("cow", 16)', '!findEntities("cow")'),
         ('!findEntities("*", 32)', '!findEntities("*", 32)'), ('!findBlocks("oak_log", 16, 10)', '!findBlocks("oak_log")'),
         ('!findBlocks("iron_ore", 32, 5)', '!findBlocks("iron_ore", 32, 5)')]
for full, short in calls:
    print(f'{full:40s} {count(full):3d} tok  -> {short:36s} {count(short):3d} tok  saved {count(full) - count(short)}')
