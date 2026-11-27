// Live mode tests: real Mindcraft agents (post-Tier-1 copy, extended_commands on, bench modes) driven by a stub model,
// plus a plain mineflayer "player" bot. Usage: node driver.mjs <run_name> <variant: bench|off>
import fs from 'fs';
import path from 'path';
import { spawn } from 'child_process';
import { createRequire } from 'module';

const S = '<SCRATCH>/opt/modes-audit';
const L = path.join(S, 'live');
const SERVER = path.join(S, 'server');
const require = createRequire(path.join(S, 'code', 'package.json'));
const mineflayer = require('mineflayer');
const Vec3 = require('vec3');

const RUN = process.argv[2] || 'run';
const VARIANT = process.argv[3] || 'bench';
const ONLY = (process.argv[4] || '').split(',').filter(Boolean);
const OUT = path.join(L, 'runs', RUN);
fs.mkdirSync(OUT, { recursive: true });
const LOGDIR = path.join(OUT, 'bench');
const STUB = 'http://127.0.0.1:46311';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const now = () => Date.now() / 1000;
const results = { run: RUN, variant: VARIANT, scenarios: {} };
const save = () => fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify(results, null, 1));
const note = (...a) => { const s = `[${new Date().toISOString().slice(11, 19)}] ` + a.join(' '); console.log(s); fs.appendFileSync(path.join(OUT, 'driver.log'), s + '\n'); };

// ---------- server console ----------
const CON = path.join(SERVER, 'console_in.txt');
const SOUT = path.join(SERVER, 'server_out.log');
function con(cmd) { fs.appendFileSync(CON, cmd + '\n'); }
async function conAll(cmds, gap = 120) { for (const c of cmds) { con(c); await sleep(gap); } }
async function query(cmd, rx, timeout = 4000) {
    const start = fs.statSync(SOUT).size;
    con(cmd);
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
        await sleep(150);
        const size = fs.statSync(SOUT).size;
        if (size > start) {
            const fd = fs.openSync(SOUT, 'r'); const buf = Buffer.alloc(size - start); fs.readSync(fd, buf, 0, buf.length, start); fs.closeSync(fd);
            const m = rx.exec(buf.toString().replace(/\x1b\[[0-9;]*m/g, ''));
            if (m) return m;
        }
    }
    return null;
}
async function health(name) { const m = await query(`data get entity ${name} Health`, new RegExp(`${name} has the following entity data: ([0-9.]+)f`)); return m ? parseFloat(m[1]) : null; }
async function food(name) { const m = await query(`data get entity ${name} foodLevel`, new RegExp(`${name} has the following entity data: (\\d+)`)); return m ? parseInt(m[1]) : null; }
async function pos(name) { const m = await query(`data get entity ${name} Pos`, new RegExp(`${name} has the following entity data: \\[([-0-9.]+)d, ([-0-9.]+)d, ([-0-9.]+)d\\]`)); return m ? [m[1], m[2], m[3]].map(Number) : null; }
async function held(name) { const m = await query(`data get entity ${name} SelectedItemSlot`, new RegExp(`${name} has the following entity data: (\\d+)`)); if (!m) return null; const slot = m[1]; const m2 = await query(`data get entity ${name} Inventory[{Slot:${slot}b}].id`, new RegExp(`(${name} has the following entity data: "([^"]+)"|Found no elements matching[^\\n]*)`)); return `slot ${slot}: ` + (m2 ? (m2[2] || 'empty') : '?'); }
async function count(name, item) { const m = await query(`clear ${name} ${item} 0`, new RegExp(`(Found (\\d+) matching item|No items were found)`)); return m ? (m[2] ? parseInt(m[2]) : 0) : null; }
function chatSince(t0) {
    // server_out.log has no epoch; use the agent chat lines we record via the player bot instead
    return chatLog.filter(c => c.t >= t0);
}

