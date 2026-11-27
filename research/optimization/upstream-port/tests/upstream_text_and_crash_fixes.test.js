// Ported mindcraft-ce develop fixes for failure text and crashes (research/optimization/upstream-port.md).
// Each runs only when upstream_fixes is on (default: follows extended_commands). Every test checks the
// new behaviour with the flag on and the old behaviour, unchanged, with the flag off.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Vec3 } from 'vec3';
import rootSettings from '../settings.js';
import { setSettings } from '../src/agent/settings.js';
import { initBot } from '../src/utils/mcdata.js';
import * as mc from '../src/utils/mcdata.js';
import * as skills from '../src/agent/library/skills.js';
import * as world from '../src/agent/library/world.js';
import '../src/agent/commands/index.js'; // first: queries.js and index.js import each other
import { queryList } from '../src/agent/commands/queries.js';
import { ActionManager } from '../src/agent/action_manager.js';
import { uninstallDiagonalCornerFix, loginSkinCommand } from '../src/utils/upstream_fixes.js';

const VERSION = '1.21.11';
function flag(on) {
    setSettings({ ...rootSettings, minecraft_version: VERSION, host: '127.0.0.1', port: 1, auth: 'offline', extended_commands: on });
}

// mcdata.js loads its game data when a bot logs in. A bot pointed at a closed port never connects;
// telling it that it logged in loads the data all the same.
let loaded = false;
function loadGameData() {
    if (loaded) return;
    flag(false);
    const bot = initBot('GameData');
    bot.on('error', () => {});
    bot.emit('login');
    bot.end();
    uninstallDiagonalCornerFix();
    loaded = true;
}

const both = [true, false];

// ---------------------------------------------------------------------------
// 5bc7b2b: a player who is not on the server
// ---------------------------------------------------------------------------
function loneBot() {
    const me = { id: 1, type: 'player', username: 'Andy', position: new Vec3(0, 64, 0) };
    return { username: 'Andy', players: {}, entities: { 1: me }, entity: me, output: '',
        modes: { isOn: () => false, pause: () => {}, unpause: () => {} } };
}

test('5bc7b2b flag on: giveToPlayer, goToPlayer and followPlayer report a missing player', async () => {
    flag(true);
    const bot = loneBot();
    assert.equal(await skills.giveToPlayer(bot, 'oak_log', 'Nobody'), false);
    assert.match(bot.output, /Could not find Nobody\./);
    assert.equal(await skills.goToPlayer(bot, 'Nobody'), false);
    assert.equal(await skills.followPlayer(bot, 'Nobody'), false);
});

test('5bc7b2b flag off: the same calls throw a TypeError, as before', async () => {
    flag(false);
    for (const call of [
        b => skills.giveToPlayer(b, 'oak_log', 'Nobody'),
        b => skills.goToPlayer(b, 'Nobody'),
        b => skills.followPlayer(b, 'Nobody'),
    ]) await assert.rejects(call(loneBot()), TypeError);
});

// ---------------------------------------------------------------------------
// 61059c1: leftover debug line in giveToPlayer
// ---------------------------------------------------------------------------
test('61059c1: the bare height line is gone with the flag on and still there with it off', async () => {
    for (const on of both) {
        flag(on);
        const me = { id: 1, type: 'player', username: 'Andy', position: new Vec3(0, 70, 0) };
        const other = { id: 2, type: 'player', username: 'Bea', position: new Vec3(0, 64, 3) };
        const bot = { username: 'Andy', players: { Bea: { entity: other } }, entities: { 1: me, 2: other }, entity: me,
            output: '', modes: { isOn: (m) => m === 'cheat', pause: () => {}, unpause: () => {} },
            chat: () => {}, inventory: { items: () => [] }, lookAt: async () => {} };
        await skills.giveToPlayer(bot, 'oak_log', 'Bea').catch(() => {});
        const lines = bot.output.split('\n');
        assert.equal(lines.includes('70'), !on, `flag ${on}: ${JSON.stringify(lines)}`);
    }
});

