import { spawnSync } from 'child_process';
const r = spawnSync(process.execPath, ['-e', 'console.log("child permission model:", !!process.permission, "execArgv:", JSON.stringify(process.execArgv)); try { require("fs").writeFileSync("<SCRATCH>/opt/experiment-design/code/sandbox_tests/child_escape.txt","x"); console.log("child write outside: ALLOWED") } catch (e) { console.log("child write outside:", e.code) }'], { encoding: 'utf8' });
console.log(r.stdout.trim(), r.stderr.trim().slice(0, 200));