// ---------- stub control ----------
async function stub(agent, obj) {
    await fetch(STUB + '/control', { method: 'POST', body: JSON.stringify({ agent, ...obj }) });
}
function stubLog(t0, t1 = 1e12) {
    const p = path.join(L, 'stub', 'requests.jsonl');
    if (!fs.existsSync(p)) return [];
    return fs.readFileSync(p, 'utf8').trim().split('\n').filter(Boolean).map(l => JSON.parse(l)).filter(r => r.t_start >= t0 && r.t_start <= t1);
}

// ---------- bench events ----------
function events(agent, t0, t1 = 1e12) {
    const p = path.join(LOGDIR, `${agent}.jsonl`);
    if (!fs.existsSync(p)) return [];
    return fs.readFileSync(p, 'utf8').trim().split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(e => e && e.t_wall >= t0 && e.t_wall <= t1);
}
function summarize(agent, t0, t1) {
    const ev = events(agent, t0, t1);
    const modes = {}; for (const e of ev) if (e.event === 'mode_activation') { modes[e.mode] = (modes[e.mode] || 0) + 1; }
    const decisions = ev.filter(e => e.event === 'decision');
    const results_ = ev.filter(e => e.event === 'command_result');
    const calls = ev.filter(e => e.event === 'llm_call' && e.purpose === 'conversation');
    const modeActions = ev.filter(e => e.event === 'action_end' && String(e.label).startsWith('mode:')).map(e => ({ label: e.label, dur: e.duration_s, interrupted: e.interrupted, out: String(e.output || '').slice(0, 200) }));
    const kills = ev.filter(e => e.event === 'clean_kill').map(e => e.msg);
    // decisions not followed by a command_result before the next llm_call
    let dropped = 0; let executed = 0;
    for (let i = 0; i < ev.length; i++) {
        if (ev[i].event !== 'decision' || !ev[i].command_exists) continue;
        let ok = false;
        for (let j = i + 1; j < ev.length && ev[j].event !== 'llm_call'; j++) if (ev[j].event === 'command_result' || (ev[j].event === 'action_start' && ev[j].source === 'command')) { ok = true; break; }
        if (ok) executed++; else dropped++;
    }
    return { mode_activations: modes, llm_calls: calls.length, decisions: decisions.length, executed, dropped_or_pending: dropped, command_results: results_.length, mode_actions: modeActions, kills,
        timeline: ev.filter(e => ['mode_activation', 'decision', 'command_result', 'action_start', 'action_end', 'clean_kill', 'agent_start', 'self_prompt_restart', 'response_discarded'].includes(e.event))
            .map(e => [Math.round((e.t_wall - t0) * 10) / 10, e.event, e.mode || e.label || e.command || e.msg || e.when || '', e.interrupted_action || (e.interrupted ? 'interrupted' : '') || ''].filter(x => x !== '')) };
}

// ---------- processes ----------
let mc = null;
function startMindcraft(profiles, extra) {
    mc = spawn(path.join(L, 'run_mc.sh'), [LOGDIR, JSON.stringify(profiles), JSON.stringify(extra)], { detached: true, stdio: 'ignore', env: { ...process.env, ...(VARIANT === 'draft' ? { CODE_DIR: path.join(S, 'code_draft') } : VARIANT === 'opt' ? { CODE_DIR: path.join(S, 'code_opt') } : {}) } });
    note('mindcraft pid', mc.pid);
}
function stopMindcraft() {
    if (!mc) return;
    try { process.kill(-mc.pid, 'SIGTERM'); } catch (e) { note('kill err', e.message); }
}
async function waitAgent(name, timeout = 90000) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
        const ev = events(name, 0);
        if (ev.some(e => e.event === 'self_prompt_start')) return true;
        await sleep(1000);
    }
    return false;
}

