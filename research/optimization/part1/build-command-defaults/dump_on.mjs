// node dump_on.mjs <treeRoot> <out.json>: flag-on command docs (compact and full) for a fake agent
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const root = process.argv[2]; const u = p => pathToFileURL(path.join(root, p)).href;
const base = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...base, extended_commands: true });
const cmd = await import(u('src/agent/commands/index.js'));
const agent = { blocked_actions: base.blocked_actions || [], prompter: { profile: {} } };
const out = { compact: cmd.getCommandDocs(agent), full: cmd.getFullCommandDocs(agent) };
fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
process.exit(0);
