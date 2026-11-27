// Draft check (not applied): every command call in a profile's conversation_examples must name an existing,
// non-blocked command and parse with the real parser. Run from a Mindcraft checkout:
//   node validate_examples.mjs <profile.json> [on|off]     (on|off = settings.extended_commands)
// Exit code 1 if any example call is invalid. Found 7 invalid calls in profiles/defaults/_default.json (2026-11-23).
import path from 'path';
import fs from 'fs';
import { pathToFileURL } from 'url';
const ROOT = process.cwd();
const U = p => pathToFileURL(path.join(ROOT, p)).href;
const { default: base } = await import(U('settings.js'));
const { setSettings } = await import(U('src/agent/settings.js'));
setSettings({ ...base, minecraft_version: '1.21.11', host: '127.0.0.1', port: 1, auth: 'offline', extended_commands: process.argv[3] === 'on' });
const mcdata = await import(U('src/utils/mcdata.js'));
const bot = mcdata.initBot('examples_check'); bot.on('error', () => {}); bot.emit('login'); // loads minecraft-data only
const idx = await import(U('src/agent/commands/index.js'));
idx.blacklistCommands(base.blocked_actions || []);
const profile = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
let bad = 0, calls = 0;
(profile.conversation_examples || []).forEach((example, i) => example.forEach(turn => {
    if (turn.role !== 'assistant' || typeof turn.content !== 'string') return;
    const name = idx.containsCommand(turn.content);
    if (!name) return;
    calls++;
    const problem = !idx.commandExists(name) ? `${name} does not exist` : (typeof idx.parseCommandMessage(turn.content) === 'string' ? idx.parseCommandMessage(turn.content) : null);
    if (problem) { bad++; console.log(`example ${i}: ${problem}  <- ${turn.content.slice(-70)}`); }
}));
console.log(`${calls} example calls checked, ${bad} invalid`);
try { bot.end(); } catch {}
process.exit(bad ? 1 : 0);
