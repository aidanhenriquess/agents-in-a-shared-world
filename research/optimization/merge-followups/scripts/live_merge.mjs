// Live checks for merge-followups on a private Paper 1.21.11 server (port 25642). No LLM: a fake agent with the REAL
// ActionManager, the REAL modes (all off unless a check turns one on) and the real command index, driven through
// cmdIndex.executeCommand (the pattern of final-fixes/live_final.mjs). extended_commands is on unless MODE=off.
// usage: node live_merge.mjs <repoRoot> <port> <outDir> <on|off> [groups comma list] [reps]
//   groups: craft, smelt, pathcheck, corners, torch, viewer, all
import fs from 'fs';
import http from 'http';
import path from 'path';
import { pathToFileURL } from 'url';
const U = (p) => pathToFileURL(p).href;

const [MC, PORT_S, OUT_DIR, MODE, GROUPS_ARG, REPS_S] = process.argv.slice(2);
const PORT = Number(PORT_S);
const FLAG = MODE === 'on';
const REPS = Number(REPS_S || 10);
const GROUPS = new Set((GROUPS_ARG || 'all').split(','));
const want = (g) => GROUPS.has('all') || GROUPS.has(g);
const HERE = path.dirname(new URL(import.meta.url).pathname);
const CONSOLE = path.join(HERE, 'server', 'console_in.txt');
const SERVER_LOG = path.join(HERE, 'server', 'server_out.log');
fs.mkdirSync(OUT_DIR, { recursive: true });
process.env.BENCH_LOG_DIR = OUT_DIR;
process.chdir(OUT_DIR);
globalThis.fetch = async (u) => { throw new Error('network blocked in live_merge.mjs: ' + u); }; // never LM Studio

const { default: baseSettings } = await import(U(`${MC}/settings.js`));
const { default: settings, setSettings } = await import(U(`${MC}/src/agent/settings.js`));
const SETTINGS = { ...baseSettings, minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline',
    extended_commands: FLAG, allow_insecure_coding: false, narrate_behavior: false, allow_vision: false, render_bot_view: false };
setSettings(SETTINGS);
const NAME = FLAG ? 'MfOn' : 'MfOff';
const { setBenchAgent } = await import(U(`${MC}/src/bench/bench_log.js`));
setBenchAgent(NAME);
await import(U(`${MC}/src/agent/library/lockdown.js`)); // SES globals (assert) as in the agent process
const mcdata = await import(U(`${MC}/src/utils/mcdata.js`));
const cmdIndex = await import(U(`${MC}/src/agent/commands/index.js`));
const world = await import(U(`${MC}/src/agent/library/world.js`));
const { ActionManager } = await import(U(`${MC}/src/agent/action_manager.js`));
const { initModes } = await import(U(`${MC}/src/agent/modes.js`));
const { MemoryBank } = await import(U(`${MC}/src/agent/memory_bank.js`));
const convoManager = (await import(U(`${MC}/src/agent/conversation.js`))).default;
const { createRequire } = await import('module');
const require = createRequire(`${MC}/package.json`);
const Vec3 = require('vec3');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const con = (c) => fs.appendFileSync(CONSOLE, c + '\n');
async function conAll(cmds, gap = 150) { for (const c of cmds) { con(c); await sleep(gap); } }
function waitSpawn(bot, label) {
    return new Promise((resolve, reject) => {
        const t = setTimeout(() => reject(new Error(label + ' spawn timeout')), 30000);
        bot.once('spawn', () => { clearTimeout(t); resolve(); });
        bot.once('kicked', r => { clearTimeout(t); reject(new Error('kicked ' + JSON.stringify(r))); });
    });
}
// server truth: "data get entity <name> Inventory" -> {item: count} (crafting-bug/scripts/common.mjs)
async function serverInv(name) {
    const before = fs.statSync(SERVER_LOG).size;
    con(`data get entity ${name} Inventory`);
    const t0 = Date.now();
    while (Date.now() - t0 < 4000) {
        await sleep(80);
        const size = fs.statSync(SERVER_LOG).size;
        if (size <= before) continue;
        const fd = fs.openSync(SERVER_LOG, 'r');
        const buf = Buffer.alloc(size - before);
        fs.readSync(fd, buf, 0, buf.length, before);
        fs.closeSync(fd);
        const text = buf.toString('utf8').replace(/\x1b\[[0-9;]*m/g, '');
        const line = text.split('\n').find(l => l.includes(`${name} has the following entity data`));
        if (!line) { if (text.includes(`${name} has the following entity data`) === false && /No entity was found|Found no elements/.test(text)) return {}; continue; }
        const counts = {};
        const re = /\{([^{}]*)\}/g; let m;
        const body = line.slice(line.indexOf('data:') + 5);
        while ((m = re.exec(body))) {
            const id = /id: "minecraft:([a-z0-9_]+)"/.exec(m[1]);
            const c = /count: (\d+)/.exec(m[1]);
            if (id) counts[id[1]] = (counts[id[1]] || 0) + (c ? parseInt(c[1]) : 1);
        }
        return counts;
    }
    return { __error: 'no data line' };
}
const clientInv = (b) => { const c = {}; for (const i of b.inventory.items()) c[i.name] = (c[i.name] || 0) + i.count; return c; };
const diffInv = (a, b) => { const d = {}; for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) if ((a[k] || 0) !== (b[k] || 0)) d[k] = [a[k] || 0, b[k] || 0]; return d; };

