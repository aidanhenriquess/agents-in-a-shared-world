// usage: node import_probe.mjs <treeRoot> <outJson>
// Imports the agent's module graph (src/agent/agent.js, as init_agent.js does) with the bench settings, and records:
// which heavy packages were loaded (resolve hook), globalThis names, a few intrinsics that libraries sometimes patch,
// memory after import, and the provider map. No network, no Minecraft, no LLM.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url'; import { register } from 'node:module';
const [root, outFile] = process.argv.slice(2);
const logFile = outFile + '.resolved.txt';
fs.writeFileSync(logFile, '');
register('data:text/javascript,' + encodeURIComponent(`
import fs from 'node:fs';
const LOG = ${JSON.stringify(logFile)};
export async function resolve(spec, ctx, next) { const r = await next(spec, ctx); fs.appendFileSync(LOG, r.url + '\\n'); return r; }
`));
globalThis.fetch = async (u) => { throw new Error('network blocked: ' + u); };
const u = p => pathToFileURL(path.join(root, p)).href;
const g0 = new Set(Object.getOwnPropertyNames(globalThis));
const protoNames = () => Object.fromEntries([['Object', Object.prototype], ['Array', Array.prototype], ['Function', Function.prototype],
  ['String', String.prototype], ['Promise', Promise.prototype], ['Error', Error.prototype], ['Number', Number.prototype], ['Map', Map.prototype]]
  .map(([n, p]) => [n, Object.getOwnPropertyNames(p).sort()]));
const p0 = protoNames();
const m0 = process.memoryUsage(); const c0 = process.cpuUsage();
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...rootSettings, minecraft_version: '1.21.11', host: 'localhost', port: 25565, auth: 'offline', base_profile: 'assistant',
  load_memory: false, init_message: '', only_chat_with: [], allow_insecure_coding: false, allow_vision: false, speak: false,
  render_bot_view: false, auto_open_ui: false, log_all_prompts: false, extended_commands: process.env.EXT === 'true' });
const t0 = Date.now();
await import(u('src/agent/agent.js'));
const importMs = Date.now() - t0;
const cpu = process.cpuUsage(c0);
if (global.gc) global.gc();
const m1 = process.memoryUsage();
const resolved = fs.readFileSync(logFile, 'utf8').split('\n').filter(Boolean);
const pkg = (name) => resolved.some(r => r.includes('/node_modules/' + name + '/'));
const out = {
  heavy_packages_loaded: Object.fromEntries(['@mistralai/mistralai', 'eslint', 'three', 'prismarine-viewer', 'node-canvas-webgl', 'openai', '@anthropic-ai/sdk', 'mineflayer', 'ses']
    .map(n => [n, pkg(n)])),
  camera_js_loaded: resolved.some(r => r.endsWith('/src/agent/vision/camera.js')),
  modules_resolved: resolved.length,
  globals_added: Object.getOwnPropertyNames(globalThis).filter(n => !g0.has(n)).sort(),
  proto_changes: Object.fromEntries(Object.entries(protoNames()).map(([k, v]) => [k, v.filter(x => !p0[k].includes(x))]).filter(([, v]) => v.length)),
  error_stackTraceLimit: Error.stackTraceLimit, error_prepareStackTrace: typeof Error.prepareStackTrace,
  mem_mb: { rss: +((m1.rss - m0.rss) / 1048576).toFixed(1), heapUsed: +((m1.heapUsed - m0.heapUsed) / 1048576).toFixed(1), rss_total: +(m1.rss / 1048576).toFixed(1) },
  cpu_ms: Math.round((cpu.user + cpu.system) / 1000), import_ms: importMs,
};
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(JSON.stringify(out));
process.exit(0);