// ---------- player bot ----------
const chatLog = [];
async function makePlayer(name) {
    const b = mineflayer.createBot({ host: '127.0.0.1', port: 25631, username: name, auth: 'offline', version: '1.21.11' });
    await new Promise((res, rej) => { const t = setTimeout(() => rej(new Error('spawn timeout')), 30000); b.once('spawn', () => { clearTimeout(t); res(); }); b.once('kicked', r => rej(new Error('kicked ' + JSON.stringify(r)))); });
    b.on('chat', (u, m) => { if (u !== name) chatLog.push({ t: now(), user: u, msg: m }); });
    b.on('error', e => note('player error', e.message));
    return b;
}
function agentEntity(b, name) { return Object.values(b.entities).find(e => e.type === 'player' && e.username === name); }

// ---------- scenario helpers ----------
const Y = -60;
async function resetArena() {
    await conAll(['time set day', 'weather clear', 'gamerule advance_time false', 'gamerule advance_weather false', 'gamerule spawn_mobs false',
        'difficulty easy', 'kill @e[type=!player]', `fill -20 ${Y} -20 20 ${Y + 6} 20 air`, `fill -20 -61 -20 20 -61 20 grass_block`], 150);
}
async function placeAgent(name, x, z) {
    await conAll([`tp ${name} ${x} ${Y} ${z}`, `effect clear ${name}`, `effect give ${name} minecraft:instant_health 1 5`, `effect give ${name} minecraft:saturation 1 20`], 150);
}
async function window(label, agents, ms, during) {
    const t0 = now();
    if (during) await during(t0); else await sleep(ms);
    const t1 = now();
    const out = { t0, t1, dur_s: Math.round(t1 - t0) };
    for (const a of agents) out[a] = summarize(a, t0, t1);
    out.chat = chatSince(t0).filter(c => c.t <= t1).map(c => `${Math.round((c.t - t0) * 10) / 10}s <${c.user}> ${c.msg}`);
    results.scenarios[label] = { ...(results.scenarios[label] || {}), ...out };
    save();
    return out;
}