const MODES_ALL_OFF = { self_preservation: false, unstuck: false, cowardice: false, self_defense: false, hunting: false,
    item_collecting: false, torch_placing: false, elbow_room: false, idle_staring: false, cheat: false };

const bot = mcdata.initBot(NAME);
bot.on('error', e => console.log('[bot error]', e?.message));
await waitSpawn(bot, NAME);
await sleep(1500);
let corrections = 0;
bot._client.on('position', () => { corrections++; });

const record = { kills: [], history: [] };
const agent = {
    name: NAME, bot, shut_up: true, blocked_actions: baseSettings.blocked_actions ?? [], memory_bank: new MemoryBank(),
    prompter: { getInitModes: () => MODES_ALL_OFF, skill_libary: null },
    self_prompter: { isActive: () => false, isPaused: () => false, isStopped: () => true, stopLoop() {}, start() {}, stop() {}, setPromptPaused() {} },
    history: { add(role, msg) { record.history.push([role, msg]); }, clear() {}, getHistory: () => [] },
    vision_interpreter: { lookAtPosition: async () => 'vision off', lookAtPlayer: async () => 'vision off' },
    task: { blueprint: null },
    isIdle() { return !agent.actions.executing; },
    clearBotLogs() { bot.output = ''; bot.interrupt_code = false; },
    requestInterrupt() { bot.interrupt_code = true; bot.stopDigging(); bot.collectBlock.cancelTask(); bot.pathfinder.stop(); bot.pvp.stop(); },
    cleanKill(msg) { record.kills.push({ t: Date.now(), msg }); console.log('[cleanKill recorded]', msg); },
    handleMessage() {}, openChat(m) { record.history.push(['chat', m]); }, shutUp() {},
};
agent.actions = new ActionManager(agent);
bot.output = '';
bot.interrupt_code = false;
initModes(agent);
convoManager.initAgent(agent);
bot.on('idle', () => { bot.clearControlStates(); bot.pathfinder.stop(); bot.modes.unPauseAll(); });
let looping = true;
(async () => { while (looping) { const t = Date.now(); try { await bot.modes.update(); } catch (e) { console.log('update error', e.message); } await sleep(Math.max(0, 300 - (Date.now() - t))); } })();

const results = [];
const save = () => fs.writeFileSync(path.join(OUT_DIR, 'results.json'), JSON.stringify(results, null, 2));
async function withTimeout(p, ms) {
    let t; const to = new Promise(r => { t = setTimeout(() => r({ __timeout: true }), ms); });
    const v = await Promise.race([p, to]); clearTimeout(t); return v;
}
async function cmd(message, timeout = 90000) {
    const r = await withTimeout(cmdIndex.executeCommand(agent, message), timeout);
    if (r && r.__timeout) { agent.requestInterrupt(); await agent.actions.stop(); return 'HARNESS TIMEOUT'; }
    return r === undefined ? '(undefined)' : (typeof r === 'string' ? r : JSON.stringify(r));
}
function note(group, message, pass, detail, extra = {}) {
    results.push({ group, message, pass, out: String(detail), ...extra }); save();
    console.log(`=== [${pass ? 'PASS' : 'FAIL'}] ${group}: ${message}${detail ? '\n    ' + String(detail).slice(0, 600).replace(/\n/g, '\n    ') : ''}`);
}

