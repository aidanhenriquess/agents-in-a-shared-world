// Real agent start (node main.js -> init_agent.js, as the Stage B runner starts it) against the private Paper server,
// with the latency kit's mock OpenAI server as the LLM and embedding endpoint (no LM Studio, no model).
// Checks: (1) the agent process never loads the lazily imported packages; (2) its RSS vs the pre-change tree;
// (3) the shared embedding cache: first start embeds, a restart (SIGKILL -> agent_process restart) and a second agent
// with another name send no embedding request for the static texts; the bench event carries the file's sha256.
// usage: node agent_start.mjs <repoNow> <repoBase> <outDir> <mcPort>
import fs from 'fs';
import path from 'path';
import http from 'http';
import { spawn, execSync } from 'child_process';

const [NOW, BASE, OUT, MC_PORT] = process.argv.slice(2);
const MOCK_PORT = 18642, MIND_PORT = 18643;
const KIT = '<BENCH>';
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => { const s = a.map(x => typeof x === 'string' ? x : JSON.stringify(x)).join(' '); console.log(s); fs.appendFileSync(path.join(OUT, 'agent_start.log'), s + '\n'); };

function getJson(port, p) {
    return new Promise((resolve) => {
        http.get({ host: '127.0.0.1', port, path: p, timeout: 3000 }, (res) => {
            let b = ''; res.on('data', d => b += d); res.on('end', () => { try { resolve(JSON.parse(b)); } catch { resolve(null); } });
        }).on('error', () => resolve(null));
    });
}
const mockStats = async () => (await getJson(MOCK_PORT, '/stats')) || {};

// resolve hook, loaded into every node process of the run through NODE_OPTIONS (main.js and each init_agent.js)
const HOOK_DIR = path.join(OUT, 'resolved');
fs.mkdirSync(HOOK_DIR, { recursive: true });
const hookFile = path.join(OUT, 'resolve_hook.mjs');
fs.writeFileSync(hookFile, `import { register } from 'node:module';
register('data:text/javascript,' + encodeURIComponent(\`import fs from 'node:fs';
const f = ${JSON.stringify(HOOK_DIR)} + '/resolved_' + process.pid + '.txt';
export async function resolve(s, c, n) { const r = await n(s, c); fs.appendFileSync(f, r.url + '\\\\n'); return r; }\`));
`);

const mock = spawn(process.execPath, [`${KIT}/research/optimization/latency_scripts/mock_openai_server.mjs`, '--port', String(MOCK_PORT),
    '--time-scale', '10', '--log', path.join(OUT, 'mock_requests.jsonl')], { stdio: ['ignore', fs.openSync(path.join(OUT, 'mock.out'), 'a'), fs.openSync(path.join(OUT, 'mock.out'), 'a')] });
for (let i = 0; i < 50 && !(await getJson(MOCK_PORT, '/stats')); i++) await sleep(200);
log('mock up', await mockStats());

const benchCfg = JSON.parse(fs.readFileSync(`${KIT}/bench.config.json`, 'utf8'));
function writeProfile(dir, name) {
    const prof = JSON.parse(fs.readFileSync(`${KIT}/profiles/qwen36/agent_01.json`, 'utf8'));
    prof.name = name;
    prof.model.url = `http://127.0.0.1:${MOCK_PORT}/v1`;
    prof.embedding.url = `http://127.0.0.1:${MOCK_PORT}/v1`;
    const p = path.join(dir, `${name}.json`);
    fs.writeFileSync(p, JSON.stringify(prof, null, 4));
    return `./${name}.json`;
}
function agentPid(name) {
    try { return Number(execSync(`pgrep -f "init_agent.js ${name} "`).toString().trim().split('\n')[0]) || null; } catch { return null; }
}
const rssMb = (pid) => { try { return Math.round(Number(execSync(`ps -o rss= -p ${pid}`).toString().trim()) / 1024); } catch { return null; } };
function benchEvents(dir, name, event) {
    const f = path.join(dir, `${name}.jsonl`);
    if (!fs.existsSync(f)) return [];
    return fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return {}; } }).filter(r => r.event === event);
}
async function waitFor(fn, ms, step = 500) { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(step); } return null; }

