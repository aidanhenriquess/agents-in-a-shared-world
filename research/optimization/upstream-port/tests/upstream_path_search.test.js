// Ported mindcraft-ce develop fix b3888b7 (#112): goToGoal's path check searches for its whole second,
// not one 40 ms slice. Runs only when upstream_fixes is on (default: follows extended_commands); the
// flag-off tests pin the old behaviour. See research/optimization/upstream-port.md.
import test from 'node:test';
import assert from 'node:assert/strict';
import minecraftData from 'minecraft-data';
import { Vec3 } from 'vec3';
import rootSettings from '../settings.js';
import { setSettings } from '../src/agent/settings.js';
import { searchPath } from '../src/utils/upstream_fixes.js';
import { initBot } from '../src/utils/mcdata.js';
import { goToGoal } from '../src/agent/library/skills.js';
import { getSkillDocs } from '../src/agent/library/index.js';

const VERSION = '1.21.11';

function useSettings(extra) {
    setSettings({ ...rootSettings, minecraft_version: VERSION, host: '127.0.0.1', port: 1, auth: 'offline', ...extra });
}

// ---------------------------------------------------------------------------
// b3888b7: searchPath
// ---------------------------------------------------------------------------
// A stand-in for mineflayer-pathfinder's search: the same generator shape as bot.pathfinder.getPathFromTo,
// one result per slice, and a getPathTo that, like the real one, returns only the first.
function fakeSearchBot(statuses, { onSlice } = {}) {
    const calls = { slices: 0, lava: 0, options: null, getPathTo: 0 };
    const bot = {
        entity: { position: { x: 0, y: 64, z: 0 } },
        pathfinder: {
            getPathFromTo: function* (_movements, _start, _goal, options) {
                calls.options = options;
                for (const status of statuses) {
                    calls.slices++;
                    const until = Date.now() + 3; // a real slice thinks for up to 40 ms
                    while (Date.now() < until) { /* thinking */ }
                    onSlice?.(bot, calls.slices);
                    yield { result: { status, path: [] } };
                    if (status !== 'partial') return;
                }
            },
            getPathTo(movements, goal, timeout) {
                calls.getPathTo++;
                return this.getPathFromTo(movements, bot.entity.position, goal, { timeout }).next().value.result;
            },
        },
    };
    const movements = { updateLavaAvoidance: () => { calls.lava++; } };
    return { bot, movements, calls };
}

test('the first slice alone says "partial", which is why reading only it found no route', () => {
    const { bot, movements } = fakeSearchBot(['partial', 'partial', 'success']);
    assert.equal(bot.pathfinder.getPathTo(movements, {}, 1000).status, 'partial');
});

test('searchPath reports a route found in a later slice', async () => {
    const { bot, movements, calls } = fakeSearchBot(['partial', 'partial', 'success']);
    const result = await searchPath(bot, movements, {}, 1000);
    assert.equal(result.status, 'success');
    assert.equal(calls.slices, 3);
    assert.equal(calls.options.timeout, 1000, 'the whole budget is passed on to the search');
    assert.equal(calls.lava, 1, 'lava avoidance is refreshed first, as getPathTo does');
});

test('searchPath says so when the search runs out of time or finds nothing', async () => {
    for (const end of ['timeout', 'noPath']) {
        const { bot, movements } = fakeSearchBot(['partial', end]);
        assert.equal((await searchPath(bot, movements, {}, 1000)).status, end);
    }
});

test('the game keeps running between slices', async () => {
    let timerRan = false;
    setTimeout(() => { timerRan = true; }, 0);
    const { bot, movements } = fakeSearchBot(['partial', 'partial', 'partial', 'success']);
    await searchPath(bot, movements, {}, 1000);
    assert.ok(timerRan);
});

test('an interrupted action stops searching at the next slice', async () => {
    const { bot, movements, calls } = fakeSearchBot(['partial', 'partial', 'partial', 'success'], {
        onSlice: (b, n) => { if (n === 2) b.interrupt_code = true; },
    });
    const result = await searchPath(bot, movements, {}, 1000);
    assert.equal(result.status, 'partial');
    assert.equal(calls.slices, 2);
});

test('skills.js gains no export and no skill doc from the port', async () => {
    const skills = await import('../src/agent/library/skills.js');
    assert.equal(skills.searchPath, undefined);
    assert.ok(!getSkillDocs().some(doc => doc.startsWith('skills.searchPath')));
});

// goToGoal against a pretend pathfinder whose route is found in slice 3. Game data is needed for
// mc.getBlockId (goToGoal's glass list) and for new pf.Movements(bot).
let gameDataLoaded = false;
function loadGameData() {
    if (gameDataLoaded) return;
    useSettings({});
    const loader = initBot('GameData');
    loader.on('error', () => {});
    loader.emit('login');
    loader.end();
    gameDataLoaded = true;
}

function goalBot(statuses) {
    const seen = { searches: 0, getPathTo: 0, movements: null, goto: 0 };
    const bot = {
        registry: minecraftData(VERSION), version: VERSION, game: { minY: -64 },
        entity: { position: new Vec3(0, 64, 0) }, output: '', interrupt_code: false,
        inventory: { items: () => [], slots: [] },
        pathfinder: {
            *getPathFromTo() {
                seen.searches++;
                for (const status of statuses) {
                    yield { result: { status, path: [] } };
                    if (status !== 'partial') return;
                }
            },
            getPathTo(movements, goal, timeout) {
                seen.getPathTo++;
                return this.getPathFromTo(movements, bot.entity.position, goal, { timeout }).next().value.result;
            },
            setMovements(m) { seen.movements = m; },
            goto: () => { seen.goto++; return Promise.resolve(); },
        },
    };
    return { bot, seen };
}

test('flag on: goToGoal walks without digging when the route takes more than one slice to find', async () => {
    loadGameData();
    useSettings({ extended_commands: true });
    const { bot, seen } = goalBot(['partial', 'partial', 'success']);
    assert.equal(await goToGoal(bot, {}), true);
    assert.match(bot.output, /Found non-destructive path\./);
    assert.equal(seen.getPathTo, 0);
    assert.equal(seen.movements.digCost, 10, 'the non-destructive movements were chosen');
});

test('flag off: goToGoal reads one slice, as before, and falls back to destructive movements', async () => {
    loadGameData();
    useSettings({ extended_commands: false });
    const { bot, seen } = goalBot(['partial', 'partial', 'success']);
    assert.equal(await goToGoal(bot, {}), true);
    assert.match(bot.output, /Path not found, but attempting to navigate anyway using destructive movements\./);
    assert.equal(seen.getPathTo, 2);
    assert.notEqual(seen.movements.digCost, 10);
});

test('flag on: an action stopped during either search never starts walking', async () => {
    loadGameData();
    useSettings({ extended_commands: true });
    for (const cancelOn of [1, 2]) {
        let searches = 0;
        const bot = {
            registry: minecraftData(VERSION), version: VERSION, game: { minY: -64 },
            entity: { position: new Vec3(0, 64, 0) }, output: '', inventory: { items: () => [], slots: [] },
            pathfinder: {
                *getPathFromTo() {
                    if (++searches === cancelOn) {
                        setImmediate(() => { bot.interrupt_code = true; });
                        yield { result: { status: 'partial' } };
                        assert.fail('search continued after the stop');
                    }
                    yield { result: { status: 'noPath' } };
                },
                setMovements() { assert.fail('movements changed after the stop'); },
                goto() { assert.fail('walking started after the stop'); },
            },
        };
        assert.equal(await goToGoal(bot, {}), false);
        assert.equal(searches, cancelOn);
    }
});