// ---------------------------------------------------------------- world
const Y = -60, OX = FLAG ? 3000 : 3400, OZ = 3000;
async function tp(x, y, z) {
    con(`tp ${NAME} ${x} ${y} ${z}`);
    for (let i = 0; i < 40; i++) { await sleep(100); if (bot.entity.position.distanceTo(new Vec3(x, y, z)) < 0.1) break; }
    await sleep(500);
}
async function area(cx, cz, r = 12, top = Y + 8) {
    await conAll([`fill ${cx - r} ${Y} ${cz - r} ${cx + r} ${top} ${cz + r} air`, `fill ${cx - r} -63 ${cz - r} ${cx + r} -62 ${cz + r} dirt`,
        `fill ${cx - r} -61 ${cz - r} ${cx + r} -61 ${cz + r} grass_block`, `kill @e[type=item]`], 150);
}
await conAll(['gamerule doMobSpawning false', 'gamerule advance_time false', 'time set 1000', 'weather clear', 'difficulty peaceful',
    `effect give ${NAME} resistance infinite 4 true`, `effect give ${NAME} saturation infinite 0 true`, `clear ${NAME}`, `op ${NAME}`]);
await tp(OX + 0.5, Y + 10, OZ + 0.5);
await sleep(1500);
await area(OX, OZ);
await tp(OX + 0.5, Y, OZ + 0.5);
await sleep(800);

// ---------------------------------------------------------------- craft: 7 kinds x REPS through !craftRecipe
if (want('craft')) {
    const TABLE = new Vec3(OX + 2, Y, OZ);
    const KINDS = [
        { item: 'oak_planks', give: ['oak_log 4'], counts: [1, 2, 3], per: 4 },
        { item: 'stick', give: ['oak_planks 7'], counts: [1, 2, 3], per: 4 },
        { item: 'crafting_table', give: ['oak_planks 5'], counts: [1], per: 1 },
        { item: 'wooden_pickaxe', give: ['oak_planks 4', 'stick 3'], counts: [1], per: 1, table: true },
        { item: 'stone_pickaxe', give: ['cobblestone 4', 'stick 3'], counts: [1], per: 1, table: true },
        { item: 'furnace', give: ['cobblestone 9'], counts: [1], per: 1, table: true },
        { item: 'chest', give: ['oak_planks 9'], counts: [1], per: 1, table: true },
        { item: 'wooden_pickaxe', give: ['oak_planks 4', 'stick 3', 'crafting_table 1'], counts: [1], per: 1, carried: true, reps: 3 },
    ];
    const tally = {};
    for (const k of KINDS) {
        const key = k.item + (k.carried ? ' (carried table)' : k.table ? ' (table)' : '');
        tally[key] = { n: 0, made: 0, told: 0, synced: 0, ms: [] };
        for (let rep = 0; rep < (k.reps ?? REPS); rep++) {
            const count = k.counts[rep % k.counts.length];
            await conAll([`clear ${NAME}`, `fill ${OX - 4} ${Y} ${OZ - 4} ${OX + 4} ${Y + 2} ${OZ + 4} air`, `kill @e[type=item]`], 120);
            await tp(OX + 0.5, Y, OZ + 0.5);
            if (k.table) con(`setblock ${TABLE.x} ${TABLE.y} ${TABLE.z} crafting_table`);
            await sleep(150);
            for (const g of k.give) { con(`give ${NAME} ${g}`); await sleep(100); }
            let sBefore = null;
            for (let i = 0; i < 15; i++) { await sleep(400); const s = await serverInv(NAME); if (!Object.keys(diffInv(clientInv(bot), s)).length) { sBefore = s; break; } }
            if (!sBefore) { note('craft', `${key} #${rep}: inventory not settled before the craft`, false, JSON.stringify(clientInv(bot))); continue; }
            const t0 = Date.now();
            const text = await cmd(`!craftRecipe("${k.item}", ${count})`, 60000);
            const ms = Date.now() - t0;
            const cNow = clientInv(bot);
            await sleep(1000);
            const s1 = await serverInv(NAME);
            const expected = count * k.per;
            const made = (s1[k.item] || 0) - (sBefore[k.item] || 0) === expected;
            const told = new RegExp(`Successfully crafted ${k.item}, you now have ${s1[k.item] || 0} ${k.item}\\.`).test(text) && !/undefined/.test(text);
            const synced = !Object.keys(diffInv(cNow, s1)).length;
            const t = tally[key]; t.n++; t.made += made; t.told += told; t.synced += synced; t.ms.push(ms);
            const pass = made && told && synced && record.kills.length === 0;
            note('craft', `${key} x${count} #${rep}`, pass, pass ? `${ms} ms: ${text.trim().split('\n').pop()}` :
                `${ms} ms; made ${made} told ${told} synced ${synced}\n${text}\nclient ${JSON.stringify(cNow)}\nserver ${JSON.stringify(s1)}`, { ms });
        }
    }
    const lines = Object.entries(tally).map(([k, t]) => { const ms = [...t.ms].sort((a, b) => a - b); return `${k}: made ${t.made}/${t.n}, text right ${t.told}/${t.n}, client==server at return ${t.synced}/${t.n}, median ${ms[Math.floor(ms.length / 2)]} ms`; });
    fs.writeFileSync(path.join(OUT_DIR, 'craft_tally.json'), JSON.stringify(tally, null, 1));
    console.log('\nCRAFT TALLY\n' + lines.join('\n'));
    await conAll([`setblock ${TABLE.x} ${TABLE.y} ${TABLE.z} air`]);
}

