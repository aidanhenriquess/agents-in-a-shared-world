// Live re-check for review-command-defaults (Part 1: Q23, Q24, Q26, Q28, Q32, Q45) on Paper 1.21.11, port 25673.
// Based on ../build-command-defaults/live_defaults.mjs (same fake agent and console driving), plus the review's extra Q28
// cases (full hotbar, no harvesting tool, a falling block above the cell, bare "replace") and a Q45 off-hand case.
// Usage: CONSOLE=<server>/console_in.txt node live_review.mjs [group]
import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import { fileURLToPath, pathToFileURL } from 'url';
const U = (p) => pathToFileURL(p).href;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const MC = process.env.MC_TREE || '<BENCH>/mindcraft-ce';
const PORT = 25673;
const CONSOLE = process.env.CONSOLE || path.join(HERE, 'console_in.txt');
const RESULTS = path.join(HERE, process.env.RESULTS || 'results_live.json');

const { default: baseSettings } = await import(U(`${MC}/settings.js`));
const { setSettings, default: settings } = await import(U(`${MC}/src/agent/settings.js`));
setSettings({
    ...baseSettings,
    minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline',
    extended_commands: true, blocked_actions: [], allow_insecure_coding: false,
});

const mcdata = await import(U(`${MC}/src/utils/mcdata.js`));
const cmdIndex = await import(U(`${MC}/src/agent/commands/index.js`));
const { MemoryStore } = await import(U(`${MC}/src/agent/ext/memory_store.js`));
const { MessageLog } = await import(U(`${MC}/src/agent/ext/message_log.js`));
const { EventLog } = await import(U(`${MC}/src/agent/ext/event_log.js`));
const world = await import(U(`${MC}/src/agent/library/world.js`));
const { createRequire } = await import('module');
const require = createRequire(`${MC}/package.json`);
const mineflayer = require('mineflayer');
const Vec3 = require('vec3');

const sleep = ms => new Promise(r => setTimeout(r, ms));
function con(cmd) { fs.appendFileSync(CONSOLE, cmd + '\n'); }
async function conAll(cmds, gap = 120) { for (const c of cmds) { con(c); await sleep(gap); } }

function waitSpawn(bot, label) {
    return new Promise((resolve, reject) => {
        const t = setTimeout(() => reject(new Error(label + ' spawn timeout')), 30000);
        bot.once('spawn', () => { clearTimeout(t); resolve(); });
        bot.once('error', e => { clearTimeout(t); reject(e); });
        bot.once('kicked', r => { clearTimeout(t); reject(new Error('kicked ' + JSON.stringify(r))); });
    });
}

const bot = mcdata.initBot('TestBot');
bot.output = '';
bot.interrupt_code = false;
bot.modes = { isOn: () => false, pause() {}, unpause() {}, exists: () => false };
bot.on('kicked', r => console.log('[TestBot kicked]', JSON.stringify(r)));
bot.on('error', e => console.log('[TestBot error]', e?.message));
await waitSpawn(bot, 'TestBot');
const other = mineflayer.createBot({ host: '127.0.0.1', port: PORT, username: 'OtherBot', auth: 'offline', version: '1.21.11' });
other.on('kicked', r => console.log('[OtherBot kicked]', JSON.stringify(r)));
other.on('error', e => console.log('[OtherBot error]', e?.message));
await waitSpawn(other, 'OtherBot');
await sleep(1500);

const memory = new MemoryStore();
const messages = new MessageLog(bot, { max: 500 }).attach();
const events = new EventLog(bot).attach();
bot.ext = { memory, messages, events };
let lastRun = null;
const agent = {
    name: 'TestBot', bot, blocked_actions: [], memory_bank: memory,
    ext: { memory, messages, events },
    prompter: { skill_libary: null, profile: {} },
    actions: {
        async runAction(label, fn, opts = {}) {
            bot.output = ''; bot.interrupt_code = false;
            lastRun = { label, opts };
            try { await fn(); }
            catch (err) {
                const m = bot.output + '!!Code threw exception!! ' + (err?.stack || err);
                return { success: false, message: m, interrupted: bot.interrupt_code, timedout: false };
            }
            const out = bot.output; bot.output = '';
            return { success: true, message: out, interrupted: bot.interrupt_code, timedout: false };
        },
    },
    requestInterrupt() { bot.interrupt_code = true; },
};

