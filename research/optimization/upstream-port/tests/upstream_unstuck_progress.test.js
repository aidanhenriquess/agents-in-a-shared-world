// Port of the unstuck mode of mindcraft-ce `agent-system` (src/agent/progress.js, src/agent/modes.js):
// "stuck" means no progress (no new block cell, no dig in progress) for max_stuck_time seconds; the bot then
// moves 3 blocks away for at most 15 s and the process is never killed. Only with unstuck_progress on
// (default: follows extended_commands). With it off the old mode runs: moveAway(5) and a kill after 10 s.
import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import minecraftData from 'minecraft-data';
import { Vec3 } from 'vec3';
import rootSettings from '../settings.js';
import { setSettings } from '../src/agent/settings.js';
import { ProgressTracker, unstuckProgressEnabled, UNSTUCK_RECOVERY } from '../src/agent/progress.js';
import { initModes } from '../src/agent/modes.js';
import { ActionManager } from '../src/agent/action_manager.js';
import { initBot } from '../src/utils/mcdata.js';

const VERSION = '1.21.11';
const MODES_OFF = { self_preservation: false, unstuck: true, cowardice: false, self_defense: false, hunting: false,
    item_collecting: false, torch_placing: false, elbow_room: false, idle_staring: false, cheat: false };

function useSettings(extra) {
    setSettings({ ...rootSettings, minecraft_version: VERSION, host: '127.0.0.1', port: 1, auth: 'offline',
        narrate_behavior: false, ...extra });
}

let loaded = false;
function loadGameData() {
    if (loaded) return;
    useSettings({});
    const bot = initBot('GameData');
    bot.on('error', () => {});
    bot.emit('login');
    bot.end();
    loaded = true;
}

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function until(check, ms = 5000) {
    const end = Date.now() + ms;
    while (!check()) {
        if (Date.now() > end) throw new Error('condition not met in time');
        await sleep(20);
    }
}

// ---------------------------------------------------------------------------
// Gate and tracker
// ---------------------------------------------------------------------------
test('unstuckProgressEnabled follows extended_commands unless unstuck_progress is a boolean', () => {
    assert.equal(unstuckProgressEnabled({}), false);
    assert.equal(unstuckProgressEnabled(null), false);
    assert.equal(unstuckProgressEnabled({ extended_commands: true }), true);
    assert.equal(unstuckProgressEnabled({ extended_commands: 'true' }), false);
    assert.equal(unstuckProgressEnabled({ extended_commands: true, unstuck_progress: false }), false);
    assert.equal(unstuckProgressEnabled({ extended_commands: false, unstuck_progress: true }), true);
});

test('slow digging in one place is progress; walking between the same cells is not (agent-system test)', () => {
    let now = 0;
    const progress = new ProgressTracker(() => now);
    const bot = { entity: { position: new Vec3(0, 64, 0) },
        targetDigBlock: { name: 'obsidian', position: new Vec3(0, 63, 0) }, digTime: () => 75000 };
    progress.observe(bot);
    now = 45000; progress.observe(bot);
    assert.equal(progress.healthy(), true);
    now = 81000; progress.observe(bot);
    assert.equal(progress.healthy(), false);
    bot.targetDigBlock = null;
    progress.reset();
    for (now = 82000; now < 112000; now += 1000) { bot.entity.position.x = now % 2000 ? 0 : 1; progress.observe(bot); }
    assert.equal(progress.healthy(), false);
});

test('reaching new cells keeps an action healthy; standing still for 20 s does not', () => {
    let now = 0;
    const progress = new ProgressTracker(() => now);
    const bot = { entity: { position: new Vec3(0.5, 64, 0.5) }, targetDigBlock: null, digTime: () => 0 };
    for (let i = 0; i < 30; i++) { now += 1000; bot.entity.position.x += 1; progress.observe(bot); }
    assert.equal(progress.healthy(), true);
    now += 19000; progress.observe(bot);
    assert.equal(progress.healthy(), true);
    now += 2000; progress.observe(bot);
    assert.equal(progress.healthy(), false);
    // A cell last seen more than 2 minutes ago counts as new again.
    now += 121000; bot.entity.position.x = 0.5; progress.observe(bot);
    assert.equal(progress.healthy(), true);
});

test('a dig whose time cannot be read is still bounded', () => {
    let now = 0;
    const progress = new ProgressTracker(() => now);
    const bot = { entity: { position: new Vec3(0, 64, 0) }, targetDigBlock: { name: 'stone', position: new Vec3(1, 64, 0) },
        digTime: () => { throw new Error('no tool data'); } };
    progress.observe(bot);
    now = 26000; progress.observe(bot);
    assert.equal(progress.healthy(), false);
});

