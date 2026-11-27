// usage: node docs_dump.mjs <repoRoot> <on|off> <outPrefix>
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const [root, flag, outPrefix] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const settingsMod = await import(u('src/agent/settings.js'));
const merged = { ...rootSettings, ...benchCfg.mindcraft.settings_overrides };
if (flag === 'on') merged.extended_commands = true; else delete merged.extended_commands;
settingsMod.setSettings(merged);
const cmd = await import(u('src/agent/commands/index.js'));
const agent = { blocked_actions: merged.blocked_actions || [], prompter: { profile: {} } };
fs.writeFileSync(outPrefix + '_compact.txt', cmd.getCommandDocs(agent));
fs.writeFileSync(outPrefix + '_full.txt', cmd.getFullCommandDocs(agent));
console.log('blocked', JSON.stringify(agent.blocked_actions));
process.exit(0);
