// Live checks for the upstream-port patches on the scratch Paper server (port 25641).
// Usage: node live.mjs <mindcraftRoot> <conds> <scenarios|all> [N]
//   conds: comma list of base | up | mv | both   (up = upstream_fixes, mv = movement_fixes)
//   Each condition reconnects the bot so movement_fixes (applied in initBot) and the corner fix match it.
// Appends one JSON line per trial to ../results/live.jsonl.
import fs from 'fs';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';
const U = (p) => pathToFileURL(p).href;
const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const MC = process.argv[2];
const CONDS = (process.argv[3] || 'base,up').split(',');
const WANT = (process.argv[4] || 'all').split(',');
const N = Number(process.argv[5] || 5);
const PORT = 25641;
const CONSOLE = path.join(ROOT, 'server', 'console_in.txt');
const OUT = path.join(ROOT, 'results', 'live.jsonl');
fs.mkdirSync(path.dirname(OUT), { recursive: true });
const RUN_ID = new Date().toISOString().replace(/[:.]/g, '');

const COND_SETTINGS = {
    base: { upstream_fixes: false, movement_fixes: false, unstuck_progress: false },
    up: { upstream_fixes: true, movement_fixes: false, unstuck_progress: true },
    mv: { upstream_fixes: false, movement_fixes: true, unstuck_progress: false },
    both: { upstream_fixes: true, movement_fixes: true, unstuck_progress: true },
};

const { default: baseSettings } = await import(U(`${MC}/settings.js`));
const { setSettings } = await import(U(`${MC}/src/agent/settings.js`));
const common = { ...baseSettings, minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline',
    extended_commands: true, blocked_actions: [], allow_insecure_coding: false, narrate_behavior: false };