// ---------------------------------------------------------------- smelt: no restart, inventory equals the server's
if (want('smelt')) {
    await area(OX, OZ, 6);
    await tp(OX + 0.5, Y, OZ + 0.5);
    await conAll([`setblock ${OX + 2} ${Y} ${OZ} furnace[facing=west]`], 200);
    for (const [item, n, out] of [['raw_iron', 2, 'iron_ingot'], ['beef', 2, 'cooked_beef']]) {
        await conAll([`clear ${NAME}`, `give ${NAME} ${item} ${n}`, `give ${NAME} coal 1`], 150);
        await sleep(1200);
        const kills0 = record.kills.length;
        const t0 = Date.now();
        const text = await cmd(`!smeltItem("${item}", ${n})`, 120000);
        const ms = Date.now() - t0;
        const cNow = clientInv(bot);
        const sNow = await serverInv(NAME);
        await sleep(2000);
        const cLater = clientInv(bot); const sLater = await serverInv(NAME);
        const kills = record.kills.slice(kills0);
        const ok = FLAG ? (kills.length === 0 && (cNow[out] || 0) === n && !Object.keys(diffInv(cNow, sNow)).length && !Object.keys(diffInv(cLater, sLater)).length)
            : (kills.length === 1 && kills[0].msg === 'Safely restarting to update inventory.');
        note('smelt', FLAG ? `${item} x${n}: no restart, ${n} ${out}, client == server at return and 2 s later` : `${item} x${n}: flag off still restarts`, ok,
            `${ms} ms; kills ${JSON.stringify(kills)}; ${text.trim()}\nclient ${JSON.stringify(cNow)} server ${JSON.stringify(sNow)}`);
    }
    await conAll([`setblock ${OX + 2} ${Y} ${OZ} air`]);
}

