// usage: node docs_on.mjs <repoRoot> <true|false> <out.txt> [layout]
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (u) => { throw new Error('network blocked: ' + u); };
const [root, ext, outFile, layout] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
const s = { ...rootSettings, allow_insecure_coding: false };
if (ext === 'true') s.extended_commands = true;
if (layout) s.command_docs_layout = layout;
setSettings(s);
const cmd = await import(u('src/agent/commands/index.js'));
const agent = { blocked_actions: s.blocked_actions || [] };
fs.writeFileSync(outFile, cmd.getCommandDocs(agent));
console.log(outFile, cmd.getCommandDocs(agent).length);
process.exit(0);