setSettings({ ...common, ...COND_SETTINGS.base });
const mcdata = await import(U(`${MC}/src/utils/mcdata.js`));
const cmdIndex = await import(U(`${MC}/src/agent/commands/index.js`));
const { ActionManager } = await import(U(`${MC}/src/agent/action_manager.js`));
const { initModes } = await import(U(`${MC}/src/agent/modes.js`));
const upstream = await import(U(`${MC}/src/utils/upstream_fixes.js`));
const { MemoryStore } = await import(U(`${MC}/src/agent/ext/memory_store.js`));
const { MessageLog } = await import(U(`${MC}/src/agent/ext/message_log.js`));
const { EventLog } = await import(U(`${MC}/src/agent/ext/event_log.js`));
const { createRequire } = await import('module');
const require = createRequire(`${MC}/package.json`);
const Vec3 = require('vec3');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const con = (c) => fs.appendFileSync(CONSOLE, c + '\n');
async function conAll(cmds, gap = 60) { for (const c of cmds) { con(c); await sleep(gap); } }
function rng(seed) { let s = seed >>> 0; return () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

const NAME = process.env.BOTNAME || 'PortBot';
const ZOFF = Number(process.env.ZOFF || 0); // shifts every region so parallel runs don't overlap
let bot = null, agent = null, kicked = null, corrections = 0, cond = null, modeTimer = null;
const record = { kills: [], messages: [] };
let MODES = { self_preservation: false, unstuck: false, cowardice: false, self_defense: false, hunting: false,
    item_collecting: false, torch_placing: false, elbow_room: false, idle_staring: false, cheat: false };

async function connect(c) {
    if (modeTimer) { clearInterval(modeTimer); modeTimer = null; }
    if (bot) { try { bot.quit(); } catch {} await sleep(1500); }
    cond = c;
    setSettings({ ...common, ...COND_SETTINGS[c] });
    upstream.uninstallDiagonalCornerFix();
    bot = mcdata.initBot(NAME); // installs the corner fix when upstream_fixes is on
    bot.output = ''; bot.interrupt_code = false;
    bot.on('kicked', r => { kicked = r; console.log('[kicked]', JSON.stringify(r)); });
    bot.on('error', e => console.log('[error]', e?.message));
    await new Promise((res, rej) => { const t = setTimeout(() => rej(new Error('spawn timeout')), 30000); bot.once('spawn', () => { clearTimeout(t); res(); }); });
    await sleep(1200);
    bot._client.on('position', () => { corrections++; });
    const memory = new MemoryStore();
    const messages = new MessageLog(bot, { max: 200 }).attach();
    const events = new EventLog(bot).attach();
    agent = {
        name: NAME, bot, blocked_actions: [], memory_bank: memory, ext: { memory, messages, events }, shut_up: true,
        prompter: { skill_libary: null, getInitModes: () => MODES },
        self_prompter: { isActive: () => false, stopLoop() {} },
        history: { add() {} },
        isIdle: () => !agent.actions.executing,
        clearBotLogs() { bot.output = ''; bot.interrupt_code = false; },
        requestInterrupt() { bot.interrupt_code = true; bot.stopDigging(); bot.collectBlock.cancelTask(); bot.pathfinder.stop(); bot.pvp.stop(); },
        cleanKill(msg) { record.kills.push({ t: Date.now(), msg }); console.log('   [cleanKill stub]', msg); },
        handleMessage(role, msg) { record.messages.push({ t: Date.now(), role, msg }); },
        openChat() {},
    };
    agent.actions = new ActionManager(agent);
    initModes(agent);
    console.log(`connected cond=${c} halfWidth=${bot.physics.playerHalfWidth} cornerFix=${upstream.diagonalCornerFixInstalled()} upstream=${upstream.upstreamFixesEnabled()}`);
}
function startModes(modes) {
    MODES = { ...MODES, ...modes };
    bot.modes.loadJson(MODES);
    if (modeTimer) clearInterval(modeTimer);
    let busy = false;
    modeTimer = setInterval(async () => { if (busy) return; busy = true; try { await bot.modes.update(); } catch (e) { console.log('mode err', e.message); } busy = false; }, 300);
}
function stopModes() {
    if (modeTimer) clearInterval(modeTimer); modeTimer = null;
    MODES = Object.fromEntries(Object.keys(MODES).map(k => [k, false]));
    bot.modes.loadJson(MODES);
}

async function run(message, timeoutMs) {
    let t; const to = new Promise(r => { t = setTimeout(() => r('__HARNESS_TIMEOUT__'), timeoutMs); });
    const out = await Promise.race([cmdIndex.executeCommand(agent, message), to]);
    clearTimeout(t);
    if (out === '__HARNESS_TIMEOUT__') { agent.requestInterrupt(); await sleep(1500); }
    return out;
}

const Y = -60;
const dist2 = (p, x, z) => Math.hypot(p.x - x, p.z - z);
async function resetArea(x1, z1, x2, z2, top = Y + 10) {
    const cx = Math.floor((x1 + x2) / 2) + 0.5, cz = Math.floor((z1 + z2) / 2) + 0.5;
    if (dist2(bot.entity.position, cx, cz) > 24) { con(`tp ${NAME} ${cx} ${Y + 14} ${cz}`); await sleep(2500); }
    await conAll([`fill ${x1} ${Y} ${z1} ${x2} ${top} ${z2} air`, `fill ${x1} -63 ${z1} ${x2} -62 ${z2} dirt`,
        `fill ${x1} -61 ${z1} ${x2} -61 ${z2} grass_block`, `kill @e[type=item]`], 80);
}
async function equip() {
    await conAll([`clear ${NAME}`, `effect clear ${NAME}`, `effect give ${NAME} saturation infinite 0 true`,
        `give ${NAME} diamond_pickaxe`, `give ${NAME} diamond_shovel`, `give ${NAME} cobblestone 64`, `give ${NAME} dirt 64`], 60);
}
async function tpBot(x, y, z) {
    con(`tp ${NAME} ${x} ${y} ${z}`);
    const want = new Vec3(x, y, z);
    for (let i = 0; i < 40; i++) { await sleep(100); if (bot.entity.position.distanceTo(want) < 0.01) break; }
    await sleep(700);
}
// Counts non-air blocks in a box as the bot sees them (to measure digging).
function solidCount(x1, y1, z1, x2, y2, z2) {
    let n = 0;
    for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) for (let z = z1; z <= z2; z++) {
        const b = bot.blockAt(new Vec3(x, y, z)); if (b && b.name !== 'air') n++;
    }
    return n;
}
// Of the cells that were filled solid, how many the bot now sees as air (dug or broken).
function brokenOf(cells) {
    let n = 0;
    for (const [x, y, z] of cells) { const b = bot.blockAt(new Vec3(x, y, z)); if (b && b.name === 'air') n++; }
    return n;
}
function boxCells(x1, y1, z1, x2, y2, z2, skip = () => false) {
    const out = [];
    for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) for (let z = z1; z <= z2; z++) if (!skip(x, y, z)) out.push([x, y, z]);
    return out;
}
const short = (s) => String(s ?? '').trim().replace(/\s+/g, ' ').slice(0, 220);

