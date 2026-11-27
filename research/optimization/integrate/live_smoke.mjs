// Live smoke test of the integrated REPO on a private Paper 1.21.11 server. No LLM: a fake agent with the REAL
// ActionManager, the REAL modes (all off unless a scenario turns one on), the REAL event / message logs and memory,
// and the real command index, driven through cmdIndex.executeCommand (same as paper_test/harness.mjs).
// usage: node live_smoke.mjs <repoRoot> <port> <outDir> [settingsJson]
import fs from 'fs';
import path from 'path';
import { pathToFileURL } from 'url';
const U = (p) => pathToFileURL(p).href;

const [MC, PORT_S, OUT_DIR, extraJson] = process.argv.slice(2);
const PORT = Number(PORT_S);
const HERE = path.dirname(new URL(import.meta.url).pathname);
const CONSOLE = path.resolve(HERE, '..', 'server', 'console_in.txt');
fs.mkdirSync(OUT_DIR, { recursive: true });
process.env.BENCH_LOG_DIR = OUT_DIR;
process.chdir(OUT_DIR);
// hard rule: nothing may reach LM Studio
globalThis.fetch = async (u) => { throw new Error('network blocked in live_smoke.mjs: ' + u); };

const { default: baseSettings } = await import(U(`${MC}/settings.js`));
const { setSettings, default: settings } = await import(U(`${MC}/src/agent/settings.js`));
setSettings({ ...baseSettings, minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline',
    extended_commands: true, allow_insecure_coding: false, narrate_behavior: false, ...(extraJson ? JSON.parse(extraJson) : {}) });
const NAME = 'IntBot';
const { setBenchAgent } = await import(U(`${MC}/src/bench/bench_log.js`));
setBenchAgent(NAME);
// the real agent process loads SES through agent.js -> coder.js -> library/lockdown.js (it defines a global assert
// that ActionManager._executeResume relies on), so load it here too
await import(U(`${MC}/src/agent/library/lockdown.js`));
const mcdata = await import(U(`${MC}/src/utils/mcdata.js`));
const cmdIndex = await import(U(`${MC}/src/agent/commands/index.js`));
const libIndex = await import(U(`${MC}/src/agent/library/index.js`));
const { ActionManager } = await import(U(`${MC}/src/agent/action_manager.js`));
const { initModes } = await import(U(`${MC}/src/agent/modes.js`));
const { MemoryStore } = await import(U(`${MC}/src/agent/ext/memory_store.js`));
const { MessageLog } = await import(U(`${MC}/src/agent/ext/message_log.js`));
const { EventLog } = await import(U(`${MC}/src/agent/ext/event_log.js`));
const { MemoryBank } = await import(U(`${MC}/src/agent/memory_bank.js`));
const { flowFixesEnabled, closestCommandHint } = await import(U(`${MC}/src/agent/ext/flow_fixes.js`));
const { createRequire } = await import('module');
const require = createRequire(`${MC}/package.json`);
const mineflayer = require('mineflayer');
const Vec3 = require('vec3');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const con = (c) => fs.appendFileSync(CONSOLE, c + '\n');
async function conAll(cmds, gap = 120) { for (const c of cmds) { con(c); await sleep(gap); } }

function waitSpawn(bot, label) {
    return new Promise((resolve, reject) => {
        const t = setTimeout(() => reject(new Error(label + ' spawn timeout')), 30000);
        bot.once('spawn', () => { clearTimeout(t); resolve(); });
        bot.once('kicked', r => { clearTimeout(t); reject(new Error('kicked ' + JSON.stringify(r))); });
    });
}

const MODES_ALL_OFF = { self_preservation: false, unstuck: false, cowardice: false, self_defense: false, hunting: false,
    item_collecting: false, torch_placing: false, elbow_room: false, idle_staring: false, cheat: false };

const bot = mcdata.initBot(NAME);
bot.on('error', e => console.log('[bot error]', e?.message));
await waitSpawn(bot, NAME);
const other = mineflayer.createBot({ host: '127.0.0.1', port: PORT, username: 'OtherBot', auth: 'offline', version: '1.21.11' });
other.on('error', e => console.log('[other error]', e?.message));
await waitSpawn(other, 'OtherBot');
await sleep(1500);