// ---------------------------------------------------------------- path check: the "cup" (40 ms slice) and a wall detour
const dist2 = (p, x, z) => Math.hypot(p.x - x, p.z - z);
function boxCells(x1, y1, z1, x2, y2, z2, skip = () => false) {
    const out = [];
    for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) for (let z = z1; z <= z2; z++) if (!skip(x, y, z)) out.push([x, y, z]);
    return out;
}
function brokenOf(cells) { let n = 0; for (const [x, y, z] of cells) { const b = bot.blockAt(new Vec3(x, y, z)); if (b && b.name === 'air') n++; } return n; }
const pathMode = (out) => /Found non-destructive path/.test(out) ? 'nondestructive' : /Found destructive path/.test(out) ? 'destructive' : /Path not found/.test(out) ? 'notfound' : 'other';
async function equipPath() {
    await conAll([`clear ${NAME}`, `give ${NAME} diamond_pickaxe`, `give ${NAME} diamond_shovel`, `give ${NAME} cobblestone 64`, `give ${NAME} dirt 64`], 80);
}
if (want('pathcheck')) {
    const trials = Math.min(REPS, 4);
    for (let i = 0; i < trials; i++) {
        const ox = OX + 60, oz = OZ + i * 40;
        await tp(ox + 0.5, Y + 14, oz + 0.5); await sleep(1500);
        await area(ox, oz, 16);
        await conAll([`fill ${ox + 6} ${Y} ${oz - 12} ${ox + 6} ${Y + 2} ${oz + 12} stone`,
            `fill ${ox - 8} ${Y} ${oz - 12} ${ox + 6} ${Y + 2} ${oz - 12} stone`, `fill ${ox - 8} ${Y} ${oz + 12} ${ox + 6} ${Y + 2} ${oz + 12} stone`], 100);
        await equipPath();
        await tp(ox + 0.5, Y, oz + 0.5);
        const wall = [...boxCells(ox + 6, Y, oz - 12, ox + 6, Y + 2, oz + 12), ...boxCells(ox - 8, Y, oz - 12, ox + 5, Y + 2, oz - 12), ...boxCells(ox - 8, Y, oz + 12, ox + 5, Y + 2, oz + 12)];
        const tx = ox + 10, tz = oz;
        corrections = 0;
        const t0 = Date.now();
        const out = await cmd(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 120000);
        const ms = Date.now() - t0;
        await sleep(300);
        const ok = dist2(bot.entity.position, tx + 0.5, tz + 0.5) <= 1.0;
        const dug = brokenOf(wall);
        const mode = pathMode(out);
        note('pathcheck', `cup #${i}: !goToCoordinates walks round (non-destructive path, 0 blocks dug)`, ok && dug === 0 && mode === 'nondestructive',
            `${ms} ms, mode ${mode}, dug ${dug}, corrections ${corrections}: ${out.trim().replace(/\s+/g, ' ').slice(0, 200)}`, { ms, dug, mode, corrections });
    }
    for (let i = 0; i < Math.min(REPS, 2); i++) {
        const ox = OX + 120, oz = OZ + i * 50;
        await tp(ox + 0.5, Y + 14, oz + 0.5); await sleep(1500);
        await area(ox, oz, 20);
        const wx = ox + 4;
        await conAll([`fill ${wx} ${Y} ${oz - 16} ${wx} ${Y + 2} ${oz + 13} stone`], 100);
        await equipPath();
        await tp(ox + 0.5, Y, oz + 0.5);
        const wall = boxCells(wx, Y, oz - 16, wx, Y + 2, oz + 13);
        const tx = ox + 8, tz = oz;
        corrections = 0;
        const t0 = Date.now();
        const out = await cmd(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 120000);
        const ms = Date.now() - t0;
        await sleep(300);
        const ok = dist2(bot.entity.position, tx + 0.5, tz + 0.5) <= 1.0;
        const dug = brokenOf(wall);
        const mode = pathMode(out);
        note('pathcheck', `wall detour #${i}: walks round the 30-block wall`, ok && dug === 0 && mode === 'nondestructive',
            `${ms} ms, mode ${mode}, dug ${dug}, corrections ${corrections}: ${out.trim().replace(/\s+/g, ' ').slice(0, 200)}`, { ms, dug, mode, corrections });
    }
}

