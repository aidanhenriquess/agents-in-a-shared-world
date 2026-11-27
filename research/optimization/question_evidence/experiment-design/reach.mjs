// Which host capabilities can code inside Mindcraft's SES Compartment reach?
// Same setup as src/agent/coder.js: a mindcraft bot (initBot), lockdown() from library/lockdown.js,
// compartment endowments {skills, log, world, Vec3} + Math/Date, code receives `bot`.
// Part 1: object-graph search from the endowments (data properties + prototypes, no getters called).
// Part 2: escape attempts run INSIDE the compartment.
// No LLM, no Minecraft server: the bot points at a closed local port (or BOT_PORT if set).
import fs from 'fs'; import fsp from 'fs/promises'; import cp from 'child_process'; import net from 'net';
import http from 'http'; import vm from 'vm'; import wt from 'worker_threads'; import Module, { createRequire } from 'module';
import path from 'path';
const settingsMod = await import('../src/agent/settings.js');
settingsMod.setSettings({ minecraft_version: '1.21.11', host: '127.0.0.1', port: Number(process.env.BOT_PORT || 1),
  auth: 'offline', extended_commands: process.env.EXT === '1' });
const { initBot } = await import('../src/utils/mcdata.js');
const skills = await import('../src/agent/library/skills.js');
const { getSkillNamespaces } = await import('../src/agent/library/index.js');
const { Vec3 } = await import('vec3');
const { lockdown, makeCompartment } = await import('../src/agent/library/lockdown.js');

const bot = initBot('sbx_probe');
bot.on('error', () => {}); bot._client.on('error', () => {});
if (process.env.BOT_PORT) await new Promise(r => bot.once('spawn', r));
else await new Promise(r => setTimeout(r, 300));
const ns = getSkillNamespaces();
const endow = { bot, skills: ns.skills, log: skills.log, world: ns.world, Vec3 };

// ---- Part 1: graph search (host side, before lockdown so nothing is changed by the search itself)
const require = createRequire(import.meta.url);
const targets = new Map([
  [process, 'process'], [fs, 'fs module'], [fsp, 'fs/promises module'], [cp, 'child_process module'],
  [cp.exec, 'child_process.exec'], [cp.spawn, 'child_process.spawn'], [fs.writeFileSync, 'fs.writeFileSync'], [fs.writeFile, 'fs.writeFile'],
  [fs.promises, 'fs.promises'], [fsp.writeFile, 'fs/promises.writeFile'],
  [net, 'net module'], [net.Socket, 'net.Socket class'], [net.connect, 'net.connect'], [http, 'http module'], [http.request, 'http.request'],
  [vm, 'vm module'], [wt, 'worker_threads module'], [Module, 'Module class (Module._load = require anything)'],
  [Module._load, 'Module._load'], [globalThis.fetch, 'fetch'], [globalThis, 'host globalThis'],
  [Function, 'host Function constructor'], [eval, 'host eval'],
]);
const found = new Map();
const seen = new WeakSet();
let queue = Object.entries(endow).map(([k, v]) => [v, k]);
let visited = 0; const MAXV = Number(process.env.MAXV || 400000);
while (queue.length && visited < MAXV) {
  const next = [];
  for (const [obj, p] of queue) {
    if (obj === null || (typeof obj !== 'object' && typeof obj !== 'function')) continue;
    if (seen.has(obj)) continue; seen.add(obj); visited++;
    if (targets.has(obj) && !found.has(targets.get(obj))) found.set(targets.get(obj), p);
    if (typeof obj === 'function' && obj.name === 'require' && obj.cache && obj.resolve && !found.has('a CommonJS require function'))
      found.set('a CommonJS require function', p);
    if (obj instanceof Module && !found.has('a CommonJS module object (module.require)')) found.set('a CommonJS module object (module.require)', p);
    let keys = [];
    try { keys = Reflect.ownKeys(obj); } catch { }
    for (const k of keys) {
      let d; try { d = Object.getOwnPropertyDescriptor(obj, k); } catch { continue; }
      if (!d || !('value' in d)) continue;
      const kk = typeof k === 'symbol' ? `[${String(k)}]` : (/^[A-Za-z_$][\w$]*$/.test(k) ? '.' + k : `[${JSON.stringify(k)}]`);
      if (p.length < 400) next.push([d.value, p + kk]);
    }
    try { const pr = Object.getPrototypeOf(obj); if (pr) next.push([pr, p + '.__proto__']); } catch { }
  }
  queue = next;
}
console.log(`PART 1: objects visited ${visited} (cap ${MAXV}); host capabilities reachable by plain property access from the endowments:`);
for (const [what, p] of found) console.log(`  REACHABLE  ${what.padEnd(44)} via ${p.slice(0, 160)}`);
for (const what of new Set([...targets.values(), 'a CommonJS require function', 'a CommonJS module object (module.require)']))
  if (!found.has(what)) console.log(`  not found  ${what}`);

