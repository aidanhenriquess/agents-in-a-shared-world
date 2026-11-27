// usage (from a scratch cwd; History/Prompter write ./bots/<name>/):
//   node render_req.mjs <treeRoot> <true|false|absent> <profileJson> <out.json>
// Drives the tree's own History + Prompter + LMStudio.sendRequest end to end and captures the exact chat-completions
// body that would go to LM Studio (the client's create() is replaced; no network at all). Histories of length
// 1..32 are built with History.add (15/5 rule -> memory-summary requests are captured too), then promptConvo is
// called; bot_responder is called once. State queries return fixed text (no bot).
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (u) => { throw new Error('network blocked: ' + u); };
const [root, ext, profilePath, outFile, settingsFile] = process.argv.slice(2);  // ext 'file': overrides from settingsFile
process.env.BENCH_CONTEXT_TOKENS = '16384'; process.env.BENCH_CHARS_PER_TOKEN_FLOOR = '3.0';
delete process.env.BENCH_LOG_DIR;
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
const s = ext === 'file' ? { ...rootSettings, ...JSON.parse(fs.readFileSync(settingsFile, 'utf8')) }
                         : { ...rootSettings, ...benchCfg.mindcraft.settings_overrides };
if (ext === 'file') { /* settings exactly as given */ }
else if (ext === 'true') { s.extended_commands = true; s.embedding_cache = false; s.background_summaries = false; }
else if (ext === 'false') s.extended_commands = false;
else delete s.extended_commands;
setSettings(s);
const cmd = await import(u('src/agent/commands/index.js'));
const STATE = {
  '!stats': 'STATS\n- Position: x: 10.50, y: 64.00, z: -3.50\n- Gamemode: survival\n- Health: 20 / 20\n- Hunger: 20 / 20\n- Biome: plains\n- Weather: Clear\n- Time: Morning- Current Action: Idle\n- Nearby Human Players: None.\n- Nearby Bot Players: agent_02, agent_03\nAgent Modes:\n- self_preservation(ON)\n- unstuck(ON)\n- cowardice(OFF)\n- self_defense(ON)\n- hunting(OFF)\n- item_collecting(ON)\n- torch_placing(ON)\n- elbow_room(ON)\n- idle_staring(ON)\n- cheat(OFF)',
  '!entities': '\nNEARBY_ENTITIES\n- entity: sheep\n- entity: item',
  '!nearbyBlocks': '\nNEARBY_BLOCKS\n- grass_block\n- dirt\n- oak_log\n- oak_leaves\n- stone\n- Block Below: grass_block\n- Block at Legs: air\n- Block at Head: air\n- First Solid Block Above Head: none',
  '!inventory': '\nINVENTORY\n- oak_log: 3\n- oak_planks: 4\n- stick: 2\nWEARING: Nothing\n',
};
for (const [n, t] of Object.entries(STATE)) cmd.getCommand(n).perform = async () => t;
const { Prompter } = await import(u('src/models/prompter.js'));
const { History } = await import(u('src/agent/history.js'));
const profile = JSON.parse(fs.readFileSync(profilePath, 'utf8'));
const captured = [];
let counter = 0;
const stubClient = { chat: { completions: { create: async (pack) => {
  const body = JSON.parse(JSON.stringify(pack));
  const sys0 = String(body.messages?.[0]?.content ?? '');
  const kind = /Update your memory|summar/i.test(sys0) && !sys0.includes('Conversation Begin') ? 'memory' : 'other';
  captured.push({ n: counter++, body });
  const content = kind === 'memory' ? `MEMORY_SUMMARY_${counter}` : `ok !stats`;
  return { choices: [{ message: { content }, finish_reason: 'stop' }], usage: { prompt_tokens: 1, completion_tokens: 1 } };
} } }, embeddings: { create: async () => { throw new Error('no embeddings'); } } };