const record = { kills: [], history: [] };
const memory = new MemoryStore();
const messages = new MessageLog(bot, { max: 500 }).attach();
const events = new EventLog(bot).attach();
bot.ext = { events, messages, memory };
const memory_bank = new MemoryBank();
const agent = {
    name: NAME, bot, shut_up: true, blocked_actions: baseSettings.blocked_actions ?? [], memory_bank,
    ext: { memory, messages, events },
    prompter: { getInitModes: () => MODES_ALL_OFF, skill_libary: null },
    self_prompter: { isActive: () => false, isPaused: () => false, isStopped: () => true, stopLoop() {}, start(p) { record.goal = p; },
        stop() { record.goal = null; }, setPromptPaused() {} },
    history: { add(role, msg) { record.history.push([role, msg]); }, clear() {} },
    vision_interpreter: { lookAtPosition: async () => 'vision off', lookAtPlayer: async () => 'vision off' },
    task: { blueprint: null },
    isIdle() { return !agent.actions.executing; },
    clearBotLogs() { bot.output = ''; bot.interrupt_code = false; },
    requestInterrupt() {
        bot.interrupt_code = true; bot.stopDigging(); bot.collectBlock.cancelTask(); bot.pathfinder.stop(); bot.pvp.stop();
    },
    cleanKill(msg) { record.kills.push({ t: Date.now(), msg }); console.log('[cleanKill recorded]', msg); },
    handleMessage() {}, openChat(m) { record.history.push(['chat', m]); }, shutUp() {},
};
agent.actions = new ActionManager(agent);
bot.output = '';
bot.interrupt_code = false;
initModes(agent);
bot.on('idle', () => { bot.clearControlStates(); bot.pathfinder.stop(); bot.modes.unPauseAll(); });
let looping = true;
(async () => { while (looping) { const t = Date.now(); try { await bot.modes.update(); } catch (e) { console.log('update error', e.message); } await sleep(Math.max(0, 300 - (Date.now() - t))); } })();

// ---------------------------------------------------------------- recording
const results = [];
const save = () => fs.writeFileSync(path.join(OUT_DIR, 'results.json'), JSON.stringify(results, null, 2));
async function withTimeout(p, ms) {
    let t; const to = new Promise(r => { t = setTimeout(() => r({ __timeout: true }), ms); });
    const v = await Promise.race([p, to]); clearTimeout(t); return v;
}
const SUSPICIOUS = /TypeError|ReferenceError|Cannot read prop|is not a function|undefined (?:is|has)|you now have undefined|Stack trace/;
async function cmd(group, message, { timeout = 90000, check = null, expectRaw = false } = {}) {
    const t0 = Date.now();
    const startPos = bot.entity.position.floored().toString();
    let out, err = null;
    try {
        const r = await withTimeout(cmdIndex.executeCommand(agent, message), timeout);
        if (r && r.__timeout) { agent.requestInterrupt(); out = 'HARNESS TIMEOUT'; await agent.actions.stop(); await sleep(1000); }
        else out = r;
    } catch (e) { err = e?.stack || String(e); }
    let checkRes = null, pass = null;
    const text = out === undefined ? '(undefined)' : (typeof out === 'string' ? out : JSON.stringify(out));
    if (check) {
        try { await sleep(300); checkRes = await check(text); pass = checkRes === true || (checkRes && checkRes.pass === true); }
        catch (e) { checkRes = 'check threw ' + e; pass = false; }
    } else {
        pass = !err && text !== 'HARNESS TIMEOUT' && !SUSPICIOUS.test(text);
    }
    const rec = { group, message, ms: Date.now() - t0, pass, out: text, err, check: checkRes, startPos, endPos: bot.entity.position.floored().toString() };
    results.push(rec); save();
    console.log(`\n=== [${pass ? 'PASS' : 'FAIL'}] ${message}  [${rec.ms}ms] ${startPos} -> ${rec.endPos}\n${text.slice(0, 1200)}${err ? '\nERR ' + err : ''}${checkRes != null && checkRes !== true ? '\nCHECK ' + JSON.stringify(checkRes) : ''}`);
    return text;
}
function note(group, message, pass, detail) {
    const rec = { group, message, pass, out: detail };
    results.push(rec); save();
    console.log(`\n=== [${pass ? 'PASS' : 'FAIL'}] ${message}\n${String(detail).slice(0, 1200)}`);
}
const inv = (name) => bot.inventory.items().filter(i => i.name === name).reduce((a, i) => a + i.count, 0);
const bname = (x, y, z) => bot.blockAt(new Vec3(x, y, z))?.name ?? 'unloaded';

