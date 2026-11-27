// Does the flag-on unreadable-args text survive the agent's truncCommandMessage step (agent.js:400)? No LLM, no server.
import path from 'path'; import { pathToFileURL } from 'url';
const root = process.argv[2];
const u = p => pathToFileURL(path.join(root, p)).href;
const base = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...base, extended_commands: true });
const cmd = await import(u('src/agent/commands/index.js'));
for (const msg of ["!collectBlocks('stone', 2)", "Next. !collectBlocks(stone, 2)"]) {
  const trunc = cmd.truncCommandMessage(msg);
  console.log(JSON.stringify({ msg, trunc, parse_full: cmd.parseCommandMessage(msg), parse_after_trunc: cmd.parseCommandMessage(trunc) }));
}
process.exit(0);
