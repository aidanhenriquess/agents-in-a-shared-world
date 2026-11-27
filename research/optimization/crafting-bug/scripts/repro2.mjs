// Crafting reproduction, one clean inventory per trial.
// Usage: node repro2.mjs <mode> [reps] [trace] [only=<substr>]
//   mode: plain        bare mineflayer 4.39 bot.craft
//         plain+main   bare bot + main run's movement_fixes (stateId per window, resync on close)
//         plain+fix    bare bot + this task's craft fix (src/utils/craft_fix.js in the code copy)
//         skill        Mindcraft skills.craftRecipe (code copy, extended_commands from env EXT=1)
//         command      Mindcraft !craftRecipe through executeCommand (fake agent)
import fs from 'fs';
import path from 'path';
import { pathToFileURL } from 'url';
import { PORT, sleep, con, conAll, serverInv, clientInv, diffInv, mcRequire, waitSpawn, withTimeout, tracePackets, logSize, logTail } from './common.mjs';

const U = (p) => pathToFileURL(p).href;
const MODE = process.argv[2] || 'plain';
const REPS = parseInt(process.argv[3] || '1');
const TRACE = process.argv.includes('trace');
const ONLY = (process.argv.find(a => a.startsWith('only=')) || '').slice(5);
const MC = process.env.MC_DIR || '<SCRATCH>/opt/crafting-bug/mindcraft';
const EXT = process.env.EXT === '1';
const OUT = process.env.OUT || path.join(path.dirname(new URL(import.meta.url).pathname), '..', 'out', `repro2_${MODE}${EXT ? '_ext' : ''}${process.env.CRAFT_FIX === '0' ? '_nocraftfix' : ''}_${Date.now()}.json`);
const require = mcRequire(MC);
const Vec3 = require('vec3');
const mcd = require('minecraft-data')('1.21.11');
const NAME = (process.env.BOTNAME || 'CraftBot');
const Y = -60;
const AX = parseInt(process.env.AREA_X || '0');

let bot, skills, cmdIndex, agent, world, cf;
if (MODE.startsWith('plain')) {
    const mineflayer = require('mineflayer');
    bot = mineflayer.createBot({ host: '127.0.0.1', port: PORT, username: NAME, auth: 'offline', version: '1.21.11' });
    if (MODE === 'plain+main') {
        const mf = await import(U(`${MC}/src/utils/movement_fixes.js`));
        mf.applyMovementFixes(bot);
    }
    if (MODE === 'plain+fix' || MODE === 'plain+main+fix') {
        cf = await import(U(`${MC}/src/utils/craft_fix.js`));
    }
    if (MODE === 'plain+main+fix') {
        const mf = await import(U(`${MC}/src/utils/movement_fixes.js`));
        mf.applyMovementFixes(bot);
    }
} else {
    const { default: baseSettings } = await import(U(`${MC}/settings.js`));
    const { setSettings } = await import(U(`${MC}/src/agent/settings.js`));
    setSettings({ ...baseSettings, minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline',
        extended_commands: EXT, blocked_actions: [], allow_insecure_coding: false,
        ...(process.env.CRAFT_FIX === '0' ? { craft_fix: false } : {}) });
    const mcdata = await import(U(`${MC}/src/utils/mcdata.js`));
    skills = await import(U(`${MC}/src/agent/library/skills.js`));
    world = await import(U(`${MC}/src/agent/library/world.js`));
    cmdIndex = await import(U(`${MC}/src/agent/commands/index.js`));
    bot = mcdata.initBot(NAME);
    bot.output = '';
    bot.interrupt_code = false;
    bot.modes = { isOn: () => false, pause() {}, unpause() {}, exists: () => false };
    agent = {
        name: NAME, bot, blocked_actions: [],
        actions: {
            async runAction(label, fn) {
                bot.output = ''; bot.interrupt_code = false;
                try { await fn(); } catch (err) {
                    return { success: false, message: bot.output + '!!Code threw exception!! ' + (err?.stack || err), interrupted: false, timedout: false };
                }
                const out = bot.output; bot.output = '';
                return { success: true, message: out, interrupted: false, timedout: false };
            },
        },
        requestInterrupt() { bot.interrupt_code = true; },
        clearBotLogs() {},
    };
}
bot.on('kicked', r => console.log('[kicked]', JSON.stringify(r)));
bot.on('error', e => console.log('[error]', e?.message));
await waitSpawn(bot, NAME);
const trace = [];
if (TRACE) tracePackets(bot, trace);
await sleep(1500);
await conAll([`op ${NAME}`, `gamemode survival ${NAME}`, 'difficulty peaceful', 'time set day', 'gamerule advance_time false', 'weather clear',
    `fill ${AX - 8} ${Y} -8 ${AX + 8} ${Y + 3} 8 air`, `fill ${AX - 8} ${Y - 1} -8 ${AX + 8} ${Y - 1} 8 grass_block`, `tp ${NAME} ${AX} ${Y} 0`, `clear ${NAME}`]);
