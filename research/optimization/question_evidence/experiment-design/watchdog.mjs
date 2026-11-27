// Parent watchdog: kill the child when no heartbeat for HB_LIMIT ms. Reports what happened and the child's CPU time.
import { fork } from 'child_process';
const HB_LIMIT = 5000;
for (const [mode, extra] of [['ok', []], ['loop', []], ['alloc', ['--max-old-space-size=256']]]) {
  const t0 = Date.now(); let last = Date.now(); const events = [];
  const ch = fork(new URL('./loop_child.mjs', import.meta.url), [mode], { execArgv: extra, stdio: ['ignore', 'ignore', 'pipe', 'ipc'] });
  let stderr = ''; ch.stderr.on('data', d => stderr += d);
  ch.on('message', m => { if (m.hb) last = Date.now(); else events.push(Object.keys(m)[0]); });
  const wd = setInterval(() => { if (Date.now() - last > HB_LIMIT) { events.push('WATCHDOG_KILL'); ch.kill('SIGKILL'); } }, 250);
  const [code, sig] = await new Promise(r => ch.on('exit', (c, s) => r([c, s])));
  clearInterval(wd);
  const oom = /heap out of memory|Allocation failed/i.test(stderr);
  console.log(`${mode.padEnd(6)} ${extra.join(' ').padEnd(26)} exit=${code} signal=${sig} after ${((Date.now()-t0)/1000).toFixed(1)} s; events: ${events.join(', ')}${oom ? '; stderr: JS heap out of memory' : ''}`);
}