// ---------------------------------------------------------------- world setup
const Y = -60; // feet level on the default flat preset (grass at -61)
const OX = 200, OZ = 200;
async function tpBot(x, y, z, b = NAME) {
    con(`tp ${b} ${x} ${y} ${z}`);
    if (b === NAME) {
        const want = new Vec3(x, y, z);
        for (let i = 0; i < 40; i++) { await sleep(100); if (bot.entity.position.distanceTo(want) < 0.05) break; }
    }
    await sleep(700);
}
async function resetArea(ox, oz, r = 14, top = Y + 8) {
    await tpBot(ox + 0.5, Y + 10, oz + 0.5);
    await conAll([`fill ${ox - r} ${Y} ${oz - r} ${ox + r} ${top} ${oz + r} air`,
        `fill ${ox - r} -63 ${oz - r} ${ox + r} -62 ${oz + r} dirt`,
        `fill ${ox - r} -61 ${oz - r} ${ox + r} -61 ${oz + r} grass_block`,
        `execute positioned ${ox} ${Y} ${oz} run kill @e[type=!player,distance=..60]`], 150);
}
await conAll(['gamerule doMobSpawning false', 'gamerule doDaylightCycle false', 'gamerule doWeatherCycle false', 'time set 1000',
    'weather clear', 'difficulty easy', `gamemode survival ${NAME}`, `gamemode survival OtherBot`,
    `effect give ${NAME} resistance infinite 4 true`, `clear ${NAME}`, `clear OtherBot`], 150);
await resetArea(OX, OZ);
await tpBot(OX + 0.5, Y, OZ + 0.5);
await tpBot(OX + 4.5, Y, OZ + 4.5, 'OtherBot');
await sleep(1500);

// movement fixes are applied by initBot with the flag on
if (settings.extended_commands === true) {
    note('setup', 'movement_fixes: collision half-width', bot.physics?.playerHalfWidth === 0.30000001192092896, `playerHalfWidth=${bot.physics?.playerHalfWidth}`);
    note('setup', 'flow fixes gate on', flowFixesEnabled() === true, String(flowFixesEnabled()));
}

// ================================================================ 0. flag off: old commands only, old results
if (settings.extended_commands !== true) {
    note('off', 'movement fixes not applied', bot.physics?.playerHalfWidth === 0.3, `playerHalfWidth=${bot.physics?.playerHalfWidth}`);
    for (const m of ['!getEventLog', '!travelTo(1, 2, 3, 1)'])
        await cmd('off', m, { check: (t) => /is not a command\.$/.test(t) || 'should not exist' });
    await conAll([`clear ${NAME}`, `give ${NAME} oak_log 5`, `setblock ${OX + 3} ${Y} ${OZ} oak_log`], 200);
    await sleep(800);
    for (const m of ['!craftRecipe("oak_planks", 3)', '!craftRecipe("stick", 1)', '!inventory', '!stats', '!entities', '!nearbyBlocks',
        `!goToCoordinates(${OX + 6}, ${Y}, ${OZ + 2}, 1)`, '!collectBlocks("oak_log", 1)', '!givePlayer("OtherBot", "stick", 1)',
        '!placeHere("dirt")', '!goToPlayer("OtherBot", 2)', '!stop'])
        await cmd('off', m);
    // old texts kept: unreadable arguments and a backticked name before the call
    await cmd('off', "!collectBlocks('oak_log', 1)", { check: (t) => /^Command !collectBlocks was given 0 args/.test(t) || 'old parse text' });
    note('off', 'truncCommandMessage stops at the first match', cmdIndex.truncCommandMessage('I meant `!collectBlocks`. !collectBlocks("oak_log", 1)') === 'I meant `!collectBlocks',
        cmdIndex.truncCommandMessage('I meant `!collectBlocks`. !collectBlocks("oak_log", 1)'));
    {
        const p1 = withTimeout(cmdIndex.executeCommand(agent, `!goToCoordinates(${OX + 60}, ${Y}, ${OZ}, 1)`), 60000);
        await sleep(2500);
        await cmd('off', '!craftRecipe("stick", 1)');
        const r1 = await p1;
        note('off', 'interrupted old command returns nothing (old result)', r1 === undefined, r1 === undefined ? '(undefined)' : JSON.stringify(r1));
    }
    looping = false;
    const fails = results.filter(r => r.pass === false);
    const summary = { total: results.length, pass: results.filter(r => r.pass).length, fail: fails.length, kills: record.kills, failed: fails.map(r => r.message) };
    fs.writeFileSync(path.join(OUT_DIR, 'summary.json'), JSON.stringify(summary, null, 2));
    console.log('\nSUMMARY', JSON.stringify(summary, null, 2));
    try { bot.quit(); other.quit(); } catch (_) {}
    await sleep(500);
    process.exit(0);
}