// ---------------------------------------------------------------- corner snags: zigzag tunnel, 1 wide, 2 high, 4 inside corners
function zigzagCells(ox, oz) {
    const cells = [];
    let x = ox, z = oz;
    cells.push([x, z]);
    for (const [dx, dz] of [[0, 3], [3, 0], [0, 3], [3, 0], [0, 3]]) for (let i = 0; i < Math.max(dx, dz); i++) { x += Math.sign(dx); z += Math.sign(dz); cells.push([x, z]); }
    return cells;
}
if (want('corners')) {
    const trials = Math.min(REPS, 4);
    for (let i = 0; i < trials; i++) {
        for (const command of ['old', 'ext']) {
            if (command === 'ext' && !FLAG) continue;
            const ox = OX + 200 + (command === 'ext' ? 20 : 0), oz = OZ + i * 20;
            await tp(ox + 0.5, Y + 14, oz + 0.5); await sleep(1200);
            await area(ox + 4, oz + 5, 10, Y + 6);
            await conAll([`fill ${ox - 2} ${Y} ${oz - 2} ${ox + 9} ${Y + 3} ${oz + 11} stone`], 100);
            const cells = zigzagCells(ox, oz);
            await conAll(cells.map(([x, z]) => `fill ${x} ${Y} ${z} ${x} ${Y + 1} ${z} air`), 40);
            await equipPath();
            const [sx, sz] = cells[0], [tx, tz] = cells[cells.length - 1];
            await tp(sx + 0.5, Y, sz + 0.5);
            const carved = new Set(cells.flatMap(([x, z]) => [`${x},${Y},${z}`, `${x},${Y + 1},${z}`]));
            const wall = boxCells(ox - 2, Y, oz - 2, ox + 9, Y + 3, oz + 11, (x, y, z) => carved.has(`${x},${y},${z}`));
            corrections = 0;
            const t0 = Date.now();
            const out = command === 'old' ? await cmd(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 60000)
                : await cmd(`!travelTo(${tx}, ${Y}, ${tz}, 0, "dig=false place=false timeout=40")`, 60000);
            const ms = Date.now() - t0;
            await sleep(300);
            const p = bot.entity.position;
            const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0 && Math.abs(p.y - Y) < 1.1;
            const dug = brokenOf(wall);
            note('corners', `tunnel ${command === 'old' ? '!goToCoordinates' : '!travelTo'} #${i}: through 4 inside corners, no snag`, ok && dug === 0 && ms < 20000 && corrections < 20,
                `${ms} ms, dug ${dug}, corrections ${corrections}: ${out.trim().replace(/\s+/g, ' ').slice(0, 200)}`, { ms, dug, corrections });
        }
    }
}

// ---------------------------------------------------------------- torch placing: fast check on and off, same placements
if (want('torch')) {
    const runs = {};
    for (const fast of [true, false]) {
        setSettings({ ...SETTINGS, fast_torch_check: fast });
        const cx = OX + (fast ? -60 : -120), cz = OZ;
        await tp(cx + 0.5, Y + 14, cz + 0.5); await sleep(1500);
        await area(cx, cz, 16);
        await conAll([`clear ${NAME}`, `give ${NAME} torch 4`], 120);
        await tp(cx + 0.5, Y, cz + 0.5);
        await sleep(800);
        let searches = 0;
        const origFind = bot.findBlocks;
        bot.findBlocks = function (opts) { searches++; return origFind.call(this, opts); };
        const placed = [];
        const onUpd = (oldB, newB) => { if (newB?.name === 'torch' && oldB?.name !== 'torch') placed.push(newB.position.toString()); };
        bot.on('blockUpdate', onUpd);
        bot.modes.setOn('torch_placing', true);
        const phase = {};
        await sleep(6500); phase.open_ground = placed.length;                 // no torch near: one is placed
        await tp(cx + 3.5, Y, cz + 0.5); await sleep(6000); phase.torch_3_away = placed.length;   // a torch within 6: none
        await tp(cx + 12.5, Y, cz + 0.5); await sleep(6000); phase.moved_12 = placed.length;     // none within 6 again: one more
        await conAll([`clear ${NAME}`], 100); await sleep(1500);
        await tp(cx - 10.5, Y, cz + 0.5); await sleep(500);
        searches = 0;
        await sleep(5000); phase.no_torch_left = placed.length; phase.searches_in_5s_without_torch = searches;
        bot.modes.setOn('torch_placing', false);
        bot.off('blockUpdate', onUpd);
        bot.findBlocks = origFind;
        runs[fast ? 'fast' : 'original'] = { ...phase, placed };
    }
    setSettings(SETTINGS);
    const f = runs.fast, o = runs.original;
    note('torch', 'torch_placing places the same torches with the fast check as with the original order', f.open_ground === 1 && f.torch_3_away === 1 && f.moved_12 === 2 && f.no_torch_left === 2
        && o.open_ground === f.open_ground && o.torch_3_away === f.torch_3_away && o.moved_12 === f.moved_12 && o.no_torch_left === f.no_torch_left, JSON.stringify(runs));
    note('torch', 'with no torch in the inventory the fast check runs no block search (original: two per modes tick)',
        f.searches_in_5s_without_torch === 0 && o.searches_in_5s_without_torch >= 20, `fast ${f.searches_in_5s_without_torch}, original ${o.searches_in_5s_without_torch} searches in 5 s`);
    // cost per call on the live world (torch_placing on, no torch in the inventory: the idle case)
    bot.modes.setOn('torch_placing', true);
    const per = {};
    for (const fast of [false, true, false, true]) {
        setSettings({ ...SETTINGS, fast_torch_check: fast });
        const n = 400;
        const t0 = process.hrtime.bigint();
        for (let i = 0; i < n; i++) world.shouldPlaceTorch(bot);
        const us = Number(process.hrtime.bigint() - t0) / 1000 / n;
        (per[fast ? 'fast' : 'original'] ||= []).push(+us.toFixed(1));
    }
    bot.modes.setOn('torch_placing', false);
    setSettings(SETTINGS);
    note('torch', 'shouldPlaceTorch cost per call with no torch in the inventory (microseconds)', Math.max(...per.fast) * 10 < Math.min(...per.original), JSON.stringify(per));
}

