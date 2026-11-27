#!/usr/bin/env node
// Which prompt edits still let the loaded engine reuse its prompt cache? Renders this repo's real conversing prompt
// (stubbed game state) and measures time-to-first-token for variants of it. Each request is streamed and closed as
// soon as the first token arrives (no max_tokens cap; LM Studio stops generating when the request is closed).
//
//   node prefix_probe.mjs --repo <repoRoot> --extended true|false --profile <agent_01.json>
//        --url http://127.0.0.1:1234/v1 --model bench-qwen36 [--rounds 3] [--concurrent 10] [--out probe.json]
//
// Variants (each round starts from a fresh random salt at the very start, so nothing is cached from earlier rounds):
//   cold     salted prompt, first time                -> full prefill
//   repeat   identical to cold                         -> best case
//   append   cold + one more assistant/user turn       -> pure extension of the previous prompt
//   tail     last user message changed                 -> change at the very end
//   stats    a number inside $STATS changed            -> change where Mindcraft's per-call text starts
//   name     agent name line changed (after the docs)  -> change right after the static docs (static_first)
// With --concurrent N it then sends N cold prompts that share everything except the agent name at once
// (the "10 agents' prompts at once" check) and reports the wall time.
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
const URL_ = (a.url || 'http://127.0.0.1:1234/v1').replace(/\/$/, '');
const ROUNDS = Number(a.rounds ?? 3);
const u = p => pathToFileURL(path.join(REPO, p)).href;
process.chdir(fs.mkdtempSync(path.join(process.env.TMPDIR || '/tmp', 'probe-')));

const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
const s = { ...rootSettings, base_profile: 'assistant', allow_insecure_coding: false, allow_vision: false, log_all_prompts: false };
if (a.extended === 'true') s.extended_commands = true;
setSettings(s);
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
let statsNum = 31.93;
const STUB = {
    '!stats': () => `\nSTATS\n- Position: x: ${statsNum.toFixed(2)}, y: 64.00, z: 83.70\n- Gamemode: survival\n- Health: 20 / 20\n- Hunger: 20 / 20\n- Biome: forest\n- Weather: Clear\n- Time: Morning- Current Action: Idle\n- Nearby Human Players: None.\n- Nearby Bot Players: None.\nAgent Modes:\n- self_preservation(ON)\n- unstuck(ON)\n- cowardice(OFF)\n- self_defense(ON)\n- hunting(OFF)\n- item_collecting(ON)\n- torch_placing(ON)\n- elbow_room(ON)\n- idle_staring(ON)\n- cheat(OFF)\n`,
    '!entities': () => '\nNEARBY_ENTITIES\n- entities: 3 sheep(s)\n- entities: 1 cow(s)\n',
    '!nearbyBlocks': () => '\nNEARBY_BLOCKS\n- grass_block\n- leaf_litter\n- oak_leaves\n- dirt\n- oak_log\n- short_grass\n- gravel\n- stone\n- copper_ore\n- Block Below: grass_block\n- Block at Legs: air\n- Block at Head: air\n- First Solid Block Above Head: none\n',
    '!inventory': () => '\nINVENTORY\n- oak_log: 2\n- crafting_table: 1\nWEARING: Nothing\n',
};
for (const [k, f] of Object.entries(STUB)) { const c = cmd.getCommand(k); if (c) c.perform = f; }
const profile = JSON.parse(fs.readFileSync(a.profile, 'utf8'));
const agent = { name: profile.name || 'agent_01', blocked_actions: s.blocked_actions || [], history: { memory: '' },
    self_prompter: { isStopped: () => false, prompt: 'You are a player in this Minecraft world. Play the game.' },
    actions: { currentActionLabel: '' }, npc: {}, task: { task_id: null } };
