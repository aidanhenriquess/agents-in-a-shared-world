// If the bot handed to agent code hid underscore-prefixed properties (a simple Proxy membrane at the root only),
// would net.Socket still be reachable through other paths? Graph search that skips '_'-prefixed edges at every
// object that is the bot itself (any path that leads back to the real bot is also cut there).
import net from 'net';
const settingsMod = await import('../src/agent/settings.js');
settingsMod.setSettings({ minecraft_version: '1.21.11', host: '127.0.0.1', port: Number(process.env.BOT_PORT || 1), auth: 'offline' });
const { initBot } = await import('../src/utils/mcdata.js');
const skills = await import('../src/agent/library/skills.js'); const world = await import('../src/agent/library/world.js');
const bot = initBot('sbx_probe2'); bot.on('error', () => {}); bot._client.on('error', () => {});
if (process.env.BOT_PORT) await new Promise(r => bot.once('spawn', r)); else await new Promise(r => setTimeout(r, 300));
const sock = bot._client.socket;
const targets = new Map([[net.Socket, 'net.Socket class'], [sock, 'the bot TCP socket'], [bot._client, 'bot._client (raw packets)']]);
const seen = new WeakSet(); let q = [[bot, 'bot'], [skills, 'skills'], [world, 'world']]; const found = new Map(); let v = 0;
while (q.length && v < 400000) { const nx = [];
  for (const [o, p] of q) { if (o === null || (typeof o !== 'object' && typeof o !== 'function') || seen.has(o)) continue; seen.add(o); v++;
    if (targets.has(o) && !found.has(targets.get(o))) found.set(targets.get(o), p);
    let ks = []; try { ks = Reflect.ownKeys(o); } catch {}
    for (const k of ks) { if (o === bot && typeof k === 'string' && k.startsWith('_')) continue;
      let d; try { d = Object.getOwnPropertyDescriptor(o, k); } catch { continue; } if (!d || !('value' in d)) continue;
      nx.push([d.value, p + (typeof k === 'symbol' ? `[sym]` : '.' + k)]); }
    try { const pr = Object.getPrototypeOf(o); if (pr) nx.push([pr, p + '.__proto__']); } catch {} }
  q = nx; }
console.log(`visited ${v} objects (spawned bot: ${!!process.env.BOT_PORT})`);
for (const [k, p] of found) console.log(`  still reachable: ${k.padEnd(28)} via ${p.slice(0, 150)}`);
for (const k of targets.values()) if (!found.has(k)) console.log(`  not reachable:   ${k}`);
bot._client.end?.(); setTimeout(() => process.exit(0), 100);