// ---------------------------------------------------------------------------
// 1854b04: bedrock is not a bed
// ---------------------------------------------------------------------------
test('1854b04: goToBed matches beds only with the flag on, bedrock too with it off', async () => {
    for (const on of both) {
        flag(on);
        let matching = null;
        const bot = { output: '', findBlocks: (o) => { matching = o.matching; return []; } };
        assert.equal(await skills.goToBed(bot), false);
        assert.equal(matching({ name: 'red_bed' }), true);
        assert.equal(matching({ name: 'bedrock' }), !on);
    }
});

// ---------------------------------------------------------------------------
// 89cc2dd + df71a8a: craftRecipe
// ---------------------------------------------------------------------------
test('89cc2dd flag on: craftRecipe says an item has no crafting recipe', async () => {
    loadGameData();
    flag(true);
    for (const name of ['raw_porkchop', 'not_an_item']) {
        const bot = { output: '', entity: { position: new Vec3(0, 64, 0) } };
        assert.equal(await skills.craftRecipe(bot, name, 1), false, name);
        assert.match(bot.output, new RegExp(`${name} is either not an item, or it does not have a crafting recipe!`));
    }
});

test('89cc2dd flag off: the same names still throw a TypeError', async () => {
    loadGameData();
    flag(false);
    for (const name of ['raw_porkchop', 'not_an_item']) {
        const bot = { output: '', entity: { position: new Vec3(0, 64, 0) } };
        await assert.rejects(skills.craftRecipe(bot, name, 1), TypeError, name);
    }
});

// A bot carrying planks and a crafting table, with no table nearby. The chest recipe needs a table.
function tableCrafter({ freeSpot }) {
    const slots = [{ name: 'oak_planks', count: 8, type: mc.getItemId('oak_planks') },
        { name: 'crafting_table', count: 1, type: mc.getItemId('crafting_table') }];
    const crafted = [];
    const air = position => ({ name: 'air', position, drops: [], diggable: false });
    const ground = position => ({ name: 'stone', position, drops: [1], diggable: true });
    const bot = {
        output: '', interrupt_code: false,
        entity: { position: new Vec3(0, 64, 0) },
        inventory: { slots, items: () => slots, findInventoryItem: () => null },
        modes: { isOn: () => false },
        game: { gameMode: 'survival' },
        recipesFor: (_id, _meta, _count, table) => (table ? [{ id: mc.getItemId('chest'), inShape: [] }] : []),
        craft: (...args) => { crafted.push(args); return Promise.resolve(); },
        findBlocks: ({ matching }) => (typeof matching === 'function' && freeSpot ? [freeSpot] : []),
        blockAt: position => (freeSpot && position.y < freeSpot.y ? ground(position) : air(position)),
    };
    return { bot, crafted };
}

test('df71a8a flag on: no free spot for the crafting table means nothing is crafted', async () => {
    loadGameData();
    flag(true);
    const { bot, crafted } = tableCrafter({ freeSpot: null });
    assert.equal(await skills.craftRecipe(bot, 'chest', 1), false);
    assert.match(bot.output, /Could not find a free space to place a crafting table for chest\./);
    assert.deepEqual(crafted, []);
});

test('df71a8a flag on: a crafting table that can\'t be placed means nothing is crafted', async () => {
    loadGameData();
    flag(true);
    const { bot, crafted } = tableCrafter({ freeSpot: new Vec3(2, 64, 0) });
    assert.equal(await skills.craftRecipe(bot, 'chest', 1), false);
    assert.match(bot.output, /Could not place a crafting table for chest\./);
    assert.deepEqual(crafted, []);
});

test('df71a8a flag off: no free spot still throws a TypeError', async () => {
    loadGameData();
    flag(false);
    const { bot } = tableCrafter({ freeSpot: null });
    await assert.rejects(skills.craftRecipe(bot, 'chest', 1), TypeError);
});

