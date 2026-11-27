// Compare skill docs and command docs between REPO and the code copy (flag off and on).
import { pathToFileURL } from 'url';
const [dir, ext] = [process.argv[2], process.argv[3] === 'on'];
const U = p => pathToFileURL(p).href;
const { setSettings } = await import(U(`${dir}/src/agent/settings.js`));
const { default: base } = await import(U(`${dir}/settings.js`));
setSettings({ ...base, extended_commands: ext });
const lib = await import(U(`${dir}/src/agent/library/index.js`));
const cmd = await import(U(`${dir}/src/agent/commands/index.js`));
const docs = lib.getSkillDocs().join('\n---\n');
const cdocs = cmd.getCommandDocs({ blocked_actions: [], name: 'X' });
const crypto = await import('crypto');
console.log(JSON.stringify({ skillDocs: crypto.createHash('sha256').update(docs).digest('hex').slice(0, 16), skillLen: docs.length, cmdDocs: crypto.createHash('sha256').update(cdocs).digest('hex').slice(0, 16), cmdLen: cdocs.length }));
process.exit(0);