const results = [];
function save() { fs.writeFileSync(RESULTS, JSON.stringify(results, null, 2)); }
async function withTimeout(p, ms) {
    let t; const to = new Promise(r => { t = setTimeout(() => r({ __timeout: true }), ms); });
    const v = await Promise.race([p, to]); clearTimeout(t); return v;
}
async function cmd(group, message, { timeout = 120000, check = null } = {}) {
    const t0 = Date.now();
    const startPos = bot.entity.position.floored().toString();
    let out, err = null, parsed = null;
    try {
        parsed = cmdIndex.parseCommandMessage(message);
        if (typeof parsed === 'string') { out = 'PARSE: ' + parsed; }
        else {
            const r = await withTimeout(cmdIndex.executeCommand(agent, message), timeout);
            if (r && r.__timeout) { bot.interrupt_code = true; out = 'HARNESS TIMEOUT'; await sleep(2000); }
            else out = r;
        }
    } catch (e) { err = e?.stack || String(e); }
    let checkRes = null;
    if (check) { try { await sleep(500); checkRes = await check(out); } catch (e) { checkRes = 'check threw ' + e; } }
    const rec = { group, message, args: typeof parsed === 'object' ? parsed?.args : null, ms: Date.now() - t0, out: out === undefined ? '(undefined)' : out, err, check: checkRes, startPos, endPos: bot.entity.position.floored().toString() };
    results.push(rec); save();
    console.log(`\n=== [${group}] ${message}  args=${JSON.stringify(rec.args)} [${rec.ms}ms] ${startPos} -> ${rec.endPos}\n${typeof out === 'string' ? out.trim() : JSON.stringify(out)}${err ? '\nERR ' + err : ''}${checkRes != null ? '\nCHECK ' + JSON.stringify(checkRes) : ''}`);
    lastRun = null;
    return out;
}
function note(group, message, out) {
    results.push({ group, message, out }); save();
    console.log(`\n--- [${group}] ${message}\n${typeof out === 'string' ? out : JSON.stringify(out)}`);
}
const bname = (x, y, z) => { const b = bot.blockAt(new Vec3(x, y, z)); return b ? b.name : 'unloaded'; };
const inv = (name) => bot.inventory.items().filter(i => i.name === name).reduce((a, i) => a + i.count, 0);
const itemsNear = (name, center, r) => Object.values(bot.entities).filter(e => e.name === 'item' && e.position.distanceTo(center) <= r)
    .map(e => { const d = e.getDroppedItem?.(); return d ? { name: d.name, count: d.count, at: e.position.floored().toString() } : null; })
    .filter(d => d && (!name || d.name === name));

const Y = -60;
async function setup() {
    await conAll([
        'op TestBot', 'op OtherBot', 'gamemode survival TestBot', 'gamemode survival OtherBot',
        'time set day', 'weather clear', 'gamerule advance_time false', 'gamerule doDaylightCycle false',
        'kill @e[type=!player]',
        `fill -30 ${Y} -30 30 ${Y + 6} 30 air`, `fill -30 -61 -30 30 -61 30 grass_block`,
        'tp TestBot 0 -60 0', 'tp OtherBot 25 -60 25',
        'clear TestBot', 'clear OtherBot', 'effect clear TestBot',
        'effect give TestBot resistance 600 4 true',
    ], 150);
    await sleep(1500);
    await conAll(['kill @e[type=item]'], 100);
    await sleep(800);
}

