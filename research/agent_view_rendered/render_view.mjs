// Offline render of the neutral agent view (no network, no file writes in the repo).
// Run from a folder without keys.json (keys.js reads ./keys.json): node render_view.mjs <mindcraft-ce root> <out dir>
// Writes render.json (everything, with the effective settings) and the readable files of research/agent_view_rendered/.
import path from 'path';
import fs from 'fs';
import { pathToFileURL } from 'url';
import { EventEmitter } from 'events';

const [root, outDir] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const BENCH = path.dirname(root);
const u = (p) => pathToFileURL(path.join(root, p)).href;
process.env.ANTHROPIC_API_KEY = 'offline-render-not-a-key';
delete process.env.BENCH_LOG_DIR;

const bench = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const api = JSON.parse(fs.readFileSync(path.join(BENCH, 'research/optimization/overnight/api_models.json'), 'utf8'));
const spec = api.models.haiku55_high_cache_noex;
const rootSettings = (await import(u('settings.js'))).default;
const merged = { ...rootSettings, ...bench.mindcraft.settings_overrides, extended_commands: true, ...spec.on_settings,
    chat_ingame: false, observer_names: ['ObserverName'] };
const settingsMod = await import(u('src/agent/settings.js'));
settingsMod.setSettings({ ...merged, host: '127.0.0.1', port: 1 });
const settings = settingsMod.default;

const origErr = console.error; console.error = () => {};
const mcdata = await import(u('src/utils/mcdata.js'));
const offline = mcdata.initBot('render_offline');
offline.on('error', () => {});
offline.emit('login');
const Vec3 = (await import(u('node_modules/vec3/index.js'))).default;
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const { Examples } = await import(u('src/utils/examples.js'));
const { initModes } = await import(u('src/agent/modes.js'));
const { Claude } = await import(u('src/models/claude.js'));
const { formatQueuedMessages, QUEUE_HEADER } = await import(u('src/agent/ext/chat_routing.js'));
const view = await import(u('src/agent/ext/agent_view.js'));
console.error = origErr;

// profile as the kit builds it: BENCH/profiles/qwen36/agent_01.json, model block replaced, name drawn (here Emily)
const prof = JSON.parse(fs.readFileSync(path.join(BENCH, 'profiles/qwen36/agent_01.json'), 'utf8'));
prof.name = 'Emily';
prof.model = { api: spec.api, model: spec.identifier, params: structuredClone(spec.params) };
delete prof.embedding;
const defaults = JSON.parse(fs.readFileSync(path.join(root, 'profiles/defaults/_default.json'), 'utf8'));
const base = JSON.parse(fs.readFileSync(path.join(root, 'profiles/defaults/assistant.json'), 'utf8'));
for (const k in defaults) if (base[k] === undefined) base[k] = defaults[k];
for (const k in base) if (prof[k] === undefined) prof[k] = base[k];

const bot = new EventEmitter();
bot.username = 'Emily';
bot.entity = { position: new Vec3(10.5, 64, -3.5), height: 1.8 };
bot.game = { gameMode: 'survival', dimension: 'overworld' };
bot.health = 20; bot.food = 20; bot.rainState = 0; bot.thunderState = 0;
bot.time = { timeOfDay: 1200, age: 5000 };
const plainsId = Object.values(mcdata.getAllBiomes()).find(b => b.name === 'plains')?.id ?? 1;
bot.world = { getBiome: () => plainsId };
bot.blockAt = (p) => ({ name: p.y < 64 ? 'grass_block' : 'air', position: p, metadata: 0 });
bot.findBlocks = () => [new Vec3(10, 63, -4), new Vec3(11, 63, -4)];
bot.entities = {
    7: { id: 7, type: 'player', username: 'Kenji', name: 'player', position: new Vec3(20.5, 64, -3.5), metadata: {} },
    8: { id: 8, type: 'player', username: 'Sofia', name: 'player', position: new Vec3(13.5, 64, 2.5), metadata: {} },
    9: { id: 9, type: 'animal', name: 'cow', position: new Vec3(12.5, 64, -1.5), metadata: {} },
};
bot.players = { Emily: { username: 'Emily' }, Kenji: { username: 'Kenji', entity: bot.entities[7] }, Sofia: { username: 'Sofia', entity: bot.entities[8] },
    Mateo: { username: 'Mateo' } };
bot.inventory = { slots: new Array(46).fill(null), findInventoryItem: () => null, emptySlotCount: () => 36 };
bot.inventory.slots[36] = { name: 'oak_log', count: 3 };
bot.nearestEntity = () => null;

const agent = {
    name: 'Emily', bot, blocked_actions: settings.blocked_actions,
    history: { memory: '' },
    self_prompter: { isStopped: () => false, prompt: bench.mindcraft.self_prompt },
    actions: { currentActionLabel: '', executing: false },
    isIdle() { return true; },
    npc: {}, task: { task_id: null },
};
agent.prompter = { profile: prof, getInitModes: () => prof.modes };
initModes(agent);