// ---------------------------------------------------------------------------
// 1b92b5e: placement failure says why
// ---------------------------------------------------------------------------
test('1b92b5e: a failed placement gives its reason with the flag on, not with it off', async () => {
    for (const on of both) {
        flag(on);
        const dest = new Vec3(1, 64, 2);
        const bot = {
            output: '', modes: { isOn: () => false }, game: { gameMode: 'survival' },
            entity: { position: dest.offset(0.5, 0, 0.5) },
            blockAt: position => ({ name: position.equals(dest) ? 'air' : 'stone', position }),
            inventory: { findInventoryItem: () => ({ name: 'torch', type: 1 }) },
            equip: () => Promise.resolve(), lookAt: () => Promise.resolve(),
            placeBlock: () => Promise.reject(new Error('No block has been placed: the block is still air')),
        };
        assert.equal(await skills.placeBlock(bot, 'torch', dest.x, dest.y, dest.z), false);
        if (on) assert.match(bot.output, /Failed to place torch at \(1, 64, 2\): No block has been placed: the block is still air\n/);
        else assert.match(bot.output, /Failed to place torch at \(1, 64, 2\)\.\n$/);
    }
});

// ---------------------------------------------------------------------------
// 8c5481d: useToolOn notices a missing tool
// ---------------------------------------------------------------------------
test('8c5481d: useToolOn stops on a missing tool with the flag on; with it off it carries on', async () => {
    for (const on of both) {
        flag(on);
        let equipped = 0;
        const bot = { output: '', game: { gameMode: 'survival' }, inventory: { slots: [null, { name: 'dirt' }], items: () => [] },
            equip: () => { equipped++; return Promise.resolve(); }, activateItem: () => Promise.resolve() };
        const res = await skills.useToolOn(bot, 'shears', 'nothing').catch(err => err);
        if (on) {
            assert.equal(res, false);
            assert.match(bot.output, /You do not have any shears to use\./);
        } else {
            assert.doesNotMatch(bot.output, /You do not have any shears to use\./);
        }
    }
    // Hand needs no tool, and creative mode needs none either.
    flag(true);
    for (const [tool, mode] of [['hand', 'survival'], ['shears', 'creative']]) {
        const bot = { output: '', game: { gameMode: mode }, inventory: { slots: [], items: () => [] } };
        await skills.useToolOn(bot, tool, 'nothing').catch(() => {});
        assert.doesNotMatch(bot.output, /You do not have any/, `${tool} in ${mode}`);
    }
});

// ---------------------------------------------------------------------------
// 1c401a3: unknown biome. (ad9015c, the !stats "Current Action" line break, is already in REPO from the
// main run's prompt work, gated on extended_commands, so it is not part of this port.)
// ---------------------------------------------------------------------------
function statsAgent({ biome = 1, timeOfDay = 13000 } = {}) {
    const me = { id: 1, type: 'player', username: 'Andy', position: new Vec3(0.5, 64, 0.5) };
    const bot = {
        username: 'Andy', entity: me, entities: { 1: me }, players: {},
        game: { gameMode: 'survival' }, health: 20, food: 20, rainState: 0, thunderState: 0,
        time: { timeOfDay }, world: { getBiome: () => biome },
        modes: { getMiniDocs: () => 'Agent Modes:' },
    };
    return { name: 'Andy', bot, actions: { currentActionLabel: '' }, isIdle: () => true };
}
const stats = queryList.find(q => q.name === '!stats');

test('1c401a3: a biome missing from the game data reads "unknown" with the flag on; throws with it off', () => {
    loadGameData();
    flag(true);
    assert.equal(world.getBiomeName(statsAgent({ biome: 99999 }).bot), 'unknown');
    assert.match(stats.perform(statsAgent({ biome: 99999 })), /\n- Biome: unknown\n/);
    assert.notEqual(world.getBiomeName(statsAgent({ biome: 1 }).bot), 'unknown');
    flag(false);
    assert.throws(() => world.getBiomeName(statsAgent({ biome: 99999 }).bot), TypeError);
});