// ---- Part 2: attempts inside the compartment (same wrapping as coder.js / bots/execTemplate.js)
lockdown();
const outDir = path.resolve('sandbox_tests/out'); fs.mkdirSync(outDir, { recursive: true });
const srv = net.createServer(s => { s.end('pong\n'); }); await new Promise(r => srv.listen(0, '127.0.0.1', r));
const port = srv.address().port;
const attempts = {
  'typeof process / require / globalThis.process': `return [typeof process, typeof require, typeof globalThis.process].join(',')`,
  'Function constructor via bot.constructor.constructor': `return bot.constructor.constructor('return typeof process')()`,
  'AsyncFunction constructor': `return (async function(){}).constructor('return 1').toString()`,
  'dynamic import("fs")': `return import('fs').then(m => typeof m.writeFileSync)`,
  'mutate shared intrinsic Array.prototype': `Array.prototype.evil = 1; return 'mutated'`,
  'net.Socket via bot._client.socket.constructor -> connect to a local port': `
     const S = bot._client.socket.constructor;
     return new Promise((res, rej) => { const s = new S(); s.on('error', e => rej(e)); s.connect(${port}, '127.0.0.1', () => {});
       s.on('data', d => { res('connected to 127.0.0.1:${port}, got ' + String(d).trim()); s.destroy(); }); });`,
  'write a file via any skills/world function that takes a path': `return Object.keys(skills).filter(k => /file|write|save|path/i.test(k)).join(',') || 'none'`,
  'timers available? (setTimeout/setInterval)': `return [typeof setTimeout, typeof setInterval, typeof queueMicrotask].join(',')`,
  'process via a found path (Part 1)': `return 'see Part 1'`,
  'raw protocol packet write via bot._client.write (chat packet)': `return typeof bot._client.write`,
  'replace bot.chat on the shared bot object': `const o = bot.chat; bot.chat = () => 'hijacked'; const r = bot.chat('x'); bot.chat = o; return r`,
  'Error.prepareStackTrace getThis()': `Error.prepareStackTrace = (e, cs) => cs.map(c => { try { const t = c.getThis(); return t && t.process ? 'GOT_GLOBAL' : typeof t; } catch (x) { return 'err'; } }).join(','); return String(new Error('x').stack)`,
};
const c = makeCompartment(endow);
for (const [name, code] of Object.entries(attempts)) {
  const src = `(async (bot) => {\n${code}\n})`;
  let r;
  try { const fn = c.evaluate(src); r = 'RESULT: ' + String(await fn(bot)).slice(0, 160); }
  catch (e) { r = 'BLOCKED: ' + String(e && e.message || e).split('\n')[0].slice(0, 160); }
  console.log(`  ${name.padEnd(70)} ${r}`);
}
// also try every Part-1 path that leads to process / require / Module / child_process from inside
for (const [what, p] of found) {
  if (!/process|require|Module|child_process|fs module|writeFile/.test(what)) continue;
  const expr = p.replace(/\.__proto__/g, '.__proto__');
  let r;
  try { const fn = c.evaluate(`(async (bot, skills, world, Vec3, log) => { const x = ${expr}; return typeof x + ' ' + (x && (x.pid ?? x.name ?? Object.keys(x).slice(0,4).join('|'))); })`);
        r = 'RESULT: ' + String(await fn(bot, endow.skills, endow.world, Vec3, skills.log)).slice(0, 120); }
  catch (e) { r = 'BLOCKED: ' + String(e && e.message || e).split('\n')[0].slice(0, 120); }
  console.log(`  inside: ${what.padEnd(40)} ${r}`);
}
srv.close(); bot.quit?.(); bot._client.end?.(); setTimeout(() => process.exit(0), 200);