await sleep(1000);

const TABLE = { x: AX + 2, y: Y, z: 0 };
const FAR_TABLE = { x: AX + 7, y: Y, z: 0 };

// trial definitions: give list, item, count, table placement, variant
const TRIALS = [
    { label: 'planks x1', give: ['oak_log 3', 'dirt 20'], item: 'oak_planks', count: 1, per: 4 },
    { label: 'planks x3', give: ['oak_log 5', 'birch_log 2', 'dirt 20'], item: 'oak_planks', count: 3, per: 4 },
    { label: 'sticks x1', give: ['oak_planks 3', 'dirt 20'], item: 'stick', count: 1, per: 4 },
    { label: 'sticks x2', give: ['oak_planks 6', 'oak_log 2'], item: 'stick', count: 2, per: 4 },
    { label: 'crafting_table x1', give: ['oak_planks 5', 'stick 2'], item: 'crafting_table', count: 1, per: 1 },
    { label: 'wooden_pickaxe x1 (table)', give: ['oak_planks 4', 'stick 3', 'dirt 10'], item: 'wooden_pickaxe', count: 1, per: 1, table: TABLE },
    { label: 'wooden_pickaxe x2 (table)', give: ['oak_planks 7', 'stick 5'], item: 'wooden_pickaxe', count: 2, per: 1, table: TABLE },
    { label: 'wooden_pickaxe x1 (split stacks)', give: ['oak_planks 1', 'dirt 5', 'oak_planks 1', 'cobblestone 3', 'oak_planks 1', 'stick 1', 'stick 1'], item: 'wooden_pickaxe', count: 1, per: 1, table: TABLE, split: true },
    { label: 'wooden_pickaxe x1 (table pre-opened)', give: ['oak_planks 4', 'stick 3'], item: 'wooden_pickaxe', count: 1, per: 1, table: TABLE, preOpen: true },
    { label: 'wooden_pickaxe x1 (table 7 away)', give: ['oak_planks 4', 'stick 3'], item: 'wooden_pickaxe', count: 1, per: 1, table: FAR_TABLE },
    { label: 'stone_pickaxe x1 (table)', give: ['cobblestone 5', 'stick 3', 'oak_planks 2'], item: 'stone_pickaxe', count: 1, per: 1, table: TABLE },
    { label: 'furnace x1 (table)', give: ['cobblestone 9', 'oak_log 1'], item: 'furnace', count: 1, per: 1, table: TABLE },
    { label: 'chest x1 (table)', give: ['oak_planks 9', 'stick 1'], item: 'chest', count: 1, per: 1, table: TABLE },
    { label: 'wooden_pickaxe x1 (carried table)', give: ['oak_planks 4', 'stick 3', 'crafting_table 1'], item: 'wooden_pickaxe', count: 1, per: 1, carried: true, skillOnly: true },
];

async function prepare(t) {
    con(`clear ${NAME}`); await sleep(250);
    con(`fill ${AX - 8} ${Y} -8 ${AX + 8} ${Y + 3} 8 air`); await sleep(150);
    con(`tp ${NAME} ${AX} ${Y} 0`); await sleep(150);
    if (t.table) { con(`setblock ${t.table.x} ${t.table.y} ${t.table.z} crafting_table`); await sleep(150); }
    if (t.split) {
        // separate stacks in distinct slots via item replace
        const slots = ['hotbar.0', 'hotbar.3', 'inventory.4', 'inventory.10', 'inventory.20', 'hotbar.7', 'inventory.15'];
        for (let i = 0; i < t.give.length; i++) { const [it, n] = t.give[i].split(' '); con(`item replace entity ${NAME} ${slots[i]} with ${it} ${n}`); await sleep(100); }
    } else {
        for (const g of t.give) { con(`give ${NAME} ${g}`); await sleep(100); }
    }
    // wait until the client view equals the server view
    const t0 = Date.now();
    while (Date.now() - t0 < 6000) {
        await sleep(400);
        const s = await serverInv(NAME);
        if (JSON.stringify(diffInv(clientInv(bot), s)) === '{}') return s;
    }
    return null;
}

