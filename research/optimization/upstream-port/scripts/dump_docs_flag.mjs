// usage: node dump_docs_flag.mjs <repoRoot> <on|off> <outFile>
// Dumps command docs, skill docs and mode docs with extended_commands on or off.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const [root, flag, outFile] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const base = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...base, extended_commands: flag === 'on' });
const cmd = await import(u('src/agent/commands/index.js'));
const lib = await import(u('src/agent/library/index.js'));
const modes = await import(u('src/agent/modes.js'));
const agent = { blocked_actions: base.blocked_actions || [], prompter: { getInitModes: () => null }, bot: {} };
modes.initModes(agent);
const out = { cmdDocs: cmd.getCommandDocs(agent), skillDocs: await lib.getSkillDocs(), modeDocs: agent.bot.modes.getDocs(), modeMini: agent.bot.modes.getMiniDocs(),
  skillNames: Object.keys(lib.getSkillNamespaces().skills).sort(), worldNames: Object.keys(lib.getSkillNamespaces().world).sort() };
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(outFile, out.cmdDocs.length, out.skillDocs.length, out.skillNames.length);
process.exit(0);