// ================================================================ 1. !getEventLog (new)
await conAll([`setblock ${OX + 2} ${Y} ${OZ} stone`, `setblock ${OX + 3} ${Y} ${OZ} oak_log`, `give ${NAME} dirt 2`], 200);
await sleep(800);
await cmd('G7', `!breakBlockAt(${OX + 2}, ${Y}, ${OZ})`);
await cmd('G7', `!placeBlockAt("dirt", ${OX + 1}, ${Y}, ${OZ + 2})`, { check: (t) => bname(OX + 1, Y, OZ + 2) === 'dirt' || `block is ${bname(OX + 1, Y, OZ + 2)}` });
other.chat('hello from other');
await sleep(1500);
await cmd('G7', '!getEventLog', { check: (t) => (/^Events, newest first/.test(t) && /chat OtherBot: hello from other/.test(t) && /blockUpdate/.test(t)) || 'missing lines' });
await cmd('G7', '!getEventLog("blocks", 120, 16)', { check: (t) => (/blockUpdate/.test(t) && !/chat /.test(t)) || 'kinds filter' });
await cmd('G7', '!getEventLog("chat,!blocks", 0, 0, 5)', { check: (t) => (/chat OtherBot/.test(t) && !/blockUpdate/.test(t)) || 'exclusion' });
await cmd('G7', `!getEventLog("*", 60, 3, 10, "${OX + 2},${Y},${OZ}")`, { check: (t) => (/blockUpdate/.test(t)) || 'x,y,z center' });
await cmd('G7', '!getEventLog("*", 60, 2, 10, "OtherBot")', { check: (t) => typeof t === 'string' && !/failed/.test(t) || 'player center' });
await cmd('G7', '!getEventLog(blocks)', { check: (t) => /^Could not read the arguments of !getEventLog\./.test(t) || 'unreadable args text' });
await cmd('G7', '!getEventLog("nosuchkind")', { check: (t) => typeof t === 'string' && !SUSPICIOUS.test(t) || 'bad kind' });
note('G7', 'world.getEventLog in the skill namespace', typeof libIndex.getSkillNamespaces().world.getEventLog === 'function',
    JSON.stringify(libIndex.getSkillNamespaces().world.getEventLog(bot, 'chat', 0).slice(0, 2)));
note('G7', 'compact docs list !getEventLog in the index', cmdIndex.getCommandDocs(agent).includes('\n!getEventLog(kinds="*", seconds=300, radius=0, count=15, center="self")\n'), '');

// ================================================================ 2. crafting (craft_fix, upstream craftRecipe fixes)
await conAll([`clear ${NAME}`, `give ${NAME} oak_log 5`], 200);
await sleep(800);
await cmd('craft', '!craftRecipe("oak_planks", 3)', { check: (t) => (inv('oak_planks') === 12 && /you now have 12 oak_planks/.test(t)) || `planks=${inv('oak_planks')}` });
await cmd('craft', '!craftRecipe("stick", 1)', { check: (t) => (inv('stick') === 4 && /you now have 4 stick/.test(t)) || `sticks=${inv('stick')}` });
await cmd('craft', '!craftRecipe("crafting_table", 1)', { check: (t) => (inv('crafting_table') === 1 && !/undefined/.test(t)) || `tables=${inv('crafting_table')}` });
await cmd('craft', '!craftRecipe("wooden_pickaxe", 1)', { timeout: 120000,
    check: (t) => (inv('wooden_pickaxe') === 1 && !/undefined/.test(t) && inv('crafting_table') === 1) || `pickaxe=${inv('wooden_pickaxe')} table=${inv('crafting_table')}` });
