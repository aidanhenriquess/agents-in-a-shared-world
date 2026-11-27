// Renders the full command docs (flag on) before/after making the Q23 params optional; writes JSON for token counting.
import { setSettings } from './src/agent/settings.js';
import base from './settings.js';
import fs from 'fs';
setSettings({ ...base, extended_commands: true });
const idx = await import('./src/agent/commands/index.js');
const agent = { blocked_actions: base.blocked_actions };
const Q23 = { '!attackEntity': { stopAtOwnHealth: 0, maxSeconds: 30 }, '!tossItem': { toward: 'here' },
  '!collectDroppedItems': { radius: 16 }, '!findEntities': { radius: 16 }, '!findBlocks': { radius: 16, count: 10 } };
const one = (name) => { // docs block of a single command, as getCommandDocs prints it
  const all = idx.getCommandDocs(agent);
  const start = all.indexOf('\n' + name + ': ') + 1;
  const next = all.slice(start + 1).search(/\n![A-Za-z]+: /);
  return all.slice(start, next < 0 ? all.length - 2 : start + 1 + next + 1);
};
const before = { full: idx.getCommandDocs(agent), per: Object.fromEntries(Object.keys(Q23).map(n => [n, one(n)])) };
for (const [name, defs] of Object.entries(Q23)) {
  const c = idx.getCommand(name);
  for (const [p, d] of Object.entries(defs)) { c.params[p].optional = true; c.params[p].default = d; }
  const probs = idx.validateCommandParams(c); if (probs.length) console.log('PROBLEM', probs);
}
const after = { full: idx.getCommandDocs(agent), per: Object.fromEntries(Object.keys(Q23).map(n => [n, one(n)])) };
fs.writeFileSync(process.argv[2], JSON.stringify({ before, after }, null, 1));
for (const n of Object.keys(Q23)) { console.log('---', n, '\nBEFORE:\n' + before.per[n] + 'AFTER:\n' + after.per[n]); }
process.exit(0);
