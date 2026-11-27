// Ported mindcraft-ce develop fix a8f8254 (#131), a backport of PrismarineJS/mineflayer-pathfinder#393:
// no diagonal step past a solid corner, no diagonal jump onto a raised block. Installed at runtime on
// Movements.prototype by initBot() only when upstream_fixes is on (default: follows extended_commands).
// See research/optimization/upstream-port.md.
import test from 'node:test';
import assert from 'node:assert/strict';
import minecraftData from 'minecraft-data';
import blockFactory from 'prismarine-block';
import pf from 'mineflayer-pathfinder';
import rootSettings from '../settings.js';
import { setSettings } from '../src/agent/settings.js';
import {
    upstreamFixesEnabled, installDiagonalCornerFix, uninstallDiagonalCornerFix,
    diagonalCornerFixInstalled, applyUpstreamBotFixes
} from '../src/utils/upstream_fixes.js';
import { initBot } from '../src/utils/mcdata.js';

const VERSION = '1.21.11';

function useSettings(extra) {
    setSettings({ ...rootSettings, minecraft_version: VERSION, host: '127.0.0.1', port: 1, auth: 'offline', ...extra });
}

// ---------------------------------------------------------------------------
// Gate
// ---------------------------------------------------------------------------
test('upstreamFixesEnabled follows extended_commands unless upstream_fixes is a boolean', () => {
    assert.equal(upstreamFixesEnabled({}), false);
    assert.equal(upstreamFixesEnabled(null), false);
    assert.equal(upstreamFixesEnabled({ extended_commands: false }), false);
    assert.equal(upstreamFixesEnabled({ extended_commands: true }), true);
    assert.equal(upstreamFixesEnabled({ extended_commands: 'true' }), false);
    assert.equal(upstreamFixesEnabled({ extended_commands: true, upstream_fixes: false }), false);
    assert.equal(upstreamFixesEnabled({ extended_commands: false, upstream_fixes: true }), true);
    assert.equal(upstreamFixesEnabled({ extended_commands: true, upstream_fixes: 'no' }), true);
});

// ---------------------------------------------------------------------------
// a8f8254: diagonal corner fix
// ---------------------------------------------------------------------------
const registry = minecraftData(VERSION);
const Block = blockFactory(VERSION);

// A pretend bot in a world of stone. Open cells are dug out at feet and head height (y 64 and 65);
// raised cells have stone at y 64 and air above.
function botInWorld(openCells, raisedCells = []) {
    const open = new Set(openCells.map(([x, z]) => `${x},${z}`));
    const raised = new Set(raisedCells.map(([x, z]) => `${x},${z}`));
    const make = (name, pos) => {
        const block = Block.fromStateId(registry.blocksByName[name].defaultState, 0);
        block.position = pos;
        return block;
    };
    return {
        registry, version: VERSION, game: { minY: -64 }, entity: { effects: {} },
        pathfinder: { bestHarvestTool: () => null },
        inventory: { items: () => [], slots: [] },
        entities: {},
        blockAt(pos) {
            const p = pos.floored();
            const key = `${p.x},${p.z}`;
            if (raised.has(key)) return make(p.y === 64 ? 'stone' : p.y >= 65 && p.y <= 66 ? 'air' : 'stone', p);
            if ((p.y === 64 || p.y === 65) && open.has(key)) return make('air', p);
            return make('stone', p);
        },
    };
}

function movesFrom(movements, x, z) {
    return movements.getNeighbors({ x, y: 64, z, remainingBlocks: 0 }).map(m => `${m.x},${m.y},${m.z}`);
}

// An L-shaped tunnel one block wide: north along x = 0, then east along z = 3.
const tunnel = [[0, 0], [0, 1], [0, 2], [0, 3], [1, 3], [2, 3], [3, 3]];
const openSquare = [];
for (let x = -2; x <= 2; x++) for (let z = -2; z <= 2; z++) openSquare.push([x, z]);

test('without the fix (flag off) the library plans the step past the inside corner', () => {
    uninstallDiagonalCornerFix();
    const movements = new pf.Movements(botInWorld(tunnel));
    movements.canDig = false;
    assert.ok(movesFrom(movements, 0, 2).includes('1,64,3'));
    assert.ok(movesFrom(new pf.Movements(botInWorld(openSquare, [[1, 1]])), 0, 0).includes('1,65,1'),
        'and the diagonal jump onto a raised block');
});

