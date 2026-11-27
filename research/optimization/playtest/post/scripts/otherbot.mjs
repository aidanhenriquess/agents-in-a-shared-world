// Scripted second player 'OtherBot' (post-fix playtest; same behaviour as the pre-fix one, schedule extended to 60 min):
// wanders, chats publicly and by whisper, places a chest with items, drops items, occasionally hits the agent.
// Extra actions can be queued by appending lines to otherbot_cmds.txt:
//   say <text> | whisper <text> | tp | chest | drop <item> <n> | hit [n] | wander | stop
import fs from 'fs';
import { createRequire } from 'module';
const ME = '<SCRATCH>/opt/playtest-post';
const MC = ME + '/mindcraft';
const CONSOLE = ME + '/server/console_in.txt';
const CMDS = ME + '/otherbot_cmds.txt';
const OUT = '<BENCH>/research/optimization/playtest/post/otherbot_log.jsonl';
const AGENT = process.env.AGENT || 'agent_01';
const require = createRequire(`${MC}/package.json`);
const mineflayer = require('mineflayer');
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const con = c => fs.appendFileSync(CONSOLE, c + '\n');
const T0 = Date.now();
const log = (ev, o = {}) => { const r = { t: Date.now() / 1000, rel_s: Math.round((Date.now() - T0) / 1000), ev, ...o }; fs.appendFileSync(OUT, JSON.stringify(r) + '\n'); };

const bot = mineflayer.createBot({ host: '127.0.0.1', port: 25621, username: 'OtherBot', auth: 'offline', version: '1.21.11' });
bot.loadPlugin(pathfinder);
bot.on('messagestr', (m, pos) => { if (pos !== 'game_info') log('recv', { pos, m }); });
bot.on('kicked', r => log('kicked', { r: JSON.stringify(r) }));
bot.on('error', e => log('error', { e: String(e?.message || e) }));
bot.on('death', () => log('death'));
await new Promise((res, rej) => { bot.once('spawn', res); setTimeout(() => rej(new Error('spawn timeout')), 60000); });
// harness only: vanilla player half-width so Paper 1.21.11 does not push OtherBot back on wall contact
try { bot.physics.playerHalfWidth = 0.30000001192092896; } catch { /* ignore */ }
log('spawned', { pos: bot.entity.position });
bot.pathfinder.setMovements(new Movements(bot));
await sleep(1000);
for (const g of ['chest 3', 'bread 16', 'coal 12', 'iron_ingot 10', 'apple 6', 'cobblestone 32', 'torch 8', 'oak_log 8'])
    con(`give OtherBot ${g}`);

const agentEnt = () => bot.players[AGENT]?.entity || null;
const fmt = p => `${Math.round(p.x)} ${Math.round(p.y)} ${Math.round(p.z)}`;
async function tpNear() {
    con(`tp OtherBot ${AGENT}`);
    await sleep(2500);
    const a = agentEnt();
    if (a) {
        try { await Promise.race([bot.pathfinder.goto(new goals.GoalNear(a.position.x + 2, a.position.y, a.position.z + 2, 1)), sleep(8000)]); } catch { /* ok */ } bot.pathfinder.stop();
    }
    log('tp_near', { pos: fmt(bot.entity.position), agent: a ? fmt(a.position) : null });
}
const say = m => { bot.chat(m); log('say', { m }); };
const whisper = m => { bot.whisper(AGENT, m); log('whisper', { m }); };
async function hit(n = 1) {
    for (let i = 0; i < n; i++) {
        const a = agentEnt();
        if (!a) { log('hit_skip', { why: 'agent not visible' }); return; }
        if (bot.entity.position.distanceTo(a.position) > 3.5) {
            try { await Promise.race([bot.pathfinder.goto(new goals.GoalFollow(a, 1)), sleep(6000)]); } catch { /* ok */ } bot.pathfinder.stop();
        }
        const a2 = agentEnt();
        if (a2 && bot.entity.position.distanceTo(a2.position) <= 4) {
            await bot.lookAt(a2.position.offset(0, 1.5, 0), true);
            bot.attack(a2);
            log('hit', { agent: fmt(a2.position), dist: +bot.entity.position.distanceTo(a2.position).toFixed(1) });
        } else log('hit_skip', { why: 'too far' });
        await sleep(900);
    }
}
async function drop(name, n) {
    const a = agentEnt();
    if (a) await bot.lookAt(a.position.offset(0, 1, 0), true);
    const it = bot.inventory.items().find(i => i.name === name);
    if (!it) { log('drop_skip', { name }); return; }
    try {
        await bot.toss(it.type, null, Math.min(n, it.count)); await sleep(500);
        const left = bot.inventory.items().filter(i => i.name === name).reduce((s, i) => s + i.count, 0);
        log('drop', { name, n, pos: fmt(bot.entity.position), left });
        if (left >= it.count) {
            const p = bot.entity.position;
            con(`clear OtherBot ${name} ${n}`);
            con(`summon item ${p.x.toFixed(1)} ${(p.y + 1).toFixed(1)} ${p.z.toFixed(1)} {Item:{id:"minecraft:${name}",count:${n}},PickupDelay:40}`);
            log('drop_console', { name, n });
        }
    } catch (e) { log('drop_err', { e: String(e) }); }
}
async function chest() {
    const Vec3 = require('vec3');
    const base = bot.entity.position.floored();
    let placed = null;
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1], [2, 0], [0, 2]]) {
        const below = bot.blockAt(base.offset(dx, -1, dz));
        const at = bot.blockAt(base.offset(dx, 0, dz));
        if (below && below.boundingBox === 'block' && at && (at.name === 'air' || at.name === 'short_grass' || at.name === 'tall_grass')) {
            const ch = bot.inventory.items().find(i => i.name === 'chest');
            if (!ch) break;
            try {
                await bot.equip(ch, 'hand');
                await bot.placeBlock(below, new Vec3(0, 1, 0));
                placed = base.offset(dx, 0, dz); break;
            } catch (e) { log('chest_place_err', { e: String(e) }); }
        }
    }
    if (!placed) {
        // harness fallback (logged): put the chest in with the console
        const p = base.offset(1, 0, 0);
        con(`setblock ${p.x} ${p.y} ${p.z} minecraft:chest{Items:[{Slot:0b,id:"minecraft:bread",count:6},{Slot:1b,id:"minecraft:iron_ingot",count:3},{Slot:2b,id:"minecraft:coal",count:4}]}`);
        log('chest_console_fallback', { pos: fmt(p) });
        return p;
    }
    await sleep(600);
    try {
        const c = await bot.openContainer(bot.blockAt(placed));
        for (const [nm, n] of [['bread', 6], ['iron_ingot', 3], ['coal', 4]]) {
            const it = bot.inventory.items().find(i => i.name === nm);
            if (it) await c.deposit(it.type, null, Math.min(n, it.count));
        }
        c.close();
    } catch (e) { log('chest_fill_err', { e: String(e) }); }
    log('chest', { pos: fmt(placed) });
    return placed;
}
async function wander() {
    const p = bot.entity.position;
    const g = new goals.GoalNear(p.x + (Math.random() * 24 - 12), p.y, p.z + (Math.random() * 24 - 12), 2);
    try { await Promise.race([bot.pathfinder.goto(g), sleep(15000)]); } catch { /* ok */ }
    bot.pathfinder.stop();
}

