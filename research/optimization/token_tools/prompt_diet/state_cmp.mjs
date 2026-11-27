// usage: node state_cmp.mjs <repoRoot> <true|false>  -> prints JSON of !stats/!nearbyBlocks/!inventory/!entities output for a fake bot
import path from 'path'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, ext] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const settings = (await import(u('src/agent/settings.js'))).default;
Object.assign(settings, { minecraft_version: '1.21.11', host: '127.0.0.1', port: 1, auth: 'offline', extended_commands: ext === 'true' });
const mcdata = await import(u('src/utils/mcdata.js'));
console.error = () => {};
const ob = mcdata.initBot('state_cmp'); ob.on('error', () => {}); ob.emit('login');
const cmd = await import(u('src/agent/commands/index.js'));
const Vec3 = (await import(pathToFileURL(path.join(root, 'node_modules/vec3/index.js')).href)).default;
const blocks = { '0,63,0': 'grass_block', '1,63,0': 'water', '0,64,0': 'short_grass', '0,70,0': 'oak_leaves' };
const nameAt = (p) => blocks[`${Math.floor(p.x)},${Math.floor(p.y)},${Math.floor(p.z)}`] ?? 'air';
const bot = { username: 'a1', entity: { position: new Vec3(0.5, 64, 0.5) }, game: { gameMode: 'survival' }, health: 19.6, food: 7,
  rainState: 1, thunderState: 0, time: { timeOfDay: 13000 }, entities: {}, players: {}, world: { getBiome: () => 3 },
  blockAt: (p) => ({ name: nameAt(p), metadata: nameAt(p) === 'water' ? 3 : 0, position: p }),
  findBlocks: () => [new Vec3(0, 63, 0), new Vec3(1, 63, 0), new Vec3(0, 64, 0)],
  inventory: { slots: [], items: () => [] },
  modes: { getMiniDocs: () => 'Agent Modes:\n- self_preservation(ON)\n- unstuck(ON)\n- cowardice(OFF)\n- cheat(OFF)' } };
const agent = { name: 'a1', bot, actions: { currentActionLabel: 'action:collectBlocks' }, isIdle: () => false };
const out = {};
for (const n of ['!stats', '!nearbyBlocks']) out[n] = await cmd.getCommand(n).perform(agent);
console.log(JSON.stringify(out));
process.exit(0);
