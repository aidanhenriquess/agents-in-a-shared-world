// Plain mineflayer 4.39 crafting reproduction on 1.21.11 Paper (no Mindcraft code).
// Usage: node repro_plain.mjs [trace]
import { PORT, sleep, con, conAll, serverInv, clientInv, diffInv, mcRequire, waitSpawn, withTimeout, tracePackets, logSize, logTail } from './common.mjs';

const MC = '<BENCH>/mindcraft-ce';
const require = mcRequire(MC);
const mineflayer = require('mineflayer');
const Vec3 = require('vec3');
const TRACE = process.argv.includes('trace');
const NAME = 'PlainBot';

const bot = mineflayer.createBot({ host: '127.0.0.1', port: PORT, username: NAME, auth: 'offline', version: '1.21.11' });
bot.on('kicked', r => console.log('[kicked]', JSON.stringify(r)));
bot.on('error', e => console.log('[error]', e?.message));
await waitSpawn(bot, NAME);
const trace = [];
if (TRACE) tracePackets(bot, trace);
await sleep(1000);

const Y = -60;
await conAll([`op ${NAME}`, `gamemode survival ${NAME}`, 'time set day', 'gamerule advance_time false', 'kill @e[type=!player]',
    `fill -6 ${Y} -6 6 ${Y + 3} 6 air`, `tp ${NAME} 0 ${Y} 0`, `clear ${NAME}`]);
await sleep(800);

const mcd = require('minecraft-data')('1.21.11');
const results = [];

async function settle() { await sleep(300); }

async function trial(label, item, count, { table = null, preOpen = false } = {}) {
    const before = clientInv(bot);
    const sBefore = await serverInv(NAME);
    const recipes = bot.recipesFor(mcd.itemsByName[item].id, null, 1, table);
    const rec = { label, item, count, nRecipes: recipes.length };
    if (!recipes.length) { rec.err = 'no recipe'; results.push(rec); console.log(JSON.stringify(rec)); return rec; }
    const t0 = Date.now();
    trace.push(`---- ${label}`);
    const logFrom = logSize();
    try {
        if (preOpen) { const w = await bot.openBlock(table); rec.preOpened = w.type; }
        const r = await withTimeout(bot.craft(recipes[0], count, table), 20000);
        if (r && r.__timeout) rec.err = 'TIMEOUT';
    } catch (e) { rec.err = e.message; }
    rec.ms = Date.now() - t0;
    const c0 = clientInv(bot);
    rec.clientImmediate = diffInv(before, c0);
    rec.currentWindow = bot.currentWindow ? bot.currentWindow.type : null;
    await sleep(1000);
    rec.client1s = diffInv(before, clientInv(bot));
    const s1 = await serverInv(NAME);
    rec.server1s = diffInv(sBefore, s1);
    await sleep(3500);
    rec.client5s = diffInv(before, clientInv(bot));
    const s5 = await serverInv(NAME);
    rec.server5s = diffInv(sBefore, s5);
    rec.clientMatchesServer = JSON.stringify(diffInv(clientInv(bot), s5)) === '{}';
    if (!rec.clientMatchesServer) rec.mismatch = diffInv(clientInv(bot), s5);
    const lt = logTail(logFrom).split('\n').filter(l => /WARN|ERROR|moved|kick|Exception/i.test(l));
    if (lt.length) rec.serverLog = lt.slice(0, 5);
    results.push(rec);
    console.log(JSON.stringify(rec));
    return rec;
}

// --- 2x2 crafts ---
await conAll([`give ${NAME} oak_log 16`]); await sleep(800);
await trial('planks x1 (2x2)', 'oak_planks', 1);
await trial('planks x3 (2x2)', 'oak_planks', 3);
await trial('sticks x2 (2x2)', 'stick', 2);
await trial('crafting_table x1 (2x2)', 'crafting_table', 1);

// --- 3x3 at a table placed 2 blocks away ---
con(`setblock 2 ${Y} 0 crafting_table`); await sleep(800);
const table = bot.blockAt(new Vec3(2, Y, 0));
console.log('table block', table?.name);
await trial('wooden_pickaxe x1 (table)', 'wooden_pickaxe', 1, { table });
await trial('wooden_pickaxe x2 (table)', 'wooden_pickaxe', 2, { table });
await trial('sticks x1 via table', 'stick', 1, { table });
await trial('wooden_pickaxe x1 table pre-opened', 'wooden_pickaxe', 1, { table, preOpen: true });
if (bot.currentWindow) { bot.closeWindow(bot.currentWindow); await sleep(500); }

await conAll([`give ${NAME} cobblestone 32`]); await sleep(800);
await trial('stone_pickaxe x1 (table)', 'stone_pickaxe', 1, { table });
await trial('furnace x1 (table)', 'furnace', 1, { table });
await trial('chest x1 (table)', 'chest', 1, { table });

console.log('\nSUMMARY');
for (const r of results) console.log(`${r.label.padEnd(40)} err=${r.err || '-'} imm=${JSON.stringify(r.clientImmediate)} srv5=${JSON.stringify(r.server5s)} match=${r.clientMatchesServer}`);
if (TRACE) console.log('\nTRACE\n' + trace.join('\n'));
bot.quit(); await sleep(500); process.exit(0);
