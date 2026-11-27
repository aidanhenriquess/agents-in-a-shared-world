// With a root-only Proxy that hides bot._*, can code get back to the REAL bot object (and so to bot._client)?
// Search from the bot's non-underscore properties, skills and world; report paths that reach the real bot again.
const settingsMod = await import('../src/agent/settings.js');
settingsMod.setSettings({ minecraft_version: '1.21.11', host: '127.0.0.1', port: Number(process.env.BOT_PORT || 1), auth: 'offline' });
const { initBot } = await import('../src/utils/mcdata.js');
const skills = await import('../src/agent/library/skills.js'); const world = await import('../src/agent/library/world.js');
const bot = initBot('sbx_probe3'); bot.on('error', () => {}); bot._client.on('error', () => {});
if (process.env.BOT_PORT) await new Promise(r => bot.once('spawn', r)); else await new Promise(r => setTimeout(r, 300));
const seen = new WeakSet([bot]); const paths = [];
let q = [[skills, 'skills'], [world, 'world']];
for (const k of Reflect.ownKeys(bot)) { if (typeof k === 'string' && k.startsWith('_')) continue; const d = Object.getOwnPropertyDescriptor(bot, k); if (d && 'value' in d) q.push([d.value, 'bot.' + String(k)]); }
q.push([Object.getPrototypeOf(bot), 'bot.__proto__']);
let v = 0;
while (q.length && v < 400000 && paths.length < 8) { const nx = [];
  for (const [o, p] of q) { if (o === bot) { paths.push(p); continue; }
    if (o === null || (typeof o !== 'object' && typeof o !== 'function') || seen.has(o)) continue; seen.add(o); v++;
    let ks = []; try { ks = Reflect.ownKeys(o); } catch {}
    for (const k of ks) { let d; try { d = Object.getOwnPropertyDescriptor(o, k); } catch { continue; } if (!d || !('value' in d)) continue; nx.push([d.value, p + '.' + String(k)]); }
    try { const pr = Object.getPrototypeOf(o); if (pr) nx.push([pr, p + '.__proto__']); } catch {} }
  q = nx; }
console.log(`visited ${v}; paths back to the real bot (first ${paths.length}):`); for (const p of paths) console.log('  ' + p.slice(0, 140));
bot._client.end?.(); setTimeout(() => process.exit(0), 100);