// ======================================================================
const variantModes = {
    bench: {},
    off: { item_collecting: false, elbow_room: false },
    nofight: { self_defense: false },
    opt: {},
    draft: { retaliate_when_hit: true, self_defense: false, item_collecting: false, elbow_room: false },
};
async function main() {
    // profiles for this variant
    const profDir = path.join(OUT, 'profiles'); fs.mkdirSync(profDir, { recursive: true });
    const profs = [];
    for (const a of ['agent_01', 'agent_02']) {
        const p = JSON.parse(fs.readFileSync(path.join(L, 'profiles', `${a}.json`), 'utf8'));
        p.modes = { ...p.modes, ...variantModes[VARIANT] };
        const f = path.join(profDir, `${a}.json`); fs.writeFileSync(f, JSON.stringify(p, null, 1)); profs.push(f);
    }
    const extra = (VARIANT === 'off' || VARIANT === 'draft') ? { narrate_behavior: false } : {};
    results.modes = { agent_01: JSON.parse(fs.readFileSync(profs[0])).modes }; results.extra_settings = extra;
    await resetArena();
    await stub('*', { default: '!stats', delay_ms: 10000, clear: true });
    await stub('agent_01', { default: '!stats', delay_ms: 10000, clear: true });
    // agent_02 is the observer: alternate a command turn and a no-command turn so each self-prompt handleMessage ends and its peer queue is flushed every ~2 calls
    await stub('agent_02', { default: ['!stats', 'Looking around.'], delay_ms: 8000, clear: true });
    startMindcraft(profs, extra);
    if (!(await waitAgent('agent_01')) || !(await waitAgent('agent_02'))) { note('agents did not start'); stopMindcraft(); return; }
    note('agents up');
    const p = await makePlayer('player_p1');
    await conAll(['gamemode survival agent_01', 'gamemode survival agent_02', 'gamemode survival player_p1', 'clear agent_01', 'clear agent_02', 'clear player_p1'], 150);
    await placeAgent('agent_01', 0, 0); await placeAgent('agent_02', 0, 14);
    await conAll([`tp player_p1 0 ${Y} -12`], 150);
    await sleep(15000);

    const run = (name) => ONLY.length === 0 || ONLY.includes(name);

    // ---- baseline: nothing happening, 40 s ----
    if (run('baseline')) {
        note('baseline');
        await window('baseline_idle_40s', ['agent_01'], 40000);
    }

    // ---- Q15a: zombie (normal AI, helmet so it does not burn) approaches agent_01 ----
    if (run('mob')) {
        note('Q15 mob');
        await placeAgent('agent_01', 0, 0);
        const hp0 = await health('agent_01');
        await window('Q15_zombie_attacks', ['agent_01', 'agent_02'], 0, async (t0) => {
            con(`summon zombie 6 ${Y} 0 {PersistenceRequired:1b,equipment:{head:{id:"minecraft:leather_helmet",count:1}}}`);
            const hs = [];
            for (let i = 0; i < 12; i++) { await sleep(2500); hs.push([Math.round(now() - t0), await health('agent_01')]); }
            results.scenarios.Q15_zombie_attacks = { hp_start: hp0, hp_series: hs, zombies_left: (await query('execute if entity @e[type=zombie]', /Test (passed|failed)(, count: (\d+))?/))?.[0] };
        });
        con('kill @e[type=zombie]');
        await sleep(3000);
        // zombie with NoAI (never attacks)
        await placeAgent('agent_01', 0, 0);
        await window('Q15_zombie_noai_never_attacks', ['agent_01'], 0, async (t0) => {
            con(`summon zombie 5 ${Y} 0 {NoAI:1b,PersistenceRequired:1b,equipment:{head:{id:"minecraft:leather_helmet",count:1}}}`);
            await sleep(25000);
            results.scenarios.Q15_zombie_noai_never_attacks = { zombie_alive_after_25s: (await query('execute if entity @e[type=zombie]', /Test (passed|failed)[^\n]*/))?.[0], agent_hp: await health('agent_01') };
        });
        con('kill @e[type=zombie]');
        await sleep(3000);
    }

    // ---- Q15b: a player bot hits agent_01 with a wooden sword, 1 hit / 1.5 s ----
    if (run('player')) {
        note('Q15 player');
        await placeAgent('agent_01', 0, 0);
        await conAll(['give player_p1 wooden_sword', `tp player_p1 2 ${Y} 0`], 200);
        await sleep(1500);
        const sw = p.inventory.items().find(i => i.name === 'wooden_sword'); if (sw) await p.equip(sw, 'hand');
        const hp0 = await health('agent_01');
        await window('Q15_player_hits', ['agent_01', 'agent_02'], 0, async (t0) => {
            const hs = []; let hits = 0;
            for (let i = 0; i < 14; i++) {
                const e = agentEntity(p, 'agent_01');
                if (e && p.entity.position.distanceTo(e.position) < 3.5) { await p.lookAt(e.position.offset(0, 1.5, 0)); p.attack(e); hits++; }
                else if (e) { con(`tp player_p1 agent_01`); }
                await sleep(1500);
                const h = await health('agent_01'); hs.push([Math.round(now() - t0), h]);
                if (h !== null && h < 5) { break; }
            }
            await sleep(12000);
            const ppos = await pos('agent_01');
            results.scenarios.Q15_player_hits = { hp_start: hp0, hits, hp_series: hs, agent_pos_after: ppos };
        });
        await conAll(['clear player_p1', `tp player_p1 0 ${Y} -12`], 150);
        await sleep(3000);
    }

    // ---- Q10: player tosses items next to agent_01 while its (stub) LLM call is in flight ----
    if (run('items')) {
        note('Q10 items');
        await placeAgent('agent_01', 0, 0);
        // player 6 blocks away tosses at its own feet: items land ~4-5 blocks from the agent,
        // outside vanilla's ~1-block pickup reach and inside the mode's 8-block radius
        await conAll(['clear agent_01', 'give player_p1 cobblestone 8', 'give player_p1 diamond 2', `tp player_p1 6.5 ${Y} 0.5`], 200);
        await sleep(2500);
        await p.lookAt(new Vec3(5.0, Y, 0.5));
        await window('Q10_items_dropped_near_agent', ['agent_01'], 0, async (t0) => {
            for (const it of p.inventory.items()) { await p.tossStack(it); await sleep(300); }
            con(`tp player_p1 0 ${Y} -12`); // dropper leaves at once, so only the agent can pick the items up
            const series = [];
            const ip = await query('execute as @e[type=item] run data get entity @s Pos', /entity data: \[([-0-9.]+)d, ([-0-9.]+)d, ([-0-9.]+)d\]/);
            results.scenarios.Q10_item_landing_pos = ip ? [ip[1], ip[2], ip[3]].map(Number) : null;
            for (let i = 0; i < 6; i++) { await sleep(3000); series.push([Math.round(now() - t0), await count('agent_01', 'cobblestone'), await count('agent_01', 'diamond')]); }
            let extra = {};
            if (VARIANT !== 'bench') {
                // explicit pickup: next stub reply for agent_01 is the command
                const tq = now();
                await stub('agent_01', { queue: ['!collectDroppedItems("*", 16)'] });
                for (let i = 0; i < 10; i++) { await sleep(3000); const c = await count('agent_01', 'cobblestone'); series.push([Math.round(now() - t0), c, await count('agent_01', 'diamond')]); if (c >= 8) break; }
                extra.explicit_cmd_queued_at = Math.round(tq - t0);
            }
            results.scenarios.Q10_items_dropped_near_agent = { inv_series_t_cobble_diamond: series, ...extra };
        });
        await conAll([`tp player_p1 0 ${Y} -12`, 'kill @e[type=item]'], 150);
        await sleep(2000);
    }

    // ---- Q11: player stands on agent_01's position (re-teleported every 1 s for 45 s) ----
    if (run('elbow')) {
        note('Q11 elbow');
        await placeAgent('agent_01', 0, 0);
        await sleep(3000);
        await window('Q11_player_within_0.5', ['agent_01'], 0, async (t0) => {
            for (let i = 0; i < 45; i++) { con('tp player_p1 agent_01'); await sleep(1000); }
            results.scenarios['Q11_player_within_0.5'] = { agent_pos_after: await pos('agent_01') };
        });
        await conAll([`tp player_p1 0 ${Y} -12`], 150);
        await sleep(12000);
        // two agents on the same spot (no re-teleport)
        await window('Q11_two_agents_same_spot', ['agent_01', 'agent_02'], 0, async (t0) => {
            await conAll(['tp agent_02 agent_01'], 100);
            await sleep(30000);
            results.scenarios.Q11_two_agents_same_spot = { pos1: await pos('agent_01'), pos2: await pos('agent_02') };
        });
        await placeAgent('agent_02', 0, 14);
        await sleep(3000);
    }

    // ---- Q14: hunger with only banned food, then edible food ----
    if (run('eat')) {
        note('Q14 eat');
        await placeAgent('agent_01', 0, 0);
        await conAll(['clear agent_01', 'give agent_01 chicken 8', 'give agent_01 rotten_flesh 4', 'give agent_01 stone_pickaxe 1', `effect give agent_01 minecraft:hunger 40 120`], 200);
        await window('Q14_banned_food_only', ['agent_01'], 0, async (t0) => {
            const s = [];
            for (let i = 0; i < 9; i++) { await sleep(4000); s.push([Math.round(now() - t0), await food('agent_01'), await count('agent_01', 'chicken'), await count('agent_01', 'rotten_flesh'), await health('agent_01')]); }
            results.scenarios.Q14_banned_food_only = { t_food_chicken_flesh_hp: s, held_after: await held('agent_01') };
        });
        con('effect clear agent_01 minecraft:hunger');
        // now give edible food while a long action runs (walk to a far point)
        await stub('agent_01', { queue: ['!goToCoordinates(18, -60, 18, 1)'] });
        await sleep(11000);
        await window('Q14_edible_food_during_action', ['agent_01'], 0, async (t0) => {
            con('give agent_01 cooked_beef 4');
            const s = [];
            for (let i = 0; i < 6; i++) { await sleep(2500); s.push([Math.round(now() - t0), await food('agent_01'), await count('agent_01', 'cooked_beef'), await held('agent_01')]); }
            results.scenarios.Q14_edible_food_during_action = { t_food_beef_held: s, pos_after: await pos('agent_01') };
        });
    }

    // ---- Q14b: auto-eat health trigger (minHealth defaults to 14) with full hunger: held-item thrash? ----
    if (run('eatthrash')) {
        note('Q14 eat thrash');
        await placeAgent('agent_01', 0, 0);
        // damage without an attacker (instant_damage, 6 HP each) and no natural regeneration, so health stays < 14 with full hunger
        // weapon.mainhand = whatever hotbar slot is selected, so the agent holds the sword before the test
        await conAll(['clear agent_01', 'item replace entity agent_01 weapon.mainhand with iron_sword', 'give agent_01 cooked_beef 4', 'gamerule natural_health_regeneration false', 'gamerule naturalRegeneration false'], 200);
        await sleep(2500);
        await window('Q14_low_health_full_food', ['agent_01'], 0, async (t0) => {
            const hs = [];
            const before = [];
            for (let i = 0; i < 3; i++) { before.push([Math.round((now() - t0) * 10) / 10, await held('agent_01'), await health('agent_01')]); await sleep(300); }
            results.scenarios.Q14_held_before_damage = before;
            con('effect give agent_01 minecraft:instant_damage 1 0'); await sleep(1500);
            con('effect give agent_01 minecraft:instant_damage 1 0'); await sleep(1000);
            hs.push([Math.round(now() - t0), await health('agent_01'), await food('agent_01')]);
            const helds = [];
            for (let i = 0; i < 16; i++) { helds.push([Math.round((now() - t0) * 10) / 10, await held('agent_01'), await food('agent_01'), await count('agent_01', 'cooked_beef')]); await sleep(300); }
            hs.push([Math.round(now() - t0), await health('agent_01'), await food('agent_01')]);
            results.scenarios.Q14_low_health_full_food = { hp_food_series: hs, held_food_beef: helds };
        });
        await conAll(['gamerule natural_health_regeneration true', 'gamerule naturalRegeneration true', 'effect give agent_01 minecraft:instant_health 1 5'], 100);
    }

    // ---- what agent_02 saw (peer queue) during all of the above ----
    const reqs = stubLog(0).filter(r => r.agent === 'agent_02' && r.purpose === 'conversation');
    const peer = [];
    for (const r of reqs) for (const m of r.last_messages) if (/Messages from other agents|Recent behaviors log/.test(m.content)) peer.push({ t: r.t_start, content: m.content.slice(0, 900) });
    results.agent_02_peer_messages_seen = peer;
    const reqs1 = stubLog(0).filter(r => r.agent === 'agent_01' && r.purpose === 'conversation');
    const own = [];
    for (const r of reqs1) for (const m of r.last_messages) if (/Recent behaviors log|AUTO MESSAGE|Messages from other agents/.test(m.content)) own.push({ t: r.t_start, content: m.content.slice(0, 600) });
    results.agent_01_behavior_log_seen = own;
    results.all_chat = chatLog.map(c => `${c.t.toFixed(1)} <${c.user}> ${c.msg}`);
    save();
    note('done');
    p.quit();
    stopMindcraft();
    await sleep(3000);
}
main().catch(e => { note('ERR', e.stack); stopMindcraft(); }).finally(() => setTimeout(() => process.exit(0), 4000));