const p = new Prompter(agent, profile);
p.embedding_model = null;                      // word-overlap example selection: no embedding calls
p.skill_libary.initSkillLibrary = async () => {};
await p.initExamples();
const turns = [
    { role: 'user', content: "SYSTEM: You are self-prompting with the goal: 'You are a player in this Minecraft world. Play the game.'. Your next response MUST contain a command with this syntax: !commandName. Respond:" },
    { role: 'assistant', content: 'Let me check what I can craft. !craftable' },
    { role: 'user', content: 'SYSTEM: CRAFTABLE_ITEMS\n- oak_planks' },
];
async function systemPrompt(name = agent.name) {
    agent.name = name;
    return await p.replaceStrings(p.profile.conversing, turns, p.convo_examples);
}

async function ttft(messages) {
    const t0 = Date.now();
    const ctrl = new AbortController();
    const r = await fetch(`${URL_}/chat/completions`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: ctrl.signal,
        body: JSON.stringify({ model: a.model, messages, stream: true, stream_options: { include_usage: true } }) });
    if (!r.ok) throw new Error(`HTTP ${r.status}: ${(await r.text()).slice(0, 200)}`);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        if (/"(content|reasoning_content|reasoning)":"[^"]/.test(buf)) { const t = (Date.now() - t0) / 1000; ctrl.abort(); return t; }
    }
    return (Date.now() - t0) / 1000;
}

const base = await systemPrompt();
const results = [];
for (let r = 0; r < ROUNDS; r++) {
    const salt = `[probe ${Date.now()}-${r}-${Math.random().toString(36).slice(2, 8)}]\n`;
    const sys = salt + base;
    const msgs = [{ role: 'system', content: sys }, ...turns];
    statsNum += 1.11;
    const sysStats = salt + await systemPrompt();
    const sysName = salt + (await systemPrompt('agent_99'));
    agent.name = profile.name || 'agent_01';
    const variants = [
        ['cold', msgs],
        ['repeat', msgs],
        ['append', [...msgs, { role: 'assistant', content: 'I can make planks. !craftRecipe("oak_planks", 1)' }, { role: 'user', content: 'SYSTEM: Action output:\nSuccessfully crafted oak_planks.' }]],
        ['tail', [...msgs.slice(0, -1), { role: 'user', content: 'SYSTEM: CRAFTABLE_ITEMS\n- oak_planks\n- stick' }]],
        ['stats', [{ role: 'system', content: sysStats }, ...turns]],
        ['name', [{ role: 'system', content: sysName }, ...turns]],
    ];
    const row = { round: r };
    for (const [k, m] of variants) row[k] = await ttft(m);
    results.push(row);
    console.log(`round ${r}: ` + Object.entries(row).filter(([k]) => k !== 'round').map(([k, v]) => `${k} ${v.toFixed(2)}s`).join('  '));
}
const med = k => { const v = results.map(x => x[k]).sort((x, y) => x - y); return v[Math.floor(v.length / 2)]; };
const summary = Object.fromEntries(['cold', 'repeat', 'append', 'tail', 'stats', 'name'].map(k => [k, +med(k).toFixed(3)]));
console.log('median TTFT (s):', summary, `| system prompt chars ${base.length}`);
let concurrent = null;
if (a.concurrent) {
    const n = Number(a.concurrent);
    const salt = `[probe-c ${Date.now()}]\n`;
    const prompts = [];
    for (let i = 0; i < n; i++) prompts.push([{ role: 'system', content: salt + await systemPrompt(`agent_${String(i + 1).padStart(2, '0')}`) }, ...turns]);
    const t0 = Date.now();
    const t = await Promise.all(prompts.map(m => ttft(m)));
    concurrent = { n, wall_s: (Date.now() - t0) / 1000, ttft_max: Math.max(...t), ttft_min: Math.min(...t) };
    console.log(`${n} cold prompts at once (shared prefix, different names): wall ${concurrent.wall_s.toFixed(2)}s, first-token ${concurrent.ttft_min.toFixed(2)}..${concurrent.ttft_max.toFixed(2)}s`);
}
if (a.out) fs.writeFileSync(a.out, JSON.stringify({ repo: REPO, extended: a.extended === 'true', model: a.model, rounds: results, median: summary, concurrent, system_chars: base.length }, null, 2));
process.exit(0);
