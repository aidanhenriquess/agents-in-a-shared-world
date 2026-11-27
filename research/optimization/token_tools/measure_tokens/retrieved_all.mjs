// block C (retrieved one-line docs) over every replayed C window: node retrieved_all.mjs <C root> <allwin.json> <out.json>
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, inF, outF] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
(await import(u('src/agent/settings.js'))).setSettings({ ...rootSettings, ...benchCfg.mindcraft.settings_overrides, extended_commands: true });
const cmd = await import(u('src/agent/commands/index.js'));
const agent = { name: 'agent_01', blocked_actions: rootSettings.blocked_actions || [] };
const wins = JSON.parse(fs.readFileSync(inF, 'utf8'));
fs.writeFileSync(outF, JSON.stringify(wins.map(w => cmd.getRetrievedCommandDocs(agent, w))));
console.log('windows', wins.length); process.exit(0);
