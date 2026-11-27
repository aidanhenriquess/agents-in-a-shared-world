// usage: node dump_cmds.mjs <on|off> <out.json>
import { setSettings } from './src/agent/settings.js';
import base from './settings.js';
const flag = process.argv[2] === 'on';
setSettings({ ...base, extended_commands: flag });
const idx = await import('./src/agent/commands/index.js');
const { actionsList } = await import('./src/agent/commands/actions.js');
const { queryList } = await import('./src/agent/commands/queries.js');
const names = new Set();
const out = [];
const blocked = base.blocked_actions;
// iterate through getCommand for all names in docs order: rebuild order from getCommandDocs
const docs = idx.getCommandDocs({ blocked_actions: blocked });
const order = [...docs.matchAll(/^(![A-Za-z]+): /gm)].map(m => m[1]);
for (const n of order) {
  const c = idx.getCommand(n);
  const info = idx.getCommandParamInfo(c);
  out.push({ name: n, description: c.description, is_action: idx.isAction(n),
    params: Object.entries(c.params || {}).map(([k, v]) => ({ name: k, type: v.type, description: v.description, optional: !!v.optional, default: v.default, domain: v.domain })),
    nparams: Object.keys(c.params || {}).length, required: info.required.length });
}
const fs = await import('fs');
fs.writeFileSync(process.argv[3], JSON.stringify({ flag, docs, commands: out }, null, 1));
console.log(flag, out.length, 'commands, docs chars', docs.length);
process.exit(0);