// ---------------------------------------------------------------------------
async function q23() {
    const g = 'Q23';
    // !findEntities: one cow at 10 blocks, one at 20 blocks; default radius 16
    await conAll([`summon cow 10 ${Y} 0 {NoAI:1b,PersistenceRequired:1b}`, `summon cow 0 ${Y} 20 {NoAI:1b,PersistenceRequired:1b}`], 150);
    await sleep(1500);
    await cmd(g, '!findEntities("cow")');
    await cmd(g, '!findEntities("cow", 32)');
    // !findBlocks: 12 gold blocks within 16 blocks and one at 20; default radius 16, count 10
    const gold = [];
    for (let i = 0; i < 12; i++) gold.push(`setblock ${-3 - i} ${Y} -3 gold_block`);
    gold.push(`setblock -20 ${Y} 0 gold_block`);
    await conAll(gold, 60);
    await sleep(1200);
    await cmd(g, '!findBlocks("gold_block")');
    await cmd(g, '!findBlocks("gold_block", 24, 20)');
    // !attackEntity with only the target: stopAtOwnHealth 0, maxSeconds 30
    await conAll(['give TestBot iron_sword', `summon zombie 3 ${Y} 3 {NoAI:1b,PersistenceRequired:1b}`], 200);
    await sleep(1500);
    await cmd(g, '!equipToSlot("iron_sword", "hand")');
    await cmd(g, '!attackEntity("zombie")', { check: () => ({ zombiesLeft: Object.values(bot.entities).filter(e => e.name === 'zombie').length, health: bot.health }) });
    await conAll(['kill @e[type=item]'], 100);
    await sleep(800);
    // !tossItem with only item and count: toward "here"
    await conAll(['give TestBot dirt 5'], 100);
    await sleep(1000);
    const before = inv('dirt');
    await cmd(g, '!tossItem("dirt", "2")', { check: () => ({ dirtBefore: before, dirtAfter: inv('dirt'), dirtOnGround: itemsNear('dirt', bot.entity.position, 6) }) });
    await sleep(2500);
    await conAll(['kill @e[type=item]'], 100);
    await sleep(800);
    // !collectDroppedItems with only the item: radius 16 (one stack at 7 blocks, one at 22 blocks)
    await conAll([
        `summon item 7 ${Y} 0 {Item:{id:"minecraft:oak_sapling",count:3},PickupDelay:0s}`,
        `summon item -22 ${Y} 0 {Item:{id:"minecraft:oak_sapling",count:2},PickupDelay:0s}`,
    ], 150);
    await sleep(1500);
    const sBefore = inv('oak_sapling');
    await cmd(g, '!collectDroppedItems("oak_sapling")', { check: () => ({ saplingsBefore: sBefore, saplingsAfter: inv('oak_sapling'), stillOnGround: itemsNear('oak_sapling', new Vec3(0, Y, 0), 40) }) });
    await cmd(g, '!travelTo(0, -60, 0, 0)');
}

async function q24() {
    await cmd('Q24', '!getCraftingPlan("stick")');
    await cmd('Q24', '!getCraftingPlan("stick", 3)');
}

async function q26() {
    const g = 'Q26';
    await conAll(['give TestBot diamond_pickaxe', `fill 3 ${Y} -6 5 ${Y} -6 stone`, `fill 3 ${Y} 8 5 ${Y} 8 stone`, 'kill @e[type=item]'], 150);
    await sleep(1500);
    const c0 = inv('cobblestone');
    await cmd(g, `!breakBlocksInRegion(3, ${Y}, -6, 5, ${Y}, -6, "stone")`, {
        check: () => ({ cobbleBefore: c0, cobbleAfter: inv('cobblestone'), blocks: [3, 4, 5].map(x => bname(x, Y, -6)), dropsLeft: itemsNear('cobblestone', new Vec3(4, Y, -6), 4) }),
    });
    await sleep(500);
    const c1 = inv('cobblestone');
    await cmd(g, `!breakBlocksInRegion(3, ${Y}, 8, 5, ${Y}, 8, "stone", "pickup=true")`, {
        check: () => ({ cobbleBefore: c1, cobbleAfter: inv('cobblestone'), blocks: [3, 4, 5].map(x => bname(x, Y, 8)), dropsLeft: itemsNear('cobblestone', new Vec3(4, Y, 8), 4) }),
    });
    await conAll(['kill @e[type=item]'], 100);
    await cmd(g, '!travelTo(0, -60, 0, 0)');
}