async function phase(label, tree, name, { restart = false, ext = true, cwdLabel = label } = {}) {
    const cwd = path.join(OUT, `cwd_${cwdLabel}`);
    fs.mkdirSync(cwd, { recursive: true });
    const benchDir = path.join(OUT, `bench_${label}`);
    const prof = writeProfile(cwd, name);
    const settings = { ...benchCfg.mindcraft.settings_overrides, host: '127.0.0.1', port: Number(MC_PORT), mindserver_port: MIND_PORT, extended_commands: ext };
    const env = { ...process.env, SETTINGS_JSON: JSON.stringify(settings), PROFILES: JSON.stringify([prof]), BENCH_LOG_DIR: benchDir,
        BENCH_SELF_PROMPT: benchCfg.mindcraft.self_prompt, BENCH_KEEP_ALIVE: '1', BENCH_CAPTURE_PROMPTS: '0', BENCH_CONTEXT_TOKENS: '16384',
        BENCH_CHARS_PER_TOKEN_FLOOR: '3.0', MINDCRAFT_BIND_HOST: '127.0.0.1', NODE_OPTIONS: `--import ${hookFile}` };
    const e0 = (await mockStats()).embeddings ?? 0;
    const out = fs.openSync(path.join(OUT, `mindcraft_${label}.log`), 'a');
    const t0 = Date.now();
    const mind = spawn(process.execPath, [path.join(tree, 'main.js')], { cwd, env, stdio: ['ignore', out, out], detached: true });
    const res = { label, tree, name, ext };
    const pid = await waitFor(() => agentPid(name), 30000);
    res.agent_pid = pid;
    const ev1 = await waitFor(() => benchEvents(benchDir, name, 'embedding_cache')[0] || (ext ? null : 'n/a'), 90000);
    res.start_s = +((Date.now() - t0) / 1000).toFixed(1);
    res.embedding_cache_event = ev1;
    const e1 = (await mockStats()).embeddings ?? 0;
    res.embedding_requests_at_start = e1 - e0;
    await sleep(Math.max(0, 30000 - (Date.now() - t0)));
    res.rss_mb_30s = rssMb(pid);
    res.embedding_requests_first_30s = ((await mockStats()).embeddings ?? 0) - e0;
    const resolvedFile = path.join(HOOK_DIR, `resolved_${pid}.txt`);
    const urls = fs.existsSync(resolvedFile) ? fs.readFileSync(resolvedFile, 'utf8').split('\n').filter(Boolean) : [];
    const has = (n) => urls.some(u => u.includes('/node_modules/' + n + '/'));
    res.agent_loaded = { modules: urls.length, mistral: has('@mistralai/mistralai'), eslint: has('eslint'), three: has('three'),
        prismarine_viewer: has('prismarine-viewer'), node_canvas_webgl: has('node-canvas-webgl'), camera_js: urls.some(u => u.endsWith('/vision/camera.js')),
        mineflayer: has('mineflayer') };
    res.llm_calls = benchEvents(benchDir, name, 'llm_call').length;
    if (restart) {
        const e2 = (await mockStats()).embeddings ?? 0;
        process.kill(pid, 'SIGKILL');
        const pid2 = await waitFor(() => { const p = agentPid(name); return p && p !== pid ? p : null; }, 30000);
        const ev2 = await waitFor(() => benchEvents(benchDir, name, 'embedding_cache')[1], 90000);
        res.restart = { pid: pid2, embedding_cache_event: ev2, embedding_requests_at_restart: ((await mockStats()).embeddings ?? 0) - e2,
            restart_events: benchEvents(benchDir, name, 'agent_process_restart').length };
        await sleep(5000);
    }
    process.kill(-mind.pid, 'SIGINT');
    await waitFor(() => mind.exitCode !== null || mind.signalCode !== null, 20000);
    if (mind.exitCode === null && mind.signalCode === null) { try { process.kill(-mind.pid, 'SIGKILL'); } catch (_) {} }
    await sleep(1000);
    res.left_running = agentPid(name);
    const cacheDir = path.join(cwd, 'bots', '_embedding_cache');
    res.cache_files = fs.existsSync(cacheDir) ? fs.readdirSync(cacheDir) : [];
    res.per_agent_cache_file = fs.existsSync(path.join(cwd, 'bots', name, 'embedding_cache.json'));
    log(label, res);
    return res;
}

const results = {};
try {
    // now tree: first start (cold), then a restart of the same agent; then a second agent in the same folder
    results.now_first = await phase('now', NOW, 'mfstub_a', { restart: true });
    // a second agent with another name in the same folder (same bots/_embedding_cache), as all agents of a run share it
    results.now_second_agent = await phase('now2', NOW, 'mfstub_b', { cwdLabel: 'now' });
    results.base = await phase('base', BASE, 'mfstub_c');
    results.now_flag_off = await phase('nowoff', NOW, 'mfstub_d', { ext: false });
    results.base_flag_off = await phase('baseoff', BASE, 'mfstub_e', { ext: false });
} finally {
    fs.writeFileSync(path.join(OUT, 'agent_start.json'), JSON.stringify(results, null, 1));
    log('mock final', await mockStats());
    mock.kill('SIGINT');
    await sleep(500);
}
process.exit(0);