// ---------------------------------------------------------------------------
// The mode, end to end through ActionManager, with a pathfinder that never arrives
// ---------------------------------------------------------------------------
function stuckAgent() {
    const goals = [];
    let rejectGoto = null;
    const bot = {
        registry: minecraftData(VERSION), version: VERSION, game: { minY: -64, gameMode: 'survival' },
        username: 'Andy', entity: { position: new Vec3(0.5, 64, 0.5), effects: {} }, entities: {},
        inventory: { items: () => [], slots: [] }, output: '', interrupt_code: false,
        targetDigBlock: null, digTime: () => 0,
        blockAt: (p) => ({ name: 'stone', position: p }),
        emit() {}, stopDigging() {}, clearControlStates() { bot.controlsCleared = (bot.controlsCleared || 0) + 1; },
        collectBlock: { cancelTask() {} }, pvp: { stop() {} },
        pathfinder: {
            *getPathFromTo() { yield { result: { status: 'noPath', path: [] } }; },
            getPathTo() { return { status: 'noPath', path: [] }; },
            setMovements() {},
            goto(goal) { goals.push(goal); return new Promise((_, reject) => { rejectGoto = reject; }); },
            setGoal(goal) { if (goal === null && rejectGoto) { rejectGoto(new Error('GoalChanged')); rejectGoto = null; } },
            stop() { if (rejectGoto) { rejectGoto(new Error('PathStopped')); rejectGoto = null; } },
        },
    };
    const record = { kills: [], messages: [] };
    const agent = {
        name: 'Andy', bot, shut_up: true,
        prompter: { getInitModes: () => MODES_OFF },
        self_prompter: { isActive: () => false, stopLoop() {} },
        history: { add() {} },
        isIdle: () => !agent.actions.executing,
        clearBotLogs() { bot.output = ''; bot.interrupt_code = false; },
        requestInterrupt() { bot.interrupt_code = true; bot.pathfinder.stop(); },
        cleanKill(msg) { record.kills.push(msg); },
        handleMessage(role, msg) { record.messages.push([role, msg]); },
        openChat() {},
    };
    agent.actions = new ActionManager(agent);
    initModes(agent);
    return { agent, bot, goals, record };
}

// Starts an action that runs until it is interrupted, like a collect that stands at an unreachable block.
function startStuckAction(agent) {
    agent.actions.runAction('action:collectBlocks', async () => {
        while (!agent.bot.interrupt_code) await sleep(20);
    });
}

test('flag on: no progress for 20 s moves the bot 3 blocks away, gives up after the limit, and never kills', async () => {
    loadGameData();
    useSettings({ extended_commands: true });
    const saved = { ...UNSTUCK_RECOVERY };
    UNSTUCK_RECOVERY.limitMs = 300;
    mock.timers.enable({ apis: ['Date'], now: 1_000_000 });
    const quiet = console.log;
    console.log = () => {};
    try {
        const { agent, bot, goals, record } = stuckAgent();
        startStuckAction(agent);
        await until(() => agent.actions.executing);
        await agent.bot.modes.update();               // tracker starts
        mock.timers.tick(19000);
        await agent.bot.modes.update();
        assert.equal(agent.actions.currentActionLabel, 'action:collectBlocks', 'not stuck before 20 s');
        mock.timers.tick(2000);
        await agent.bot.modes.update();               // 21 s with no new cell
        await until(() => goals.length > 0);
        assert.equal(agent.actions.currentActionLabel, 'mode:unstuck');
        assert.equal(goals[0].goal.rangeSq, 9, 'moveAway(3)');
        await until(() => record.messages.length > 0);
        assert.deepEqual(record.kills, []);
        const [role, msg] = record.messages[0];
        assert.equal(role, 'system');
        assert.match(msg, /Your previous action 'action:collectBlocks' was interrupted by unstuck\./);
        assert.match(msg, /I'm stuck!\nCould not move 3 blocks away within 0\.3 s\./);
        assert.ok(bot.controlsCleared >= 1);
        assert.equal(agent.actions.executing, false);
        await sleep(200);
        assert.deepEqual(record.kills, [], 'still no kill afterwards');
    } finally {
        console.log = quiet;
        mock.timers.reset();
        Object.assign(UNSTUCK_RECOVERY, saved);
    }
});

test('flag on: digging that takes its expected time is not "stuck"', async () => {
    loadGameData();
    useSettings({ extended_commands: true });
    mock.timers.enable({ apis: ['Date'], now: 2_000_000 });
    const quiet = console.log;
    console.log = () => {};
    try {
        const { agent, bot, goals } = stuckAgent();
        bot.targetDigBlock = { name: 'obsidian', position: new Vec3(1, 64, 0) };
        bot.digTime = () => 60000;
        startStuckAction(agent);
        await until(() => agent.actions.executing);
        await agent.bot.modes.update();
        for (let i = 0; i < 6; i++) { mock.timers.tick(10000); await agent.bot.modes.update(); }
        await sleep(50);
        assert.equal(goals.length, 0, 'no move while the 60 s dig is within its time');
        assert.equal(agent.actions.currentActionLabel, 'action:collectBlocks');
        agent.requestInterrupt();
        await until(() => !agent.actions.executing);
    } finally {
        console.log = quiet;
        mock.timers.reset();
    }
});

test('flag off: the old mode still runs: moveAway(5) and the kill 10 s later', { timeout: 30000 }, async () => {
    loadGameData();
    useSettings({ extended_commands: false });
    mock.timers.enable({ apis: ['Date'], now: 3_000_000 });
    const quiet = console.log, quietErr = console.error;
    console.log = () => {};
    console.error = () => {};
    try {
        const { agent, goals, record } = stuckAgent();
        startStuckAction(agent);
        await until(() => agent.actions.executing);
        await agent.bot.modes.update();
        mock.timers.tick(21000);
        await agent.bot.modes.update();
        await until(() => goals.length > 0);
        assert.equal(goals[0].goal.rangeSq, 25, 'moveAway(5)');
        await until(() => record.kills.length > 0, 15000);
        assert.deepEqual(record.kills, ["Got stuck and couldn't get unstuck"]);
        agent.requestInterrupt();
        await until(() => !agent.actions.executing);
    } finally {
        console.log = quiet;
        console.error = quietErr;
        mock.timers.reset();
    }
});