await cmd('craft', '!craftRecipe("bedrock", 1)', { check: (t) => /not an item, or it does not have a crafting recipe/.test(t) || 'no-recipe text' });
await cmd('craft', '!craftRecipe("diamond_pickaxe", 1)', { check: (t) => (/You have:/.test(t) || /requires/.test(t)) && !SUSPICIOUS.test(t) || 'missing-resources text' });

// ================================================================ 3. interrupted old command (handoff #1)
{
    const p1 = withTimeout(cmdIndex.executeCommand(agent, `!goToCoordinates(${OX + 60}, ${Y}, ${OZ}, 1)`), 60000);
    await sleep(2500);
    con(`give ${NAME} oak_planks 2`);
    await sleep(300);
    const t2 = await cmd('interrupt', '!craftRecipe("stick", 1)');
    const r1 = await p1;
    const t1 = r1 === undefined ? '(undefined)' : String(r1?.__timeout ? 'HARNESS TIMEOUT' : r1);
    note('interrupt', '!goToCoordinates interrupted by !craftRecipe returns the interrupted text',
        /^!goToCoordinates was interrupted by !craftRecipe after \d+ s\./.test(t1), t1 + '\n-- second: ' + t2);
}

// ================================================================ 4. parser (handoff #3)
await conAll([`setblock ${OX + 3} ${Y} ${OZ} oak_log`], 200);
await sleep(500);
{
    const msg = 'I meant `!collectBlocks`. !collectBlocks("oak_log", 1)';
    const before = inv('oak_log');
    note('parser', 'containsCommand / truncCommandMessage keep the call with arguments',
        cmdIndex.containsCommand(msg) === '!collectBlocks' && cmdIndex.truncCommandMessage(msg).endsWith('!collectBlocks("oak_log", 1)'), cmdIndex.truncCommandMessage(msg));
    await cmd('parser', cmdIndex.truncCommandMessage(msg), { check: () => inv('oak_log') === before + 1 || `oak_log ${before} -> ${inv('oak_log')}` });
}
await cmd('parser', "!collectBlocks('oak_log', 1)", { check: (t) => /^Could not read the arguments of !collectBlocks\./.test(t) || 'unreadable' });
await cmd('parser', 'Use `!stats` first. !getEventLog("chat", 0)', { check: (t) => /chat OtherBot/.test(t) || 'backtick skip' });
note('parser', 'unknown-command hint (agent.js helper)', closestCommandHint('!collectBlock', cmdIndex.getCommandNames()) === ' Closest command: !collectBlocks.',
    closestCommandHint('!collectBlock', cmdIndex.getCommandNames()) + ' | ' + closestCommandHint('!craftItem', cmdIndex.getCommandNames()));

// ================================================================ 5. upstream failure texts and removed commands
await cmd('upstream', '!givePlayer("NoSuchPlayer", "stick", 1)', { check: (t) => /Could not find NoSuchPlayer/.test(t) || 'text' });
await cmd('upstream', '!goToPlayer("NoSuchPlayer", 2)', { check: (t) => /Could not find NoSuchPlayer/.test(t) || 'text' });
await cmd('upstream', '!followPlayer("NoSuchPlayer", 2)', { check: (t) => /Could not find NoSuchPlayer/.test(t) || 'text' });
await cmd('upstream', '!goToBed', { check: (t) => (/bed/i.test(t) && !/bedrock/.test(t) && bot.entity.position.y > -62) || 'bedrock picked?' });
await cmd('upstream', '!useOn("diamond_hoe", "grass_block")', { check: (t) => !SUSPICIOUS.test(t) && /hoe/.test(t) || 'missing tool text' });
con(`summon villager ${OX + 2} ${Y} ${OZ - 3} {Age:-24000,NoAI:1b}`);
await sleep(1500);
await cmd('upstream', '!entities', { check: (t) => /villager/i.test(t) || 'no villager listed' });
await cmd('upstream', '!stats', { check: (t) => /Biome: (?!undefined)/.test(t) && /Current Action/.test(t) || 'stats' });
{
    // a resume action with a real player: follows until !stop
    const p = withTimeout(cmdIndex.executeCommand(agent, '!followPlayer("OtherBot", 2)'), 30000);
    await sleep(4000);
    const d = bot.entity.position.distanceTo(other.entity.position);
    const stopText = await cmd('upstream', '!stop');
    const r = await p;
    note('upstream', '!followPlayer("OtherBot", 2) follows until !stop', d < 3.5 && !(r && r.__timeout),
        `distance after 4 s: ${d.toFixed(1)}; result: ${r === undefined ? '(undefined)' : JSON.stringify(r)}; stop: ${stopText}`);
}
for (const m of ['!placeHere("dirt")', '!attack("cow")', '!attackPlayer("OtherBot")'])
    await cmd('removed', m, { check: (t) => /is not a command\.$/.test(t) || 'should be removed' });

