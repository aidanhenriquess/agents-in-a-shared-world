// CPU time (user+sys, this process only) for a typical agent-side workload: load the stack, lockdown, evaluate
// and run compartment code 200 times, write a small file 200 times. Prints ms of CPU.
import fs from 'fs';
const settingsMod = await import('../src/agent/settings.js');
settingsMod.setSettings({ minecraft_version: '1.21.11', host: '127.0.0.1', port: 1, auth: 'offline' });
await import('../src/utils/mcdata.js'); const skills = await import('../src/agent/library/skills.js');
const u0 = process.cpuUsage(); const { lockdown, makeCompartment } = await import('../src/agent/library/lockdown.js'); lockdown();
const c = makeCompartment({ log: skills.log });
for (let i = 0; i < 200; i++) await c.evaluate(`(async () => { let s = 0; for (let j = 0; j < 20000; j++) s += j; return s; })`)();
for (let i = 0; i < 200; i++) fs.writeFileSync(new URL('./sbx_allowed/f.json', import.meta.url), JSON.stringify({ i, pad: 'x'.repeat(4000) }));
const u = process.cpuUsage(u0); const a = process.cpuUsage(); console.log(((a.user + a.system) / 1000).toFixed(0), ((u.user + u.system) / 1000).toFixed(0));