test('with the fix: no diagonal step past the inside corner of a 1-wide tunnel', () => {
    installDiagonalCornerFix();
    try {
        const movements = new pf.Movements(botInWorld(tunnel));
        movements.canDig = false;
        const moves = movesFrom(movements, 0, 2);
        assert.ok(!moves.includes('1,64,3'), 'no step past the corner');
        assert.ok(moves.includes('0,64,3') && moves.includes('0,64,1'), 'still walks along the tunnel');
        // Nor by digging the corner out: going round costs nothing.
        assert.ok(!movesFrom(new pf.Movements(botInWorld(tunnel)), 0, 2).includes('1,64,3'));
    } finally { uninstallDiagonalCornerFix(); }
});

test('with the fix: diagonal steps in open ground are untouched', () => {
    installDiagonalCornerFix();
    try {
        const moves = movesFrom(new pf.Movements(botInWorld(openSquare)), 0, 0);
        for (const corner of ['1,64,1', '1,64,-1', '-1,64,1', '-1,64,-1']) assert.ok(moves.includes(corner), corner);
    } finally { uninstallDiagonalCornerFix(); }
});

test('with the fix: a raised block is climbed straight on, not diagonally', () => {
    installDiagonalCornerFix();
    try {
        const moves = movesFrom(new pf.Movements(botInWorld(openSquare, [[1, 1], [0, -1]])), 0, 0);
        assert.ok(!moves.includes('1,65,1'), 'no diagonal jump onto the raised block');
        assert.ok(moves.includes('0,65,-1'), 'the straight jump up is still there');
    } finally { uninstallDiagonalCornerFix(); }
});

test('the fix gives the same moves as mindcraft-ce\'s patched library on a mixed field', () => {
    // Reference: the upstream patch, written out (return before the move when y === 1 or a side is not safe).
    function referenceDiagonal(movements, node, dir) {
        const blockC = movements.getBlock(node, dir.x, 0, dir.z);
        if (blockC.physical) return false;
        const sides = [movements.getBlock(node, 0, 1, dir.z), movements.getBlock(node, 0, 0, dir.z),
            movements.getBlock(node, dir.x, 1, 0), movements.getBlock(node, dir.x, 0, 0)];
        return sides.every(b => b.safe);
    }
    const open = [], raised = [];
    let seed = 7;
    const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
    for (let x = -4; x <= 4; x++) for (let z = -4; z <= 4; z++) {
        const r = rnd();
        if (r < 0.6) open.push([x, z]); else if (r < 0.75) raised.push([x, z]);
    }
    const world = botInWorld(open, raised);
    const dirs = [{ x: 1, z: 1 }, { x: 1, z: -1 }, { x: -1, z: 1 }, { x: -1, z: -1 }];
    let compared = 0;
    for (const [x, z] of open) {
        for (const dir of dirs) {
            uninstallDiagonalCornerFix();
            const before = []; new pf.Movements(world).getMoveDiagonal({ x, y: 64, z, remainingBlocks: 0 }, dir, before);
            installDiagonalCornerFix();
            const after = []; new pf.Movements(world).getMoveDiagonal({ x, y: 64, z, remainingBlocks: 0 }, dir, after);
            uninstallDiagonalCornerFix();
            const allowed = referenceDiagonal(new pf.Movements(world), { x, y: 64, z }, dir);
            assert.deepEqual(after.map(m => [m.x, m.y, m.z, m.cost]), allowed ? before.map(m => [m.x, m.y, m.z, m.cost]) : []);
            compared++;
        }
    }
    assert.ok(compared > 50);
});

test('install is idempotent and uninstall restores the library function', () => {
    const original = pf.Movements.prototype.getMoveDiagonal;
    assert.equal(diagonalCornerFixInstalled(), false);
    assert.equal(installDiagonalCornerFix(), true);
    const patched = pf.Movements.prototype.getMoveDiagonal;
    assert.notEqual(patched, original);
    assert.equal(installDiagonalCornerFix(), true);
    assert.equal(pf.Movements.prototype.getMoveDiagonal, patched, 'not wrapped twice');
    assert.equal(uninstallDiagonalCornerFix(), true);
    assert.equal(pf.Movements.prototype.getMoveDiagonal, original);
    assert.equal(uninstallDiagonalCornerFix(), false);
});

test('initBot installs the corner fix only when the gate is on', () => {
    const cases = [
        [{}, false],
        [{ extended_commands: false }, false],
        [{ extended_commands: true }, true],
        [{ extended_commands: true, upstream_fixes: false }, false],
        [{ extended_commands: false, upstream_fixes: true }, true],
    ];
    for (const [extra, expected] of cases) {
        uninstallDiagonalCornerFix();
        useSettings(extra);
        const bot = initBot('GateCheck');
        bot.on('error', () => {});
        bot.end();
        assert.equal(diagonalCornerFixInstalled(), expected, JSON.stringify(extra));
    }
    uninstallDiagonalCornerFix();
    assert.equal(applyUpstreamBotFixes({}, { extended_commands: false }), false);
    assert.equal(diagonalCornerFixInstalled(), false);
});