// ---------------------------------------------------------------- lazy loading: viewer and vision camera still start when enabled
function httpStatus(port) {
    return new Promise((resolve) => {
        const req = http.get({ host: '127.0.0.1', port, path: '/', timeout: 3000 }, (res) => { res.resume(); resolve(res.statusCode); });
        req.on('error', () => resolve(null)); req.on('timeout', () => { req.destroy(); resolve(null); });
    });
}
if (want('viewer')) {
    const { addBrowserViewer } = await import(U(`${MC}/src/agent/vision/browser_viewer.js`));
    setSettings({ ...SETTINGS, render_bot_view: true });
    const t0 = Date.now();
    addBrowserViewer(bot, 642);
    let status = null;
    for (let i = 0; i < 60 && !status; i++) { await sleep(500); status = await httpStatus(3642); }
    note('viewer', 'render_bot_view: prismarine-viewer is imported on demand and serves the bot view', status === 200, `HTTP ${status} after ${Date.now() - t0} ms`);
    try { bot.viewer?.close(); } catch (e) { console.log('viewer close', e.message); }
    setSettings(SETTINGS);
    await sleep(500);
    note('viewer', 'viewer port closed again', (await httpStatus(3642)) === null, '');

    const { VisionInterpreter } = await import(U(`${MC}/src/agent/vision/vision_interpreter.js`));
    const vagent = { name: NAME, bot, prompter: { vision_model: { sendVisionRequest: async () => 'stub' }, promptVision: async () => 'stub image description' },
        history: { getHistory: () => [] } };
    const t1 = Date.now();
    const vi = new VisionInterpreter(vagent, true);
    const ready = await withTimeout(vi.camera_ready.then(() => 'ready', e => 'error ' + e?.message), 60000);
    let shot = null;
    if (ready === 'ready') {
        const r = await withTimeout(vi.lookAtPosition(Math.floor(bot.entity.position.x) + 3, Y, Math.floor(bot.entity.position.z)).catch(e => 'ERR ' + e.message), 90000);
        shot = r && r.__timeout ? 'TIMEOUT' : r;
    }
    const files = fs.existsSync(path.join(OUT_DIR, 'bots', NAME, 'screenshots')) ? fs.readdirSync(path.join(OUT_DIR, 'bots', NAME, 'screenshots')) : [];
    note('viewer', 'allow_vision: the camera module is imported on demand and !lookAtPosition captures an image', ready === 'ready' && files.some(f => f.endsWith('.jpg')),
        `camera ${JSON.stringify(ready)} after ${Date.now() - t1} ms; lookAtPosition: ${JSON.stringify(shot)?.slice(0, 200)}; screenshots ${JSON.stringify(files)}`);
}

// ---------------------------------------------------------------- summary
looping = false;
const fails = results.filter(r => r.pass === false);
const summary = { mode: MODE, groups: [...GROUPS], total: results.length, pass: results.filter(r => r.pass).length, fail: fails.length, kills: record.kills, failed: fails.map(r => r.group + ': ' + r.message) };
fs.writeFileSync(path.join(OUT_DIR, 'summary.json'), JSON.stringify(summary, null, 2));
console.log('\nSUMMARY', JSON.stringify(summary, null, 2));
try { bot.quit(); } catch (_) {}
await sleep(500);
process.exit(0);
