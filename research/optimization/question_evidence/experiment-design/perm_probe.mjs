// Runs under node --permission. Checks what the Node 22 permission model blocks for a whole agent process.
import fs from 'fs'; import cp from 'child_process'; import net from 'net'; import { Worker } from 'worker_threads';
const out = (k, f) => { try { const r = f(); console.log(`  ${k.padEnd(58)} ALLOWED ${r ?? ''}`); } catch (e) { console.log(`  ${k.padEnd(58)} DENIED  ${e.code || ''} ${String(e.message).split('\n')[0].slice(0, 80)}`); } };
console.log('process.permission present:', !!process.permission, process.permission ? 'fs.write(allowed_out)=' + process.permission.has('fs.write', new URL('./allowed_out/', import.meta.url).pathname) : '');
out('write file inside --allow-fs-write dir', () => { fs.writeFileSync(new URL('./allowed_out/x.txt', import.meta.url), 'ok'); return 'ok'; });
out('write file outside it (sandbox_tests/escape.txt)', () => { fs.writeFileSync(new URL('./escape.txt', import.meta.url), 'x'); });
out('read ~/.ssh (outside --allow-fs-read)', () => fs.readdirSync(process.env.HOME + '/.ssh').length);
out('read /etc/hosts', () => fs.readFileSync('/etc/hosts', 'utf8').length);
out('child_process.execSync("id")', () => String(cp.execSync('id')).slice(0, 30));
out('new Worker', () => { const w = new Worker('1', { eval: true }); w.terminate(); return 'worker'; });
out('process.binding("fs") (legacy internal)', () => typeof process.binding('fs'));
await new Promise(res => { const s = net.createServer(c => c.end('pong')).listen(0, '127.0.0.1', () => {
  const c = net.connect(s.address().port, '127.0.0.1'); c.on('data', d => { console.log(`  ${'net.connect to 127.0.0.1 (network)'.padEnd(58)} ALLOWED got ${d}`); c.destroy(); s.close(); res(); });
  c.on('error', e => { console.log('  net DENIED', e.code); s.close(); res(); }); }); });
// load the real agent stack (mineflayer + plugins + skills) to see that module loading works under the flags
const t = Date.now();
await import('../src/utils/mcdata.js'); await import('../src/agent/library/skills.js'); await import('../src/agent/library/lockdown.js');
console.log(`  ${'import mineflayer stack + skills + SES'.padEnd(58)} ALLOWED (${Date.now() - t} ms)`);
