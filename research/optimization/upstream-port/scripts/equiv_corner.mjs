// Compares getNeighbors of (a) REPO's pathfinder + the runtime corner fix and (b) a copy of the pathfinder
// patched with mindcraft-ce's a8f8254 hunks, over random worlds with mixed blocks. Usage: node equiv_corner.mjs <mindcraft dir> <pf_ce dir>
import { createRequire } from 'module';
import path from 'path';
import { pathToFileURL } from 'url';
const [MC, PFCE] = process.argv.slice(2);
const require = createRequire(path.join(MC, 'package.json'));
const pf = require('mineflayer-pathfinder');
const MovementsCE = require(path.join(PFCE, 'lib', 'movements.js'));
const { installDiagonalCornerFix } = await import(pathToFileURL(path.join(MC, 'src/utils/upstream_fixes.js')).href);
const minecraftData = require('minecraft-data');
const Block = require('prismarine-block')('1.21.11');
const registry = minecraftData('1.21.11');
installDiagonalCornerFix(pf.Movements);
const palette = ['air','air','air','air','stone','stone','water','oak_fence','oak_slab','white_carpet','dirt','glass','oak_leaves','lava','ladder','cobweb','oak_door'];
let seed = 12345; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
let nodes = 0, diffs = 0, moves = 0;
for (let w = 0; w < 300; w++) {
  const cells = new Map();
  const blockAt = (pos) => {
    const p = pos.floored(); const k = `${p.x},${p.y},${p.z}`;
    if (!cells.has(k)) { const name = p.y < 63 ? 'stone' : p.y > 67 ? 'air' : palette[Math.floor(rnd() * palette.length)]; const b = Block.fromStateId(registry.blocksByName[name].defaultState, 0); b.position = p; cells.set(k, b); }
    return cells.get(k);
  };
  const bot = { registry, version: '1.21.11', game: { minY: -64 }, entity: { effects: {} }, pathfinder: { bestHarvestTool: () => null }, inventory: { items: () => [], slots: [] }, entities: {}, blockAt };
  for (let i = 0; i < 40; i++) {
    const node = { x: Math.floor(rnd() * 10) - 5, y: 64 + Math.floor(rnd() * 3) - 1, z: Math.floor(rnd() * 10) - 5, remainingBlocks: Math.floor(rnd() * 3) };
    const a = new pf.Movements(bot), b = new MovementsCE(bot);
    for (const m of [a, b]) { m.canDig = rnd() < 0.5; }
    b.canDig = a.canDig;
    const na = a.getNeighbors(node).map(m => `${m.x},${m.y},${m.z},${m.cost.toFixed(6)},${m.toBreak.length},${m.toPlace.length}`).sort();
    const nb = b.getNeighbors(node).map(m => `${m.x},${m.y},${m.z},${m.cost.toFixed(6)},${m.toBreak.length},${m.toPlace.length}`).sort();
    nodes++; moves += na.length;
    if (JSON.stringify(na) !== JSON.stringify(nb)) { diffs++; if (diffs < 4) console.log('DIFF', node, na, nb); }
  }
}
console.log(JSON.stringify({ nodes, moves, diffs }));