const claude = new Claude(spec.identifier, null, structuredClone(spec.params));
const mode = settings.conversation_examples ?? 'similar';
const examples = new Examples(null, settings.num_examples, mode);
await examples.load([]);
const fake = { agent, profile: prof, chat_model: claude, convo_examples: examples,
    skill_libary: { getRelevantSkillDocs: async () => '' } };
fake.replaceStrings = Prompter.prototype.replaceStrings;

const tpl = Prompter.prototype._conversingTemplate.call(fake);
const queued = formatQueuedMessages([
    { channel: 'chat', username: 'Kenji', message: 'hi, I am Kenji' },
    { channel: 'whisper', username: 'Sofia', message: 'meet at the tree?' }], { header: QUEUE_HEADER, logPointer: true });
const turnsA = [{ role: 'system', content: view.TURN_PROMPT }];
const turnsB = [
    { role: 'system', content: view.TURN_PROMPT },
    { role: 'assistant', content: '!collectBlocks("oak_log", 3)' },
    // as agent.js _commandResultEntry builds it: the result, the behaviour log of the turn, the queued messages
    { role: 'system', content: view.resultEntry('Action output:\nCollected 3 oak_log blocks. Inventory change: oak_log x3.') +
        '\n\nRecent behaviors log: \n' + view.modeLine('self_defense', 'zombie') + '\n\n' + queued },
    { role: 'assistant', content: '!sendMessage("all", "hi Kenji, I am Emily")' },
    { role: 'system', content: view.resultEntry('Sent message to public chat.') },
    { role: 'system', content: view.TURN_PROMPT },
];
const out = { settings_effective: merged, template: tpl };
for (const [name, turns] of [['first_turn', turnsA], ['later_turn', turnsB]]) {
    const sys = await Prompter.prototype._renderConversing.call(fake, tpl, turns);
    const body = claude.buildRequest(claude._formatTurns(turns), sys);
    out[name] = { system_text: String(sys), request: body.body ?? body };
}
out.command_docs_compact = cmd.getCommandDocs(agent);
out.command_docs_full = cmd.getFullCommandDocs(agent);
out.visible_commands = cmd.getCommandNames().filter(n => cmd.commandExists(n) && !agent.blocked_actions.includes(n));
out.stats = await cmd.getCommand('!stats').perform(agent);
out.entities = await cmd.getCommand('!entities').perform(agent);
out.modes_docs = await cmd.getCommand('!modes').perform(agent);
out.list_players = await cmd.getCommand('!listPlayers').perform(agent);
const memTpl = view.neutralMemoryTemplate();
agent.history.memory = 'Wood near spawn. Kenji is east.';
out.memory_prompt = await Prompter.prototype.replaceStrings.call(fake, memTpl, null, null, turnsB);
fs.writeFileSync(path.join(outDir, 'render.json'), JSON.stringify(out, null, 2));
// readable files: every block of the request in order, with its role and cache breakpoint
const blocks = (body) => {
    const parts = [];
    for (const b of body.system) parts.push(`===== system${b.cache_control ? ' (cached: cache_control ' + b.cache_control.type + ')' : ''} =====\n${b.text}`);
    for (const m of body.messages) {
        const content = typeof m.content === 'string' ? [{ text: m.content }] : m.content;
        for (const b of content) parts.push(`===== ${m.role}${b.cache_control ? ' (cache breakpoint)' : ''} =====\n${b.text}`);
    }
    return parts.join('\n\n') + '\n';
};
const head = (name) => `Rendered offline from mindcraft-ce (extended_commands on, the study's settings: bench.config.json settings_overrides, api_models.json haiku55_high_cache_noex, chat_ingame false), ${name}. Names Emily (this player), Kenji and Sofia (nearby), Mateo (online, not nearby). Request settings: ${JSON.stringify({ model: out.first_turn.request.model, output_config: out.first_turn.request.output_config, thinking: out.first_turn.request.thinking, max_tokens: out.first_turn.request.max_tokens })}\n\n`;
fs.writeFileSync(path.join(outDir, 'prompt_first_turn.txt'), head('first turn') + blocks(out.first_turn.request));
fs.writeFileSync(path.join(outDir, 'prompt_later_turn.txt'), head('a later turn (after two commands, with a behaviour line and queued messages)') + blocks(out.later_turn.request));
fs.writeFileSync(path.join(outDir, 'request_first_turn.json'), JSON.stringify(out.first_turn.request, null, 2) + '\n');
fs.writeFileSync(path.join(outDir, 'request_later_turn.json'), JSON.stringify(out.later_turn.request, null, 2) + '\n');
fs.writeFileSync(path.join(outDir, 'command_docs_compact.txt'), out.command_docs_compact);
fs.writeFileSync(path.join(outDir, 'command_docs_full.txt'), out.command_docs_full);
fs.writeFileSync(path.join(outDir, 'memory_summary_prompt.txt'), out.memory_prompt + '\n');
fs.writeFileSync(path.join(outDir, 'command_outputs.txt'), ['!stats', out.stats, '!entities', out.entities, '!modes', out.modes_docs, '!listPlayers', out.list_players]
    .map((x, i) => i % 2 === 0 ? `===== ${x} =====` : x).join('\n') + '\n');
try { offline.end(); } catch {}
console.log('ok');
process.exit(0);