// ---------------------------------------------------------------------------
// Scenarios
// ---------------------------------------------------------------------------
const SCEN = {};

// A zigzag tunnel one block wide and two high, cut into solid stone: 4 inside corners. The bot may dig
// (old !goToCoordinates); the walk through the tunnel is the non-destructive route.
function zigzagCells(ox, oz) {
    const cells = [];
    let x = ox, z = oz;
    const legs = [[0, 3], [3, 0], [0, 3], [3, 0], [0, 3]];
    cells.push([x, z]);
    for (const [dx, dz] of legs) { for (let i = 0; i < Math.max(dx, dz); i++) { x += Math.sign(dx); z += Math.sign(dz); cells.push([x, z]); } }
    return cells;
}
function tunnelScenario(region, command) {
    return { region, async trial(i, r) {
        const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 3, oz - 3, ox + 10, oz + 12, Y + 6);
        await conAll([`fill ${ox - 2} ${Y} ${oz - 2} ${ox + 9} ${Y + 3} ${oz + 11} stone`], 80);
        const cells = zigzagCells(ox, oz);
        await conAll(cells.map(([x, z]) => `fill ${x} ${Y} ${z} ${x} ${Y + 1} ${z} air`), 40);
        await sleep(400);
        const [sx, sz] = cells[0], [tx, tz] = cells[cells.length - 1];
        await tpBot(sx + 0.5 + (r() - 0.5) * 0.3, Y, sz + 0.5 + (r() - 0.5) * 0.3);
        const carved = new Set(cells.flatMap(([x, z]) => [`${x},${Y},${z}`, `${x},${Y + 1},${z}`]));
        const wall = boxCells(ox - 2, Y, oz - 2, ox + 9, Y + 3, oz + 11, (x, y, z) => carved.has(`${x},${y},${z}`));
        const out = command === 'old'
            ? await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 60000)
            : await run(`!travelTo(${tx}, ${Y}, ${tz}, 0, "dig=false place=false timeout=40")`, 60000);
        await sleep(300);
        const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0 && Math.abs(p.y - Y) < 1.1;
        const dug = brokenOf(wall);
        return { ok, dug, detail: short(out) };
    } };
}
SCEN.tunnel_old = tunnelScenario([400, 0], 'old');
SCEN.tunnel_ext = tunnelScenario([420, 0], 'ext');

// The main run's placed_corner: a block the bot places diagonally ahead, then a diagonal walk past it.
SCEN.placed_corner = { region: [440, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 4, oz - 4, ox + 8, oz + 8);
    await tpBot(ox + 0.5 + (r() - 0.5) * 0.4, Y, oz + 0.5 + (r() - 0.5) * 0.4);
    const place = await run(`!placeBlockAt("cobblestone", ${ox + 1}, ${Y}, ${oz + 1})`, 15000);
    const tx = ox + 3, tz = oz + 3;
    const out = await run(`!travelTo(${tx}, ${Y}, ${tz}, 0, "timeout=40")`, 60000);
    const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0 && Math.abs(p.y - Y) < 1.1;
    return { ok, detail: short(place).slice(0, 60) + ' | ' + short(out) };
} };

// Same corner with the old !goToCoordinates (goToGoal).
SCEN.placed_corner_old = { region: [460, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 4, oz - 4, ox + 8, oz + 8);
    await conAll([`setblock ${ox + 1} ${Y} ${oz + 1} cobblestone`], 80);
    await tpBot(ox + 0.5 + (r() - 0.5) * 0.4, Y, oz + 0.5 + (r() - 0.5) * 0.4);
    const tx = ox + 3, tz = oz + 3;
    const out = await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 60000);
    const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0 && Math.abs(p.y - Y) < 1.1;
    const intact = bot.blockAt(new Vec3(ox + 1, Y, oz + 1))?.name === 'cobblestone';
    return { ok, dug: intact ? 0 : 1, detail: short(out) };
} };

