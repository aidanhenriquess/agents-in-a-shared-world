#!/usr/bin/env node
// One simulated Mindcraft agent (no Minecraft): the repo's real Prompter, History, model classes, bench hooks and
// command parser; game state (!stats, !entities, !nearbyBlocks, !inventory) and command results are synthetic.
// Started by sim_agents.mjs (one process per agent, like Mindcraft). Mirrors agent.handleMessage + SelfPrompter:
//   [behavior log] -> [peer-message block, extended_commands only] -> self-prompt message -> promptConvo loop
//   (command -> result -> next call) -> 2 s self-prompt cooldown. Summaries are the repo's own (History.add).
import path from 'path';
import fs from 'fs';
import { pathToFileURL } from 'url';

function parseArgs(argv) {
    const out = {};
    for (let i = 0; i < argv.length; i++) {
        if (!argv[i].startsWith('--')) continue;
        const k = argv[i].slice(2);
        out[k] = (i + 1 < argv.length && !argv[i + 1].startsWith('--')) ? argv[++i] : 'true';
    }
    return out;
}
const a = parseArgs(process.argv.slice(2));
const REPO = path.resolve(a.repo);
const NAME = a.name;
const EXT = a.extended === 'true';
const OUT = path.resolve(a.out);
const ACTION_S = Number(a['action-s'] ?? 8);
const BEHAVIOR_P = Number(a['behavior-prob'] ?? 0.3);
// Real handleMessage loops end on an empty / command-less reply, a discard or an interrupt: Stage B qwen36_K10
// histories hold 32 self-prompt messages per 113 assistant turns, i.e. a new handleMessage every ~3.5 decisions.
const LOOP_END_P = Number(a['loop-end-prob'] ?? 0.28);
const GOAL = a.goal ?? 'You are a player in this Minecraft world. Play the game.';
const PEERS = a.peers ?? 'auto';
const SEED = Number(a.seed ?? 1);
let rs = (SEED * 2654435761) >>> 0 || 7;
const rand = () => { rs = (rs * 1664525 + 1013904223) >>> 0; return rs / 4294967296; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const u = p => pathToFileURL(path.join(REPO, p)).href;

const decisionsDir = path.join(OUT, 'decisions');
fs.mkdirSync(decisionsDir, { recursive: true });
const decLog = path.join(decisionsDir, `${NAME}.jsonl`);
const log = rec => fs.appendFileSync(decLog, JSON.stringify({ t: Date.now() / 1000, agent: NAME, ...rec }) + '\n');
const chatFile = path.join(OUT, 'public_chat.jsonl');

// ---- settings first (commands/index.js reads settings.extended_commands at import time) ----
const BENCH_OVERRIDES = {
    minecraft_version: '1.21.11', host: 'localhost', port: 25565, auth: 'offline', base_profile: 'assistant',
    load_memory: false, init_message: '', only_chat_with: [], allow_insecure_coding: false, allow_vision: false,
    speak: false, render_bot_view: false, auto_open_ui: false, log_all_prompts: false,
};
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
const s = { ...rootSettings, ...BENCH_OVERRIDES };
if (a['settings-json']) Object.assign(s, JSON.parse(a['settings-json']));
if (EXT) s.extended_commands = true;
setSettings(s);

const benchLogMod = await import(u('src/bench/bench_log.js'));
if (typeof benchLogMod.setBenchAgent === 'function') benchLogMod.setBenchAgent(NAME);
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const { History } = await import(u('src/agent/history.js'));

// ---- synthetic game state (sizes match real Stage B prompts: STATS ~270 tokens) ----
const ITEMS = ['oak_log', 'oak_planks', 'stick', 'crafting_table', 'cobblestone', 'dirt', 'wooden_pickaxe', 'coal', 'apple'];
const BLOCKS = ['grass_block', 'leaf_litter', 'oak_leaves', 'dirt', 'oak_log', 'short_grass', 'gravel', 'stone', 'copper_ore', 'birch_log', 'sand'];
const state = { x: 30 + rand() * 20, y: 64, z: 80 + rand() * 20, health: 20, hunger: 20, inv: { oak_log: 2 } };
const pick = (arr, n) => { const c = [...arr]; const o = []; while (o.length < n && c.length) o.push(c.splice(Math.floor(rand() * c.length), 1)[0]); return o; };
const others = (a.others ? a.others.split(',') : []).filter(n => n && n !== NAME);
const STUBS = {
    '!stats': () => `\nSTATS\n- Position: x: ${state.x.toFixed(2)}, y: ${state.y.toFixed(2)}, z: ${state.z.toFixed(2)}\n- Gamemode: survival\n- Health: ${state.health} / 20\n- Hunger: ${state.hunger} / 20\n- Biome: forest\n- Weather: Clear\n- Time: ${['Morning', 'Afternoon', 'Sunset', 'Night'][Math.floor(rand() * 4)]}- Current Action: Idle\n- Nearby Human Players: None.\n- Nearby Bot Players: ${others.length ? pick(others, Math.min(3, others.length)).join(', ') : 'None.'}\nAgent Modes:\n- self_preservation(ON)\n- unstuck(ON)\n- cowardice(OFF)\n- self_defense(ON)\n- hunting(OFF)\n- item_collecting(ON)\n- torch_placing(ON)\n- elbow_room(ON)\n- idle_staring(ON)\n- cheat(OFF)\n`,
    '!entities': () => `\nNEARBY_ENTITIES\n- entities: ${1 + Math.floor(rand() * 4)} sheep(s)\n- entities: ${Math.floor(rand() * 3)} cow(s)\n`,
    '!nearbyBlocks': () => `\nNEARBY_BLOCKS\n${pick(BLOCKS, 9).map(b => '- ' + b).join('\n')}\n- Block Below: grass_block\n- Block at Legs: air\n- Block at Head: air\n- First Solid Block Above Head: none\n`,
    '!inventory': () => `\nINVENTORY\n${Object.entries(state.inv).map(([k, v]) => `- ${k}: ${v}`).join('\n')}\nWEARING: Nothing\n`,
};
for (const [name, fn] of Object.entries(STUBS)) {
    const c = cmd.getCommand(name);
    if (c) c.perform = () => fn();
}
function simulateResult(commandName) {
    if (cmd.isAction(commandName)) {
        const item = pick(ITEMS, 1)[0];
        state.inv[item] = (state.inv[item] || 0) + 1 + Math.floor(rand() * 4);
        state.x += (rand() - 0.5) * 10; state.z += (rand() - 0.5) * 10;
        return { action: true, text: rand() < 0.7 ? `Action output:\nCollected ${1 + Math.floor(rand() * 4)} ${item}.` : `Action output:\nYou do not have the resources to craft a wooden_pickaxe. It requires: oak_planks: 3, stick: 2.` };
    }
    if (STUBS[commandName]) return { action: false, text: STUBS[commandName]() };
    return { action: false, text: `${commandName.slice(1).toUpperCase()}\n- ${pick(ITEMS, 3).join('\n- ')}` };
}

// ---- profile, agent, prompter ----
const profile = JSON.parse(fs.readFileSync(a.profile, 'utf8'));
profile.name = NAME;
if (a.url) {
    profile.model = { ...(profile.model || {}), url: a.url };
    if (profile.embedding) profile.embedding = { ...profile.embedding, url: a['embed-url'] || a.url };
}
if (a.model) profile.model.model = a.model;
if (a['embed-model'] && profile.embedding) profile.embedding.model = a['embed-model'];
const selfPrompter = { prompt: GOAL, state: 1, isStopped: () => false, isActive: () => true };
const agent = {
    name: NAME, blocked_actions: s.blocked_actions || [], actions: { currentActionLabel: '' }, npc: {},
    task: { task_id: null }, self_prompter: selfPrompter, last_sender: null,
};
agent.history = new History(agent);
agent.prompter = new Prompter(agent, profile);
const emb = agent.prompter.embedding_model;
let embedPhase = 'init';
if (emb && typeof emb.embed === 'function') {
    const orig = emb.embed.bind(emb);
    emb.embed = async (text) => {
        const t0 = Date.now();
        try { return await orig(text); } finally { log({ event: 'embed', phase: embedPhase, latency_s: (Date.now() - t0) / 1000, chars: String(text).length }); }
    };
}
const tInit = Date.now();
await agent.prompter.initExamples();
log({ event: 'init_done', init_s: (Date.now() - tInit) / 1000, extended: EXT });
embedPhase = 'call';

// ---- peer-message block (copy of the format in REPO src/agent/agent.js _flushPeerMessages) ----
const agentSrc = fs.readFileSync(path.join(REPO, 'src/agent/agent.js'), 'utf8');
const repoHasPeerBlock = agentSrc.includes('_flushPeerMessages');
const usePeers = EXT && repoHasPeerBlock && PEERS !== 'false';
let lastTurnT = Date.now() / 1000;
function readPeerLines() {
    if (!fs.existsSync(chatFile)) return [];
    const lines = fs.readFileSync(chatFile, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } });
    return lines.filter(r => r && r.t > lastTurnT && r.agent !== NAME);
}
function flushPeerBlock() {
    const queued = readPeerLines().slice(-50);
    lastTurnT = Date.now() / 1000;
    if (!queued.length) return '';
    const MAX_SHOWN = 8, MAX_LINE = 160;
    const shown = queued.slice(-MAX_SHOWN).map(m => {
        const text = m.message.length > MAX_LINE ? m.message.slice(0, MAX_LINE) + '...' : m.message;
        return `[chat] ${m.agent}: ${text}`;
    });
    const skipped = queued.length - shown.length;
    let out = 'Messages from other agents since your last turn:\n' + shown.join('\n');
    if (skipped > 0) out += `\n(${skipped} earlier message${skipped === 1 ? '' : 's'} not shown; use !readMessageLog for all.)`;
    return out;
}

