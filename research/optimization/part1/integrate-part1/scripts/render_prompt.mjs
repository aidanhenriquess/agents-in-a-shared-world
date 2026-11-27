// usage: node render_prompt.mjs <repoRoot> <extended:true|false> <profileJson> <outFile>
// Renders the full conversing prompt (no network: no embedding model, word-overlap example selection;
// !stats/!entities/!nearbyBlocks/!inventory output stubbed identically for every tree) for several
// message histories, plus the command docs, and writes them as JSON.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const [root, extArg, profilePath, outFile] = process.argv.slice(2);
// no network at all (hard rule 8: nothing may reach LM Studio at 127.0.0.1:1234)
globalThis.fetch = async (u) => { throw new Error('network blocked in render_prompt.mjs: ' + u); };
const u = p => pathToFileURL(path.join(root, p)).href;
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
const benchOverrides = { minecraft_version: '1.21.11', host: 'localhost', port: 25565, auth: 'offline', base_profile: 'assistant',
  load_memory: false, init_message: '', only_chat_with: [], allow_insecure_coding: false, allow_vision: false, speak: false,
  render_bot_view: false, auto_open_ui: false, log_all_prompts: false };
const s = { ...rootSettings, ...benchOverrides };
if (extArg === 'true') s.extended_commands = true;
setSettings(s);
const cmd = await import(u('src/agent/commands/index.js'));
for (const name of ['!stats', '!entities', '!nearbyBlocks', '!inventory'])
  cmd.getCommand(name).perform = () => `<${name} output>`;
const { Prompter } = await import(u('src/models/prompter.js'));
const profile = JSON.parse(fs.readFileSync(profilePath, 'utf8'));
const agent = {
  name: profile.name, blocked_actions: s.blocked_actions || [],
  history: { memory: 'MEMORY_TEXT' },
  self_prompter: { isStopped: () => false, prompt: 'You are a player in this Minecraft world. Play the game.' },
  actions: { currentActionLabel: '' }, npc: {}, task: { task_id: null },
};
const p = new Prompter(agent, profile);
p.embedding_model = null;
p.skill_libary.initSkillLibrary = async () => {};
await p.initExamples();
const histories = {
  zombie: [{ role: 'user', content: 'hanky: kill that zombie!' }],
  trade: [{ role: 'user', content: "zorro_34: Hey let's trade. What do you have?" }],
  convo: [{ role: 'user', content: 'john_goodman: Hey John, talk to terrance and build a house' }],
  self: [{ role: 'system', content: "You are self-prompting with the goal: 'Play the game.'. Respond:" }],
  attack_player: [{ role: 'user', content: 'bob: attack the player alice' }],
};
const out = { cmdDocs: cmd.getCommandDocs(agent), prompts: {}, examples_count: p.convo_examples.examples.length };
for (const [k, h] of Object.entries(histories))
  out.prompts[k] = await p.replaceStrings(p.profile.conversing, h, p.convo_examples);
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(outFile, 'examples', out.examples_count, 'docs chars', out.cmdDocs.length,
  Object.fromEntries(Object.entries(out.prompts).map(([k, v]) => [k, v.length])));
process.exit(0);