const agent = {
  name: profile.name, blocked_actions: s.blocked_actions || [],
  self_prompter: { isStopped: () => false, prompt: benchCfg.mindcraft.self_prompt },
  actions: { currentActionLabel: '' }, npc: {}, task: { task_id: null }, bot: {}, last_sender: null,
};
const p = new Prompter(agent, profile);
agent.prompter = p;
p.embedding_model = null;
if (p.skill_libary) p.skill_libary.initSkillLibrary = async () => {};
await p.initExamples();
p.chat_model.openai = stubClient;                    // flag off: the client sendRequest uses
if (ext === 'true' && typeof p.chat_model._chatClient === 'function') p.chat_model._chatClient = () => stubClient;

const SCRIPT = [
  ['system', "You are self-prompting with the goal: 'You are a player in this Minecraft world. Play the game.'. Your next response MUST contain a command with this syntax: !commandName. Respond:"],
  [profile.name, "Let me look around. !nearbyBlocks"],
  ['system', 'NEARBY_BLOCKS\n- grass_block\n- oak_log\n- stone'],
  [profile.name, 'Collecting wood. !collectBlocks("oak_log", 4)'],
  ['system', 'Action output:\nCollected 4 oak_log.'],
  ['agent_02', 'hey, want to trade some cobblestone for logs?'],
  [profile.name, 'Sure! !givePlayer("agent_02", "oak_log", 2)'],
  ['system', 'Action output:\nYou have reached agent_02.\nDiscarded 2 oak_log.'],
  ['hanky', 'kill that zombie!'],
  [profile.name, '!craftRecipe("crafting_table", 1)'],
  ['system', 'Action output:\nSuccessfully crafted crafting_table, you now have 1 crafting_table.'],
  [profile.name, '!smeltItem("raw_iron", 3)'],
  ['system', "Action output:\nYou do not have enough raw_iron to smelt."],
  ['agent_03', '(FROM OTHER BOT) where are you? I found iron at 100, 60, 20'],
  [profile.name, 'On my way! !goToCoordinates(100, 60, 20, 2)'],
  ['system', 'Action output:\nYou have reached at 100, 60, 20.'],
  ['system', "You are self-prompting with the goal: 'Play the game.'. Respond:"],
  [profile.name, '!searchForBlock("iron_ore", 32)'],
  ['system', 'Action output:\nFound iron_ore at (101, 58, 22).\nYou have reached at 101, 58, 22.'],
  [profile.name, '!collectBlocks("iron_ore", 3)'],
  ['system', 'Action output:\nDon\'t have right tools to harvest iron_ore.'],
  ['john_goodman', 'Hey John, talk to terrance and build a house'],
  [profile.name, '!startConversation("terrance", "hi")'],
  ['system', 'Error: terrance is not a bot that can be talked to.'],
  [profile.name, '\t'],
  ['zorro_34', "Hey let's trade. What do you have? !inventory"],
  [profile.name, "I've got logs and planks."],
  ['system', 'Code output:\n!!Code threw exception!! Error: Took too long'],
  [profile.name, '!moveAway(5)'],
  ['system', 'Action output:\nMoved away from nearest entity to (110, 64, 20).'],
  ['agent_02', 'thanks for the logs'],
  [profile.name, 'np!'],
];
const LENGTHS = [1, 2, 3, 5, 8, 11, 14, 15, 16, 20, 25, 32];
const out = { root, ext, profile: profilePath, convo: {}, all_requests: null };
for (const L of LENGTHS) {
  // fresh History per length; its 15/5 rule triggers summaries at 15, 25 ...
  const h = new History(agent); agent.history = h;
  for (const [name, content] of SCRIPT.slice(0, L)) await h.add(name, content);
  const start = captured.length;
  const res = await p.promptConvo(h.getHistory());
  out.convo[L] = { reply: res, memory: h.memory, n_turns: h.turns.length, requests: captured.slice(start).map(c => c.body) };
}
agent.history.getHistory = agent.history.getHistory.bind(agent.history);
const s0 = captured.length;
await p.promptShouldRespondToBot('agent_02: (FROM OTHER BOT) want to build together?');
out.bot_responder = captured.slice(s0).map(c => c.body);
out.all_requests = captured.map(c => c.body);
out.command_docs = cmd.getCommandDocs(agent);
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(outFile, 'requests', captured.length, 'lengths', LENGTHS.join(','));
process.exit(0);
