// Child: SES compartment runs agent code; a host-side setTimeout plays the role of code_timeout_mins;
// a 1 s heartbeat goes to the parent over IPC (what a watchdog would watch).
import 'ses';
const { lockdown, makeCompartment } = await import('../src/agent/library/lockdown.js');
lockdown();
const mode = process.argv[2];
const hb = setInterval(() => process.send?.({ hb: Date.now() }), 1000);
const timer = setTimeout(() => { process.send?.({ timeoutFired: true }); }, 2000); // "code_timeout" of 2 s
const c = makeCompartment({});
const code = { loop: `(async () => { while (true) {} })`,
               alloc: `(async () => { const a = []; while (true) a.push(new Array(1e5).fill(1)); })`,
               ok: `(async () => 'done')` }[mode];
process.send?.({ start: Date.now(), mode });
const r = await c.evaluate(code)();
process.send?.({ finished: r });
clearInterval(hb); clearTimeout(timer);