async function q28() {
    const g = 'Q28';
    await conAll(['give TestBot oak_planks 8', `setblock 2 ${Y} 2 stone`, `setblock -2 ${Y} 2 bedrock`, `setblock 2 ${Y} -2 stone`, 'kill @e[type=item]'], 150);
    await sleep(1500);
    await cmd(g, `!placeBlockAt("oak_planks", 2, ${Y}, 2)`, { check: () => bname(2, Y, 2) });
    await cmd(g, `!placeBlockAt("oak_planks", 2, ${Y}, 2, "auto", "replace=false")`, { check: () => bname(2, Y, 2) });
    const p0 = inv('oak_planks');
    await cmd(g, `!placeBlockAt("oak_planks", 2, ${Y}, 2, "auto", "replace=true")`, {
        check: () => ({ block: bname(2, Y, 2), planksBefore: p0, planksAfter: inv('oak_planks'), cobbleDrop: itemsNear('cobblestone', new Vec3(2, Y, 2), 3) }),
    });
    await cmd(g, `!placeBlockAt("oak_planks", 2, ${Y}, 2, "auto", "replace=true")`, { check: () => bname(2, Y, 2) });
    await cmd(g, `!placeBlockAt("glass", 2, ${Y}, -2, "auto", "replace=true")`, { check: () => bname(2, Y, -2) });
    await cmd(g, `!placeBlockAt("oak_planks", -2, ${Y}, 2, "auto", "replace=true")`, { check: () => bname(-2, Y, 2) });
    // the cell the bot stands in: the bot steps out, then places
    await conAll([`setblock 0 ${Y - 1} 6 stone`, `setblock 0 ${Y} 6 dirt`], 150);
    await sleep(800);
    await cmd(g, `!placeBlockAt("oak_planks", 0, ${Y}, 6, "auto", "replace=true")`, { check: () => bname(0, Y, 6) });
    await conAll(['kill @e[type=item]'], 100);
}

async function q32() {
    const g = 'Q32';
    await conAll([`setblock 0 ${Y} 3 chest[facing=north]{Items:[{Slot:0b,id:"minecraft:apple",count:2}]}`, 'tp OtherBot 25 -60 25'], 150);
    await sleep(1500);
    await cmd(g, '!travelTo(0, -60, 1, 0)');
    // the bot opens the chest itself, with no other player near
    await cmd(g, `!inspectContainerAt(0, ${Y}, 3)`);
    await sleep(1500);
    // another player opens and closes it next to the bot
    con('tp OtherBot 1 -60 4');
    await sleep(2000);
    try {
        const chest = other.blockAt(new Vec3(0, Y, 3));
        const w = await other.openContainer(chest);
        await sleep(1000);
        w.close();
    } catch (e) { note(g, 'OtherBot open failed', String(e)); }
    await sleep(1500);
    await cmd(g, '!getEventLog("containers", 120)');
    const raw = events.query({ kinds: 'chestLidMove' }).map(e => ({ open: e.open, viewers: e.viewers, nearbyPlayers: e.nearbyPlayers }));
    note(g, 'raw chestLidMove entries (newest first)', raw);
    con('tp OtherBot 25 -60 25');
}

async function q45() {
    const g = 'Q45';
    await conAll(['clear TestBot iron_helmet', 'clear TestBot iron_boots', 'item replace entity TestBot armor.head with iron_helmet',
        'item replace entity TestBot armor.feet with iron_boots', 'give TestBot iron_helmet 1', 'give TestBot iron_ingot 5'], 200);
    await sleep(2000);
    note(g, 'slots 5-8 and the spare helmet', { head: bot.inventory.slots[5]?.name ?? null, torso: bot.inventory.slots[6]?.name ?? null,
        legs: bot.inventory.slots[7]?.name ?? null, feet: bot.inventory.slots[8]?.name ?? null, carriedHelmets: inv('iron_helmet') });
    await cmd(g, '!inventory');
    await cmd(g, '!getCraftingPlan("iron_helmet")');
    note(g, 'getInventoryCounts (upstream_fixes follows extended_commands = on)', world.getInventoryCounts(bot));
    settings.upstream_fixes = false;
    note(g, 'getInventoryCounts with upstream_fixes=false (the old count)', world.getInventoryCounts(bot));
    await cmd(g, '!inventory');
    delete settings.upstream_fixes;
}