async function runCraft(t, tableBlock) {
    if (MODE.startsWith('plain')) {
        const recipes = bot.recipesFor(mcd.itemsByName[t.item].id, null, 1, tableBlock);
        if (!recipes.length) return { err: 'no recipe (client inventory)' };
        if (t.preOpen) { await bot.openBlock(tableBlock); }
        if (cf) await cf.craftSynced(bot, recipes[0], t.count, tableBlock);
        else await bot.craft(recipes[0], t.count, tableBlock);
        return {};
    }
    if (MODE === 'skill') {
        bot.output = '';
        if (t.preOpen) { await bot.openBlock(tableBlock); }
        const ok = await skills.craftRecipe(bot, t.item, t.count);
        return { ok, out: bot.output.trim() };
    }
    if (MODE === 'command') {
        if (t.preOpen) { await bot.openBlock(tableBlock); }
        const r = await cmdIndex.executeCommand(agent, `!craftRecipe("${t.item}", ${t.count})`);
        return { out: typeof r === 'string' ? r.trim() : JSON.stringify(r) };
    }
}

const results = [];
for (let rep = 0; rep < REPS; rep++) {
    for (const t of TRIALS) {
        if (ONLY && !t.label.includes(ONLY)) continue;
        if (t.skillOnly && MODE.startsWith('plain')) continue;
        const sBefore = await prepare(t);
        const rec = { rep, label: t.label, item: t.item, count: t.count, expected: t.count * t.per };
        if (!sBefore) { rec.err = 'prepare: client/server mismatch before craft'; results.push(rec); console.log(JSON.stringify(rec)); continue; }
        const before = clientInv(bot);
        const tableBlock = t.table ? bot.blockAt(new Vec3(t.table.x, t.table.y, t.table.z)) : null;
        trace.push(`---- ${rep} ${t.label}`);
        const logFrom = logSize();
        const t0 = Date.now();
        try {
            const r = await withTimeout(runCraft(t, tableBlock), 30000);
            if (r && r.__timeout) rec.err = 'TIMEOUT 30s';
            else Object.assign(rec, r);
        } catch (e) { rec.err = e.message; }
        rec.ms = Date.now() - t0;
        rec.immediate = (clientInv(bot)[t.item] || 0) - (before[t.item] || 0);
        rec.windowOpenAfter = bot.currentWindow ? bot.currentWindow.type : null;
        await sleep(1000);
        rec.client1s = (clientInv(bot)[t.item] || 0) - (before[t.item] || 0);
        const s1 = await serverInv(NAME);
        rec.server1s = (s1[t.item] || 0) - (sBefore[t.item] || 0);
        await sleep(3000);
        const s5 = await serverInv(NAME);
        rec.server5s = (s5[t.item] || 0) - (sBefore[t.item] || 0);
        rec.client5s = (clientInv(bot)[t.item] || 0) - (before[t.item] || 0);
        const mm = diffInv(clientInv(bot), s5);
        rec.clientServerMismatch5s = Object.keys(mm).length ? mm : null;
        // lost items: server total before vs after (ingredients consumed beyond recipe)
        rec.serverDelta = diffInv(sBefore, s5);
        rec.pass = rec.server5s === rec.expected && rec.immediate === rec.expected && !rec.clientServerMismatch5s && !rec.err;
        const lt = logTail(logFrom).replace(/\x1b\[[0-9;]*m/g, '').split('\n').filter(l => /WARN|ERROR|kick|Exception|moved wrongly|too quickly/i.test(l));
        if (lt.length) rec.serverLog = lt.slice(0, 5);
        if (bot.currentWindow) { try { bot.closeWindow(bot.currentWindow); } catch (_) {} await sleep(300); }
        results.push(rec);
        console.log(JSON.stringify(rec));
        fs.writeFileSync(OUT, JSON.stringify({ mode: MODE, ext: EXT, results }, null, 1));
    }
}

console.log('\nSUMMARY mode=' + MODE + ' ext=' + EXT);
const byLabel = {};
for (const r of results) { (byLabel[r.label] ||= { n: 0, pass: 0, srvOk: 0, immOk: 0, err: 0, ms: 0 }); const b = byLabel[r.label]; b.n++; b.pass += r.pass ? 1 : 0; b.srvOk += r.server5s === r.expected ? 1 : 0; b.immOk += r.immediate === r.expected ? 1 : 0; b.err += r.err ? 1 : 0; b.ms += r.ms || 0; }
for (const [l, b] of Object.entries(byLabel)) console.log(`${l.padEnd(38)} pass ${b.pass}/${b.n}  server-got-item ${b.srvOk}/${b.n}  immediate-count-ok ${b.immOk}/${b.n}  errors ${b.err}  avg ${Math.round(b.ms / b.n)} ms`);
if (TRACE) fs.writeFileSync(OUT.replace('.json', '_trace.txt'), trace.join('\n'));
console.log('saved', OUT);
bot.quit(); await sleep(500); process.exit(0);