// The 40 ms path check: a 3-high wall across the straight line with its only opening 14 blocks to the side.
// The walk round is the route goToGoal should take; with one 40 ms slice it may count as "no route", and
// then the bot digs through the wall.
SCEN.wall_detour = { region: [500, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 4, oz - 18, ox + 12, oz + 18, Y + 6);
    const wx = ox + 4;
    await conAll([`fill ${wx} ${Y} ${oz - 16} ${wx} ${Y + 2} ${oz + 13} stone`], 80);
    await sleep(400);
    await tpBot(ox + 0.5 + (r() - 0.5) * 0.4, Y, oz + 0.5 + (r() - 0.5) * 0.4);
    const wall = boxCells(wx, Y, oz - 16, wx, Y + 2, oz + 13);
    const tx = ox + 8, tz = oz;
    const t0 = Date.now();
    const out = await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 90000);
    const ms = Date.now() - t0;
    await sleep(300);
    const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0;
    const dug = brokenOf(wall);
    const mode = /Found non-destructive path/.test(out) ? 'nondestructive' : /Found destructive path/.test(out) ? 'destructive' : /Path not found/.test(out) ? 'notfound' : 'other';
    return { ok, dug, mode, cmd_ms: ms, detail: short(out) };
} };

// A maze of short walls (random, seeded): many detours, the kind of terrain where a route takes longer
// than one slice to find.
SCEN.maze = { region: [540, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 2, oz - 12, ox + 24, oz + 12, Y + 6);
    const cmds = [];
    const wall = [];
    for (let k = 0; k < 6; k++) {
        const wx = ox + 3 + k * 3;
        const gap = Math.floor(r() * 18) - 9;
        cmds.push(`fill ${wx} ${Y} ${oz - 10} ${wx} ${Y + 2} ${oz + 10} stone`);
        cmds.push(`fill ${wx} ${Y} ${oz + gap} ${wx} ${Y + 1} ${oz + gap} air`);
        wall.push(...boxCells(wx, Y, oz - 10, wx, Y + 2, oz + 10, (x, y, z) => z === oz + gap && y <= Y + 1));
    }
    await conAll(cmds, 60);
    await sleep(400);
    await tpBot(ox + 0.5, Y, oz + 0.5);
    const tx = ox + 21, tz = oz;
    const t0 = Date.now();
    const out = await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 120000);
    const ms = Date.now() - t0;
    await sleep(300);
    const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0;
    const dug = brokenOf(wall);
    const mode = /Found non-destructive path/.test(out) ? 'nondestructive' : /Found destructive path/.test(out) ? 'destructive' : /Path not found/.test(out) ? 'notfound' : 'other';
    return { ok, dug, mode, cmd_ms: ms, detail: short(out) };
} };