// Review extras for Q28: the cases the build's live run did not reach.
async function q28x() {
    const g = 'Q28x';
    // (a) Full hotbar, placement item in the selected slot, the best tool in the main inventory: the break equips the tool
    // through mineflayer's LRU hotbar slot, which swaps the planks out of the selected slot. The placement must still use
    // the planks (the Item found before the break must not point at the tool's slot).
    await conAll(['clear TestBot', 'kill @e[type=item]', `setblock 6 ${Y} -4 stone`], 150);
    const fill = [];
    for (let i = 0; i < 9; i++) fill.push(`item replace entity TestBot hotbar.${i} with oak_planks 1`);
    fill.push('item replace entity TestBot inventory.0 with diamond_pickaxe');
    await conAll(fill, 80);
    await sleep(1500);
    bot.setQuickBarSlot(0);
    await sleep(500);
    const slotsBefore = Array.from({ length: 10 }, (_, i) => bot.inventory.slots[i === 9 ? 9 : 36 + i]?.name ?? null);
    note(g, 'hotbar 0-8 and slot 9 before', { slots: slotsBefore, held: bot.heldItem?.name ?? null, quickBarSlot: bot.quickBarSlot });
    await cmd(g, `!placeBlockAt("oak_planks", 6, ${Y}, -4, "auto", "replace=true")`, {
        check: () => ({ block: bname(6, Y, -4), held: bot.heldItem?.name ?? null, planks: inv('oak_planks'),
            slots: Array.from({ length: 10 }, (_, i) => bot.inventory.slots[i === 9 ? 9 : 36 + i]?.name ?? null) }),
    });
    // (b) No tool that harvests the block: the block breaks with no drop (the !breakBlockAt rule), then the place goes on.
    await conAll(['clear TestBot', 'kill @e[type=item]', 'give TestBot oak_planks 4', `setblock 6 ${Y} -6 stone`], 150);
    await sleep(1500);
    await cmd(g, `!placeBlockAt("oak_planks", 6, ${Y}, -6, "auto", "replace=true")`, {
        check: () => ({ block: bname(6, Y, -6), drops: itemsNear(null, new Vec3(6, Y, -6), 4) }),
    });
    // (c) A falling block above the cell: breaking the cell lets the sand fall into it.
    await conAll(['kill @e[type=item]', 'give TestBot diamond_pickaxe', `setblock 8 ${Y} -4 stone`, `setblock 8 ${Y + 1} -4 sand`], 150);
    await sleep(1500);
    await cmd(g, `!placeBlockAt("oak_planks", 8, ${Y}, -4, "auto", "replace=true")`, {
        check: async () => { await sleep(1500); return { cell: bname(8, Y, -4), above: bname(8, Y + 1, -4), above2: bname(8, Y + 2, -4) }; },
    });
    // (d) A bare "replace" token is true.
    await conAll([`setblock 10 ${Y} -4 dirt`], 150);
    await sleep(800);
    await cmd(g, `!placeBlockAt("oak_planks", 10, ${Y}, -4, "auto", "replace")`, { check: () => bname(10, Y, -4) });
    await conAll(['kill @e[type=item]'], 100);
    await cmd(g, '!travelTo(0, -60, 0, 0)');
}

// Review extra for Q45: the off hand still counts, a worn piece is not crafting material for !getCraftingPlan.
async function q45x() {
    const g = 'Q45x';
    await conAll(['clear TestBot', 'item replace entity TestBot armor.chest with iron_chestplate', 'item replace entity TestBot weapon.offhand with torch 5',
        'give TestBot oak_log 2'], 150);
    await sleep(1500);
    note(g, 'getInventoryCounts (fix on)', world.getInventoryCounts(bot));
    await cmd(g, '!inventory');
    settings.upstream_fixes = false;
    note(g, 'getInventoryCounts with upstream_fixes=false', world.getInventoryCounts(bot));
    delete settings.upstream_fixes;
}

try {
    await setup();
    const only = process.argv[2];
    for (const [name, fn] of Object.entries({ q23, q24, q26, q28, q28x, q32, q45, q45x })) {
        if (only && only !== name) continue;
        try { await fn(); } catch (e) { note(name, 'GROUP THREW', e?.stack || String(e)); }
    }
} finally {
    save();
    try { messages.detach?.(); events.detach?.(); } catch { /* ignore */ }
    bot.quit(); other.quit();
    await sleep(1000);
    process.exit(0);
}
