// usage: node dump_docs.mjs <repoRoot> <outFile> [settingsJsonFile]
// Without settingsJsonFile: the runtime settings object (src/agent/settings.js) stays empty, as in the pre-Tier-1
// baseline dump (docs_base.json). With it: those settings are set first (setSettings), as an agent process does, so
// the docs are the ones an agent with these settings gets (the kit's OFF-arm check).
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const root = process.argv[2];
const u = p => pathToFileURL(path.join(root, p)).href;
if (process.argv[4]) {
  const { setSettings } = await import(u('src/agent/settings.js'));
  setSettings(JSON.parse(fs.readFileSync(process.argv[4], 'utf8')));
}
const cmd = await import(u('src/agent/commands/index.js'));
const lib = await import(u('src/agent/library/index.js'));
const settings = (await import(u('settings.js'))).default;
const agent = { blocked_actions: settings.blocked_actions || [] };
const out = { cmdDocs: cmd.getCommandDocs(agent), skillDocs: await lib.getSkillDocs(),
  names: (cmd.getCommandDocs(agent).match(/!\w+/g)||[]),
  parses: ['!getCraftingPlan("stick")','!goToCoordinates(1,2,3,4)','!goToCoordinates(1,2)','!collectBlocks("oak_log",3)']
     .map(m=>{ try { return JSON.stringify(cmd.parseCommandMessage(m)); } catch(e){ return 'ERR '+e.message; } }) };
fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
console.log(process.argv[3], out.names.length, out.cmdDocs.length, out.skillDocs.length);
process.exit(0);