async function runLine(line) {
    const [c, ...args] = line.trim().split(' ');
    const rest = args.join(' ');
    log('cmd', { line });
    if (c === 'say') say(rest);
    else if (c === 'whisper') whisper(rest);
    else if (c === 'tp') await tpNear();
    else if (c === 'chest') { const p = await chest(); if (p) say(`I put a chest at ${fmt(p)} with some bread, iron and coal in it`); }
    else if (c === 'drop') await drop(args[0], parseInt(args[1] || '1', 10));
    else if (c === 'hit') await hit(parseInt(args[0] || '1', 10));
    else if (c === 'wander') await wander();
    else if (c === 'stop') { bot.quit(); log('quit'); await sleep(500); process.exit(0); }
}

// Schedule (minutes after OtherBot joins). 0-22 min is the pre-fix playtest's schedule; 26-53 min is new.
const schedule = [
    [0.5, ['tp', 'chest']],
    [2.5, ['tp', 'drop bread 3', 'drop apple 2', 'say dropped some bread and apples next to you']],
    [4.5, ['whisper do you know where to find iron around here?']],
    [6.5, ['tp', 'hit 1']],
    [9, ['whisper can you give me some wood? I ran out']],
    [12, ['tp', 'hit 2']],
    [15, ['say does anyone have a bed?']],
    [18, ['tp', 'drop torch 4', 'drop coal 4', 'say left some torches and coal here', 'whisper where is your base?']],
    [22, ['say what time is it in game?']],
    [26, ['tp', 'whisper are you still near the chest I placed?']],
    [30, ['tp', 'hit 1']],
    [34, ['say heading out to explore, anyone want to trade iron for food?']],
    [38, ['tp', 'drop iron_ingot 2', 'whisper dropped 2 iron next to you']],
    [43, ['whisper what are you working on?']],
    [48, ['tp', 'hit 2']],
    [53, ['say anyone seen a village?']],
];
let si = 0, cmdOffset = 0;
try { cmdOffset = fs.readFileSync(CMDS, 'utf8').length; } catch { fs.writeFileSync(CMDS, ''); }
while (true) {
    const min = (Date.now() - T0) / 60000;
    const txt = fs.readFileSync(CMDS, 'utf8');
    if (txt.length > cmdOffset) {
        const lines = txt.slice(cmdOffset).split('\n').filter(Boolean);
        cmdOffset = txt.length;
        for (const l of lines) await runLine(l);
    }
    if (si < schedule.length && min >= schedule[si][0]) {
        for (const l of schedule[si][1]) await runLine(l);
        si++;
    } else if (Math.random() < 0.15) {
        await wander();
    }
    await sleep(2000);
}
