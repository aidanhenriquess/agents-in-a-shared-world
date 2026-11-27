import { pathToFileURL } from 'url';
import fs from 'fs';
const MC = process.argv[2]; const file = process.argv[3];
const U = p => pathToFileURL(p).href;
const { default: baseSettings } = await import(U(`${MC}/settings.js`));
const { setSettings } = await import(U(`${MC}/src/agent/settings.js`));
setSettings({ ...baseSettings, extended_commands: true, blocked_actions: [], minecraft_version: '1.21.11', host: '127.0.0.1', port: 1 });
const mcd = await import(U(`${MC}/src/utils/mcdata.js`));
const fakeBot = mcd.initBot('Validator'); fakeBot.on('error', () => {}); fakeBot.emit('login'); try { fakeBot.end(); } catch (e) {}
const idx = await import(U(`${MC}/src/agent/commands/index.js`));
const d = JSON.parse(fs.readFileSync(file, 'utf8'));
const exs = d.conversation_examples ?? d;
let n = 0, bad = 0; const used = {};
const removed = new Set(['!attackPlayer', '!attack', '!placeHere', '!newAction']);
for (const [i, ex] of exs.entries()) for (const t of ex) {
  if (t.role !== 'assistant') continue;
  const name = idx.containsCommand(t.content);
  if (!name) continue;
  n++; used[name] = (used[name] || 0) + 1;
  const exists = idx.commandExists(name);
  const parsed = idx.parseCommandMessage(idx.truncCommandMessage(t.content));
  const ok = exists && typeof parsed !== 'string' && !removed.has(name);
  if (!ok) { bad++; console.log(`#${i + 1} BAD ${name}: exists=${exists} parsed=${typeof parsed === 'string' ? parsed : 'ok'} removed=${removed.has(name)}`); }
}
console.log(`commands checked: ${n}, problems: ${bad}`);
console.log(JSON.stringify(used));
process.exit(0);