// ================================================================ 6. path search around a wall (upstream patch 3)
await resetArea(OX, OZ);
await tpBot(OX + 0.5, Y, OZ + 0.5);
await conAll([`fill ${OX + 3} ${Y} ${OZ - 3} ${OX + 3} ${Y + 2} ${OZ + 3} stone`], 300);
await sleep(800);
await cmd('path', `!goToCoordinates(${OX + 6}, ${Y}, ${OZ}, 1)`, { timeout: 60000,
    check: () => {
        let holes = 0;
        for (let z = OZ - 3; z <= OZ + 3; z++) for (let y = Y; y <= Y + 2; y++) if (bname(OX + 3, y, z) !== 'stone') holes++;
        const d = bot.entity.position.distanceTo(new Vec3(OX + 6.5, Y, OZ + 0.5));
        return (d < 2.5 && holes === 0) || `dist ${d.toFixed(1)} holes ${holes}`;
    } });

// ================================================================ 7. sweep: every other flag-on command once
await resetArea(OX, OZ);
await tpBot(OX + 0.5, Y, OZ + 0.5);
await tpBot(OX + 4.5, Y, OZ + 4.5, 'OtherBot');
await conAll([`clear ${NAME}`, `give ${NAME} dirt 16`, `give ${NAME} oak_log 6`, `give ${NAME} bread 4`, `give ${NAME} wooden_pickaxe 1`,
    `give ${NAME} oak_sign 2`, `give ${NAME} bone_meal 4`, `give ${NAME} wheat 4`, `give ${NAME} coal 4`, `give ${NAME} raw_iron 1`,
    `give ${NAME} furnace 1`, `give ${NAME} oak_sapling 2`,
    `setblock ${OX + 3} ${Y} ${OZ} chest`, `setblock ${OX - 3} ${Y} ${OZ + 3} oak_log`, `setblock ${OX - 3} ${Y + 1} ${OZ + 3} oak_log`,
    `summon cow ${OX - 5} ${Y} ${OZ - 5} {NoAI:1b}`, `summon villager ${OX + 6} ${Y} ${OZ - 6} {NoAI:1b,VillagerData:{profession:"minecraft:farmer",level:2,type:"minecraft:plains"}}`,
    `effect give ${NAME} hunger 3 255 true`], 150);
