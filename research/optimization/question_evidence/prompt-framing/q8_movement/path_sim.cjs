// Simulates Mindcraft goToGoal's decision exactly: try non-destructive Movements for one compute() tick
// (bot.pathfinder.getPathTo = one AStar.compute() call, tickTimeout ms); use it only if status === 'success',
// otherwise use default Movements. Compares the resulting path with plain default Movements (= !travelTo defaults).
const path = require('path');
const NM = process.argv[2];
const req = m => require(path.join(NM, m));
const Vec3 = req('vec3');
const registry = req('prismarine-registry')('1.21.11');
const Block = req('prismarine-block')(registry);
const Movements = req('mineflayer-pathfinder/lib/movements');
const AStar = req('mineflayer-pathfinder/lib/astar');
const Move = req('mineflayer-pathfinder/lib/move');
const goals = req('mineflayer-pathfinder/lib/goals');
const { performance } = require('perf_hooks');
function makeWorld(extra) {
  const map = new Map(extra);
  return (pos) => {
    const k = `${pos.x},${pos.y},${pos.z}`;
    const name = map.has(k) ? map.get(k) : pos.y === -1 ? 'grass_block' : pos.y < -1 ? 'stone' : 'air';
    const b = Block.fromStateId(registry.blocksByName[name].defaultState, 0);
    b.position = new Vec3(pos.x, pos.y, pos.z); return b;
  };
}
function makeBot(blockAt) {
  return { registry, blockAt: (p) => blockAt(p.floored ? p.floored() : p), inventory: { items: () => [] }, entities: {},
    entity: { position: new Vec3(0.5, 0, 0.5), effects: {} }, pathfinder: { bestHarvestTool: () => null }, game: { minY: -64 } };
}
function nonDestructive(bot) {
  const m = new Movements(bot);
  for (const n of ['glass', 'glass_pane']) m.blocksCantBreak.add(registry.blocksByName[n].id);
  m.placeCost = 2; m.digCost = 10; return m;
}
function full(bot, movements, goal) {
  const astar = new AStar(new Move(0, 0, 0, movements.countScaffoldingItems(), 0), movements, goal, 30000, 1e9, -1);
  const r = astar.compute();
  const names = []; let broken = 0;
  for (const m of r.path) for (const p of (m.toBreak || [])) { broken++; names.push(bot.blockAt(p).name); }
  return { steps: r.path.length, broken, names: [...new Set(names)].join(',') };
}
function firstTick(movements, goal, tick) {
  const t0 = performance.now();
  const astar = new AStar(new Move(0, 0, 0, movements.countScaffoldingItems(), 0), movements, goal, 1000, tick, -1);
  const r = astar.compute();
  return { status: r.status, ms: performance.now() - t0 };
}
const goal = new goals.GoalBlock(0, 0, 10);
const out = [];
for (const material of ['dirt', 'glass', 'oak_planks', 'stone']) {
  for (const gap of [3, 8, 12, 15, 20, 30, null]) {
    const extra = [];
    for (let x = -60; x <= 60; x++) if (x !== gap) for (let y = 0; y < 3; y++) extra.push([`${x},${y},5`, material]);
    const bot = makeBot(makeWorld(extra));
    const off = full(bot, new Movements(bot), goal);
    const nd = full(bot, nonDestructive(bot), goal);
    const row = { material, gap: gap ?? 'none', off, nd };
    for (const tick of [40, 10]) {
      const t = firstTick(nonDestructive(bot), goal, tick);
      const t2 = firstTick(new Movements(bot), goal, tick);
      row['on_' + tick] = t.status === 'success' ? { ...nd, used: 'non-destructive' } : { ...off, used: 'default (fallback)' };
      row['check_ms_' + tick] = +(t.ms + (t.status === 'success' ? 0 : t2.ms)).toFixed(1);
    }
    out.push(row);
  }
}
console.log('| wall (3 high, 121 wide) | opening offset | OFF (default): steps / broken | ON @40ms tick: path used, steps / broken | ON @10ms tick (CPU contention): path used, steps / broken | check CPU ms @40 |');
console.log('|---|---|---|---|---|---|');
for (const r of out) console.log(`| ${r.material} | ${r.gap} | ${r.off.steps} / ${r.off.broken}${r.off.names ? ' ' + r.off.names : ''} | ${r.on_40.used}, ${r.on_40.steps} / ${r.on_40.broken}${r.on_40.names ? ' ' + r.on_40.names : ''} | ${r.on_10.used}, ${r.on_10.steps} / ${r.on_10.broken} | ${r.check_ms_40} |`);