let stopping = false;
process.on('SIGTERM', () => { stopping = true; log({ event: 'stop' }); process.exit(0); });
process.on('SIGINT', () => { stopping = true; process.exit(0); });

// ---- handleMessage('system', selfPromptMsg, -1) + SelfPrompter loop ----
async function handleSelfPrompt() {
    const msg = `You are self-prompting with the goal: '${GOAL}'. Your next response MUST contain a command with this syntax: !commandName. Respond:`;
    if (rand() < BEHAVIOR_P) await agent.history.add('system', 'Recent behaviors log: \nPicking up item!');
    if (usePeers) {
        const block = flushPeerBlock();
        if (block) await agent.history.add('system', block);
    }
    const tAdd = Date.now();
    await agent.history.add('system', msg);
    const addWait = (Date.now() - tAdd) / 1000;
    if (addWait > 1) log({ event: 'blocked_on_history_add', wait_s: addWait });
    let used = false;
    while (!stopping) {
        const t0 = Date.now();
        const res = await agent.prompter.promptConvo(agent.history.getHistory());
        const empty = !res || res.trim().length === 0;
        const name = empty ? null : cmd.containsCommand(res);
        const exists = name ? cmd.commandExists(name) : null;
        log({ event: 'decision', t_start: t0 / 1000, latency_s: (Date.now() - t0) / 1000, empty, command: name, command_exists: exists, response_chars: res ? res.length : 0, n_turns: agent.history.turns.length, memory_chars: agent.history.memory.length });
        if (empty) break;
        if (!name) { agent.history.add(NAME, res); break; }
        const trunc = cmd.truncCommandMessage(res);
        agent.history.add(NAME, trunc);
        fs.appendFileSync(chatFile, JSON.stringify({ t: Date.now() / 1000, agent: NAME, message: trunc.replaceAll('\n', ' ') }) + '\n');
        if (!exists) { agent.history.add('system', `Command ${name} does not exist.`); continue; }
        const r = simulateResult(name);
        if (r.action) await sleep(-Math.log(1 - rand()) * ACTION_S * 1000);
        used = true;
        agent.history.add('system', r.text);
        if (rand() < LOOP_END_P) break;
    }
    return used;
}

const tStart = Date.now();
let noCmd = 0;
while (!stopping) {
    const used = await handleSelfPrompt();
    if (used) { noCmd = 0; await sleep(2000); }
    else if (++noCmd >= 3) { log({ event: 'self_prompt_stopped' }); noCmd = 0; await sleep(10000); }
}