await sleep(3500);
const villagerId = Object.values(bot.entities).find(e => e.name === 'villager')?.id ?? 0;
const cowId = Object.values(bot.entities).find(e => e.name === 'cow')?.id ?? 0;
const sweep = [
    '!inventory', '!nearbyBlocks', '!craftable', '!modes', '!savedPlaces', '!getCraftingPlan("wooden_pickaxe")', '!getCraftingPlan("stick", 2)',
    '!rememberHere("spot1")', '!savedPlaces', `!moveAway(3)`, '!goToRememberedPlace("spot1")',
    '!searchForBlock("oak_log", 32)', '!searchForEntity("cow", 32)', '!consume("bread")', '!equip("wooden_pickaxe")', '!discard("dirt", 1)',
    '!putInChest("dirt", 2)', '!viewChest', '!takeFromChest("dirt", 1)',
    '!stay(2)', '!setMode("item_collecting", false)', '!lookAtPlayer("OtherBot", "at")', `!lookAtPosition(${OX + 5}, ${Y}, ${OZ + 5})`,
    '!goal("Play the game.")', '!endGoal',
    `!showVillagerTrades(${villagerId})`, `!tradeWithVillager(${villagerId}, 1, 1)`,
    '!digDown(2)', '!goToSurface',
    `!travelTo(${OX + 5}, ${Y}, ${OZ - 2}, 1)`, '!goToEntity("OtherBot", 2, 0)', '!keepDistanceFromEntity("OtherBot", 3, 6, 3)',
    `!placeBlockAt("dirt", ${OX + 1}, ${Y}, ${OZ - 1})`, `!breakBlockAt(${OX + 1}, ${Y}, ${OZ - 1})`,
    `!placeBlocks("${OX - 1} ${Y} ${OZ - 2} dirt; ${OX - 2} ${Y} ${OZ - 2} dirt")`,
    `!breakBlocksInRegion(${OX - 2}, ${Y}, ${OZ - 2}, ${OX - 1}, ${Y}, ${OZ - 2}, "dirt")`,
    `!fillRegion("dirt", ${OX - 6}, ${Y}, ${OZ + 6}, ${OX - 5}, ${Y}, ${OZ + 7}, "solid")`,
    `!placeBlockAt("oak_sapling", ${OX - 6}, ${Y + 1}, ${OZ + 6})`,
    `!useItemOnBlockAt("bone_meal", ${OX - 6}, ${Y + 1}, ${OZ + 6})`,
    `!useItemOnBlocksInRegion("bone_meal", ${OX - 6}, ${Y + 1}, ${OZ + 6}, ${OX - 6}, ${Y + 1}, ${OZ + 6}, "oak_sapling")`,
    `!useItemOnEntity("${cowId}", "wheat")`, '!equipToSlot("wooden_pickaxe", "hand")', '!useItem("bread", "none", 32)',
    `!inspectContainerAt(${OX + 3}, ${Y}, ${OZ})`, `!putInContainerAt(${OX + 3}, ${Y}, ${OZ}, "dirt", "1")`,
    `!takeFromContainerAt(${OX + 3}, ${Y}, ${OZ}, "dirt", "*")`,
    '!tossItem("dirt", "1", "here")', '!collectDroppedItems("dirt", 8)',
    '!findEntities("cow,player", 32)', '!entityInfo("OtherBot")', `!blockInfo(${OX + 3}, ${Y}, ${OZ})`, '!findBlocks("chest", 16, 5)',
    `!scanRegion(${OX}, ${Y - 1}, ${OZ}, ${OX + 3}, ${Y}, ${OZ + 1})`,
    `!rememberPlace("chestspot", ${OX + 3}, ${Y}, ${OZ}, "a chest")`, '!listPlaces', '!writeNote("k1", "v1")', '!readNotes', '!readNotes("k1")',
    '!sendMessage("OtherBot", "hi there")', '!sendMessage("all", "public hello")', '!readMessageLog', '!readMessageLog(5, "OtherBot")',
    `!writeSign(${OX - 2}, ${Y}, ${OZ + 2}, "line one|line two", "oak_sign")`, `!readSigns(${OX - 2}, ${Y}, ${OZ + 2}, 4)`,
    '!searchDocs("event log", 2)', '!searchDocs("getEventLog", 1)',
    '!smeltItem("raw_iron", 1)', '!clearFurnace',
    '!collectBlocks("oak_log", 1)',
    `!attackEntity("${cowId}", 0, 20)`,
    '!startConversation("OtherBot", "hello")', '!endConversation("OtherBot")',
    '!stop',
];
other.chat('message for the log');
for (const m of sweep) await cmd('sweep', m, { timeout: 90000 });

// ---------------------------------------------------------------- summary
looping = false;
const fails = results.filter(r => r.pass === false);
const summary = { total: results.length, pass: results.filter(r => r.pass).length, fail: fails.length, kills: record.kills,
    failed: fails.map(r => r.message) };
fs.writeFileSync(path.join(OUT_DIR, 'summary.json'), JSON.stringify(summary, null, 2));
console.log('\nSUMMARY', JSON.stringify(summary, null, 2));
try { bot.quit(); other.quit(); } catch (_) {}
await sleep(500);
process.exit(0);