// ---------------------------------------------------------------------------
// dea5488: a block the bot has no data for is "unknown", not "air"
// ---------------------------------------------------------------------------
test('dea5488: unloaded cells read "unknown" with the flag on and "air" with it off', () => {
    const bot = { entity: { position: new Vec3(0, 64, 0) }, blockAt: () => null };
    flag(true);
    assert.equal(world.getBlockAtPosition(bot, 0, -1, 0).name, 'unknown');
    assert.deepEqual(world.getSurroundingBlocks(bot), ['Block Below: unknown', 'Block at Legs: unknown', 'Block at Head: unknown']);
    assert.equal(world.getFirstBlockAboveHead(bot, null, 32), 'unknown (incomplete scan)');
    flag(false);
    assert.equal(world.getBlockAtPosition(bot, 0, -1, 0).name, 'air');
    assert.equal(world.getFirstBlockAboveHead(bot, null, 32), 'none');
    // Loaded cells read the same either way.
    const stone = { entity: { position: new Vec3(0, 64, 0) }, blockAt: (p) => ({ name: p.y >= 70 ? 'stone' : 'air' }) };
    for (const on of both) {
        flag(on);
        assert.equal(world.getFirstBlockAboveHead(stone, null, 32), 'stone (4 blocks up)');
    }
});

// ---------------------------------------------------------------------------
// e883f76: baby villagers
// ---------------------------------------------------------------------------
test('e883f76: !entities lists a baby villager as a baby with the flag on, as an adult with it off', () => {
    const entities = queryList.find(q => q.name === '!entities');
    const me = { id: 1, type: 'player', username: 'Andy', position: new Vec3(0, 64, 0) };
    const baby = { id: 7, type: 'mob', name: 'villager', position: new Vec3(2, 64, 0), metadata: { 16: true } };
    const bot = { username: 'Andy', entity: me, entities: { 1: me, 7: baby }, players: {} };
    const agent = { name: 'Andy', bot };
    flag(true);
    assert.match(entities.perform(agent), /Baby IDs: 7 \(babies cannot trade\)/);
    assert.equal(world.getVillagerProfession(baby), 'Unknown');
    flag(false);
    assert.match(entities.perform(agent), /Adults: \(7:Adult\)/);
    assert.equal(world.getVillagerProfession(baby), 'Adult');
});

// ---------------------------------------------------------------------------
// 0e07205: no "Stack trace: undefined" in a failed action's result
// ---------------------------------------------------------------------------
function fakeAgent() {
    const bot = { output: '', interrupt_code: false, emit: () => {} };
    const agent = {
        bot, history: { add: () => {} }, self_prompter: { isActive: () => false },
        clearBotLogs() { bot.output = ''; bot.interrupt_code = false; },
        requestInterrupt() { bot.interrupt_code = true; },
        cleanKill() { throw new Error('cleanKill should not be called'); },
    };
    agent.actions = new ActionManager(agent);
    return agent;
}

test('0e07205: a failed action\'s result has no stack line with the flag on; flag off keeps it', async () => {
    const quiet = console.error;
    console.error = () => {};
    try {
        for (const on of both) {
            flag(on);
            const agent = fakeAgent();
            const res = await agent.actions.runAction('action:test', () => { agent.bot.output += 'did a thing\n'; return Promise.reject(new Error('boom')); });
            assert.equal(res.success, false);
            assert.match(res.message, /!!Code threw exception!!\nError: Error: boom\n/);
            if (on) assert.doesNotMatch(res.message, /Stack trace/);
            else assert.match(res.message, /Stack trace:\nundefined\n$/);
        }
    } finally { console.error = quiet; }
});

// ---------------------------------------------------------------------------
// c2932b6: no "/skin clear" at login when the profile has no skin
// ---------------------------------------------------------------------------
test('c2932b6: with no skin nothing is sent with the flag on; "/skin clear" with it off', () => {
    const skinned = { skin: { model: 'classic', path: 'https://example.invalid/s.png' } };
    for (const on of both) {
        const s = { extended_commands: on };
        assert.equal(loginSkinCommand({}, s), on ? null : '/skin clear');
        assert.equal(loginSkinCommand(undefined, s), on ? null : '/skin clear');
        assert.equal(loginSkinCommand(skinned, s), '/skin set URL classic https://example.invalid/s.png');
    }
});
