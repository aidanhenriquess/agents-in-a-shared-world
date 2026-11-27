#!/usr/bin/env node
// Closed-loop load test: N simulated Mindcraft agents (one process each) built from a given repo root, talking to an
// OpenAI-compatible server (LM Studio overnight, the mock server for validation). No Minecraft server needed.
//
//   node sim_agents.mjs --repo <repoRoot> --extended true|false --profiles <dir with agent_XX.json>
//        --agents 10 --minutes 30 --url http://127.0.0.1:1234/v1 --model bench-qwen36 --out <dir>
//        [--warmup-min 5] [--action-s 8] [--behavior-prob 0.3] [--loop-end-prob 0.28] [--peers auto|false] [--seed 1]
//        [--settings-json '{"max_messages":15}']
//
// Writes <out>/run_meta.json, <out>/bench/<agent>.jsonl (the repo's own llm_call logging, BENCH_LOG_DIR),
// <out>/decisions/<agent>.jsonl (decision + embedding timings), then runs summarize_sim.py on <out>.
import { spawn, spawnSync } from 'child_process';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
function parseArgs(argv) {
    const out = {};
    for (let i = 0; i < argv.length; i++) {
        if (!argv[i].startsWith('--')) continue;
        const k = argv[i].slice(2);
        out[k] = (i + 1 < argv.length && !argv[i + 1].startsWith('--')) ? argv[++i] : 'true';
    }
    return out;
}
const a = parseArgs(process.argv.slice(2));
for (const k of ['repo', 'profiles', 'out']) if (!a[k]) { console.error(`missing --${k}`); process.exit(2); }
const N = Number(a.agents ?? 1);
const MIN = Number(a.minutes ?? 10);
const OUT = path.resolve(a.out);
const repo = path.resolve(a.repo);
fs.mkdirSync(path.join(OUT, 'cwd'), { recursive: true });
fs.mkdirSync(path.join(OUT, 'bench'), { recursive: true });

const profiles = fs.readdirSync(a.profiles).filter(f => /^agent_\d+\.json$/.test(f)).sort();
if (profiles.length < N) { console.error(`need ${N} agent_XX.json profiles in ${a.profiles}, found ${profiles.length}`); process.exit(2); }
const names = profiles.slice(0, N).map(f => f.replace('.json', ''));
const meta = {
    t_start: Date.now() / 1000, args: a, repo, agents: names,
    warmup_s: Number(a['warmup-min'] ?? Math.min(5, MIN / 3)) * 60, minutes: MIN,
};
fs.writeFileSync(path.join(OUT, 'run_meta.json'), JSON.stringify(meta, null, 2));
console.log(`sim: ${N} agents from ${repo} (extended=${a.extended ?? 'false'}) -> ${a.url ?? '(profile url)'} for ${MIN} min; out ${OUT}`);

const children = [];
for (let i = 0; i < N; i++) {
    const args = [path.join(HERE, 'sim_agent_child.mjs'), '--repo', repo, '--name', names[i],
        '--profile', path.join(a.profiles, profiles[i]), '--out', OUT, '--extended', a.extended ?? 'false',
        '--others', names.join(','), '--seed', String(Number(a.seed ?? 1) * 100 + i)];
    for (const k of ['url', 'embed-url', 'model', 'embed-model', 'action-s', 'behavior-prob', 'loop-end-prob', 'peers', 'goal', 'settings-json'])
        if (a[k] !== undefined) args.push('--' + k, a[k]);
    const env = {
        ...process.env, BENCH_LOG_DIR: path.join(OUT, 'bench'),
        BENCH_CONTEXT_TOKENS: a['context-tokens'] ?? '16384', BENCH_CHARS_PER_TOKEN_FLOOR: '3',
    };
    await new Promise(r => setTimeout(r, Math.random() * 2000));   // de-synchronized starts
    const c = spawn(process.execPath, args, { cwd: path.join(OUT, 'cwd'), env, stdio: ['ignore', 'pipe', 'pipe'] });
    const lf = fs.createWriteStream(path.join(OUT, `${names[i]}.console.log`));
    c.stdout.pipe(lf); c.stderr.pipe(lf);
    c.on('exit', code => { if (code && code !== 0) console.log(`${names[i]} exited with code ${code} (see ${names[i]}.console.log)`); });
    children.push(c);
}
const endAt = meta.t_start * 1000 + MIN * 60000;
const timer = setInterval(() => {
    const left = Math.max(0, Math.round((endAt - Date.now()) / 1000));
    process.stdout.write(`\r  ${left}s left   `);
}, 5000);
await new Promise(r => setTimeout(r, Math.max(0, endAt - Date.now())));
clearInterval(timer);
for (const c of children) try { c.kill('SIGTERM'); } catch { }
await new Promise(r => setTimeout(r, 1500));
meta.t_end = Date.now() / 1000;
fs.writeFileSync(path.join(OUT, 'run_meta.json'), JSON.stringify(meta, null, 2));
console.log('\ndone.');
const py = spawnSync('python3', [path.join(HERE, 'summarize_sim.py'), OUT], { stdio: 'inherit' });
if (py.error) console.log('python3 not found; run summarize_sim.py yourself');
process.exit(0);