// A concave obstacle ("cup"): 3-high walls on three sides of the bot, open behind it; the goal is in front.
// The walk goes back out of the cup and round. A* searches the whole cup first, the case where a route
// takes longer than one 40 ms slice to find.
SCEN.cup = { region: [700, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 14, oz - 16, ox + 14, oz + 16, Y + 6);
    await conAll([`fill ${ox + 6} ${Y} ${oz - 12} ${ox + 6} ${Y + 2} ${oz + 12} stone`,
        `fill ${ox - 8} ${Y} ${oz - 12} ${ox + 6} ${Y + 2} ${oz - 12} stone`,
        `fill ${ox - 8} ${Y} ${oz + 12} ${ox + 6} ${Y + 2} ${oz + 12} stone`], 80);
    await sleep(400);
    await tpBot(ox + 0.5 + (r() - 0.5) * 0.4, Y, oz + 0.5 + (r() - 0.5) * 0.4);
    const wall = [...boxCells(ox + 6, Y, oz - 12, ox + 6, Y + 2, oz + 12), ...boxCells(ox - 8, Y, oz - 12, ox + 5, Y + 2, oz - 12),
        ...boxCells(ox - 8, Y, oz + 12, ox + 5, Y + 2, oz + 12)];
    const tx = ox + 10, tz = oz;
    const t0 = Date.now();
    const out = await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 0)`, 120000);
    const ms = Date.now() - t0;
    await sleep(300);
    const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 1.0;
    const dug = brokenOf(wall);
    const mode = /Found non-destructive path/.test(out) ? 'nondestructive' : /Found destructive path/.test(out) ? 'destructive' : /Path not found/.test(out) ? 'notfound' : 'other';
    return { ok, dug, mode, cmd_ms: ms, detail: short(out) };
} };

// Rough ground (the main run's 'rough' scenario, same seeds): 0-2 block mounds, a 2-deep pond and 4 oaks
// over 32 blocks. Checks that dropping diagonal corner cuts and diagonal jumps does not slow ordinary walks.
function roughScenario(region, command) {
    return { region, async trial(i, r) {
        const [ox, oz0] = this.region; const oz = oz0 + ZOFF; const L = 32, Wd = 10;
        await resetArea(ox - 2, oz - Wd, ox + L + 2, oz + Wd, Y + 12);
        const tr = rng(1000 + i);
        const cmds = [];
        for (let x = ox + 3; x < ox + L - 2; x += 3) for (let z = oz - Wd + 1; z < oz + Wd - 1; z += 3) {
            const h = Math.floor(tr() * 3); if (h > 0) cmds.push(`fill ${x} ${Y} ${z} ${x + 2} ${Y + h - 1} ${z + 2} dirt`, `fill ${x} ${Y + h - 1} ${z} ${x + 2} ${Y + h - 1} ${z + 2} grass_block`);
        }
        const px = ox + 10 + Math.floor(tr() * 8), pz = oz - 3 + Math.floor(tr() * 4);
        cmds.push(`fill ${px} -62 ${pz} ${px + 5} ${Y + 2} ${pz + 5} air`, `fill ${px} -62 ${pz} ${px + 5} -61 ${pz + 5} water`);
        for (let k = 0; k < 4; k++) { const tx = ox + 5 + Math.floor(tr() * (L - 8)), tz = oz - Wd + 2 + Math.floor(tr() * (2 * Wd - 4)); cmds.push(`fill ${tx} ${Y} ${tz} ${tx} ${Y + 6} ${tz} air`, `place feature minecraft:oak ${tx} ${Y} ${tz}`); }
        await conAll(cmds, 40);
        await sleep(1500);
        await tpBot(ox + 0.5, Y + 3, oz + 0.5);
        await sleep(800);
        const tx = ox + L, tz = oz;
        const t0 = Date.now();
        const out = command === 'old'
            ? await run(`!goToCoordinates(${tx}, ${Y}, ${tz}, 2)`, 80000)
            : await run(`!travelTo(${tx}, ${Y}, ${tz}, 2, "timeout=60")`, 80000);
        const cmd_ms = Date.now() - t0;
        const p = bot.entity.position; const ok = dist2(p, tx + 0.5, tz + 0.5) <= 3.5;
        return { ok, cmd_ms, detail: short(out) };
    } };
}
SCEN.rough_ext = roughScenario([800, 0], 'ext');
SCEN.rough_old = roughScenario([850, 0], 'old');

// Unstuck: an action that stands still (a stand-in for a collect at an unreachable block) with the unstuck
// mode on. "open": open ground, the escape can succeed. "boxed": bedrock ring, the escape cannot succeed.
function unstuckScenario(region, boxed) {
    return { region, async trial(i, r) {
        const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 6, oz - 6, ox + 6, oz + 6);
        if (boxed) await conAll([`fill ${ox - 1} ${Y} ${oz - 1} ${ox + 1} ${Y + 2} ${oz + 1} bedrock`, `fill ${ox} ${Y} ${oz} ${ox} ${Y + 1} ${oz} air`,
            `fill ${ox} ${Y - 1} ${oz} ${ox} ${Y - 1} ${oz} bedrock`], 80);
        await tpBot(ox + 0.5, Y, oz + 0.5);
        record.kills = []; record.messages = [];
        startModes({ unstuck: true });
        const start = bot.entity.position.clone();
        const t0 = Date.now();
        agent.actions.runAction('action:standStill', async () => { while (!bot.interrupt_code) await sleep(100); });
        // wait for the mode to fire and finish (or the kill stub), at most 60 s
        let firedAt = null;
        while (Date.now() - t0 < 60000) {
            await sleep(200);
            if (!firedAt && agent.actions.currentActionLabel === 'mode:unstuck') firedAt = Date.now();
            if (!agent.actions.executing && record.messages.length && Date.now() - record.messages[0].t > 12000) break; // a kill would come within 10 s
            if (firedAt && !agent.actions.executing && (record.messages.length || record.kills.length)) break;
            if (record.kills.length && Date.now() - record.kills[0].t > 2000) break;
        }
        stopModes();
        agent.requestInterrupt();
        for (let k = 0; k < 50 && agent.actions.executing; k++) await sleep(100);
        const moved = bot.entity.position.distanceTo(start);
        const fired_s = firedAt ? (firedAt - t0) / 1000 : null;
        const msg_s = record.messages.length ? (record.messages[0].t - t0) / 1000 : null;
        const kill_s = record.kills.length ? (record.kills[0].t - t0) / 1000 : null;
        const msg = record.messages[0]?.msg ?? '';
        const ok = boxed ? record.kills.length === 0 && /Could not move 3 blocks away/.test(msg) : record.kills.length === 0 && moved >= 2.5;
        return { ok, fired_s, msg_s, kill_s, moved: +moved.toFixed(2), kills: record.kills.length, detail: short(msg).slice(0, 200) };
    } };
}
SCEN.unstuck_open = unstuckScenario([600, 0], false);
SCEN.unstuck_boxed = unstuckScenario([620, 0], true);

// Unstuck while digging one slow block: obsidian by hand (about 250 s). The old mode counts this as stuck
// after 40 s; the progress tracker counts it as progress for its dig time. Watched for 50 s.
SCEN.unstuck_dig = { region: [640, 0], async trial(i, r) {
    const [ox, oz0] = this.region; const oz = oz0 + ZOFF; await resetArea(ox - 4, oz - 4, ox + 4, oz + 4);
    await conAll([`setblock ${ox + 1} ${Y} ${oz} obsidian`, `clear ${NAME}`], 80);
    await tpBot(ox + 0.5, Y, oz + 0.5);
    record.kills = []; record.messages = [];
    startModes({ unstuck: true });
    const t0 = Date.now();
    let firedAt = null;
    agent.actions.runAction('action:digObsidian', async () => {
        const block = bot.blockAt(new Vec3(ox + 1, Y, oz));
        await bot.dig(block, true).catch(() => {});
    });
    while (Date.now() - t0 < 50000) {
        await sleep(250);
        if (!firedAt && agent.actions.currentActionLabel === 'mode:unstuck') firedAt = Date.now();
    }
    stopModes();
    agent.requestInterrupt();
    for (let k = 0; k < 50 && agent.actions.executing; k++) await sleep(100);
    const fired_s = firedAt ? (firedAt - t0) / 1000 : null;
    return { ok: fired_s === null, fired_s, kills: record.kills.length, detail: short(record.messages[0]?.msg ?? '') };
} };

// ---------------------------------------------------------------------------
const names = WANT.includes('all') ? Object.keys(SCEN) : WANT;
const summary = {};
for (const c of CONDS) {
    await connect(c);
    await conAll([`gamemode survival ${NAME}`, 'difficulty peaceful', 'time set day', 'weather clear', 'gamerule advance_time false',
        'gamerule spawn_mobs false', 'gamerule advance_weather false', 'kill @e[type=!player]'], 100);
    for (const name of names) {
        const sc = SCEN[name]; if (!sc) { console.log('unknown scenario', name); continue; }
        const key = `${c}:${name}`; summary[key] = { ok: 0, n: 0, ms: [], dug: 0 };
        for (let i = 0; i < N; i++) {
            if (kicked) break;
            await equip();
            const rr = rng(i * 7919 + name.length * 31);
            bot.interrupt_code = false; corrections = 0;
            const t0 = Date.now();
            let res;
            try { res = await sc.trial(i, rr); } catch (e) { res = { ok: false, detail: 'THREW ' + (e?.stack || e) }; }
            const ms = Date.now() - t0;
            const rec = { run: RUN_ID, cond: c, scenario: name, trial: i, ms, corrections, end: bot.entity.position.toString(), ...res, ok: !!res.ok };
            fs.appendFileSync(OUT, JSON.stringify(rec) + '\n');
            summary[key].n++; if (res.ok) summary[key].ok++; summary[key].ms.push(ms); summary[key].dug += res.dug || 0;
            const extra = Object.entries(res).filter(([k]) => !['ok', 'detail'].includes(k)).map(([k, v]) => `${k}=${v}`).join(' ');
            console.log(`[${c}] ${name} #${i} ${res.ok ? 'OK ' : 'FAIL'} ${(ms / 1000).toFixed(1)}s corr=${corrections} ${extra} | ${res.detail}`);
            try { bot.pathfinder.setGoal(null); bot.pathfinder.stop(); bot.clearControlStates(); } catch {}
            await sleep(500);
        }
    }
}
console.log('\nSUMMARY');
for (const [k, v] of Object.entries(summary)) {
    const med = v.ms.length ? v.ms.slice().sort((a, b) => a - b)[Math.floor(v.ms.length / 2)] : 0;
    console.log(`${k.padEnd(28)} ${v.ok}/${v.n} ok  median ${(med / 1000).toFixed(1)}s  dug ${v.dug}`);
}
if (modeTimer) clearInterval(modeTimer);
try { bot.quit(); } catch {}
await sleep(500);
process.exit(0);
