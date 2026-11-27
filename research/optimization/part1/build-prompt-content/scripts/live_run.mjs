// part1 build-prompt-content live run (adapted from research/optimization/final-verify/scripts/live_run.mjs): a REAL Mindcraft start (node main.js -> init_agent.js, as stage_b/run_stage_b.py starts it,
// same env vars) with two agents on a private Paper 1.21.11 server, and a scripted stub model server instead of an
// LLM (no LM Studio, nothing sent to port 1234). The stub answers each self-prompt request with the next scripted
// command of that agent (tagged "[a1-07]"); a step counts as taken once its tagged reply is in the agent's history,
// so a reply the agent discarded is served again. Embeddings: deterministic hash vectors.
// usage: node live_run.mjs <repo> <serverDir> <outDir> <ext:true|false> [mcPort]
import fs from 'fs';
import path from 'path';
import http from 'http';
import crypto from 'crypto';
import { spawn } from 'child_process';

const [REPO, SERVER, OUT, EXT, MCPORT = '25660'] = process.argv.slice(2);
const STUB_PORT = 41660, MIND_PORT = 41661;
const BENCH = '<BENCH>';
const JAVA = '/opt/homebrew/opt/openjdk@21/bin/java';
fs.mkdirSync(OUT, { recursive: true });
const CWD = path.join(OUT, 'cwd'); fs.mkdirSync(CWD, { recursive: true });
const BENCH_DIR = path.join(OUT, 'mindcraft'); fs.mkdirSync(BENCH_DIR, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const T0 = Date.now();
const ts = () => ((Date.now() - T0) / 1000).toFixed(1);
const logf = path.join(OUT, 'live_run.log');
const log = (...a) => { const s = `[${ts()}] ` + a.map(x => typeof x === 'string' ? x : JSON.stringify(x)).join(' '); console.log(s); fs.appendFileSync(logf, s + '\n'); };
const stubLog = fs.createWriteStream(path.join(OUT, 'stub_requests.jsonl'), { flags: 'a' });
const convoDump = fs.createWriteStream(path.join(OUT, 'convo_requests.jsonl'), { flags: 'a' });

// ------------------------------------------------------------------ Paper
let server = null, serverOut = '';
function con(cmd) { if (server && server.stdin.writable) { server.stdin.write(cmd + '\n'); fs.appendFileSync(path.join(OUT, 'console_in.txt'), `[${ts()}] ${cmd}\n`); } }
async function conAll(cmds, gap = 150) { for (const c of cmds) { con(c); await sleep(gap); } }
async function startServer() {
    const out = fs.openSync(path.join(OUT, 'server_out.log'), 'a');
    server = spawn(JAVA, ['-Xms1G', '-Xmx2G', '-Djava.awt.headless=true', '-jar', 'paper-1.21.11-132.jar', 'nogui'],
        { cwd: SERVER, stdio: ['pipe', 'pipe', 'pipe'] });
    server.stdout.on('data', d => { serverOut += d.toString(); fs.writeSync(out, d); if (serverOut.length > 2e6) serverOut = serverOut.slice(-1e6); });
    server.stderr.on('data', d => fs.writeSync(out, d));
    for (let i = 0; i < 600; i++) { if (/Done \(/.test(serverOut)) return true; await sleep(500); }
    return false;
}
async function stopServer() {
    if (!server) return;
    con('stop');
    for (let i = 0; i < 120 && server.exitCode === null; i++) await sleep(500);
    if (server.exitCode === null) { log('server did not stop; SIGTERM'); server.kill('SIGTERM'); await sleep(5000); }
    log('server exit code', server.exitCode);
}

// ------------------------------------------------------------------ scripts
// agent_01: qwen36 bench profile (static_first order); agent_02: andy42 bench profile (default order).
// The steps run the commands of the balanced conversation examples, so their real result text can be compared.
const A1 = [
    { c: '!stats', pre: ['clear agent_01', 'tp agent_01 0 -60 0', 'effect give agent_01 minecraft:saturation 600 1 true', 'kill @e[type=item]',
        'fill 3 -60 3 3 -58 3 oak_log', 'setblock -3 -60 -3 crafting_table', 'setblock 25 -62 -10 iron_ore',
        'setblock 5 -60 0 minecraft:chest{Items:[{Slot:1b,id:"minecraft:iron_ingot",count:12}]}'] },
    { c: '!collectBlocks("oak_log", 3)', tag: 'ex0' },
    { c: '!craftRecipe("oak_planks", 3)', tag: 'ex0' },
    { c: '!craftRecipe("stick", 1)', tag: 'ex0' },
    { c: '!craftRecipe("stone_pickaxe", 1)', tag: 'ex10', pre: ['tp agent_01 -1 -60 -1'] },
    { c: '!collectBlocks("oak_log", 5)', tag: 'ex27' },
    { c: '!findBlocks("iron_ore", 48, 3)', tag: 'ex1' },
    { c: '!fillRegion("cobblestone", 8, -60, 3, 12, -57, 7, "walls")', tag: 'ex2', pre: ['give agent_01 cobblestone 64', 'tp agent_01 0 -60 0'] },
    { c: '!findEntities("*", 16)', tag: 'ex3', pre: ['tp agent_02 60 -60 60', 'kill @e[type=item]', 'summon zombie 5 -60 -3 {NoAI:1b,PersistenceRequired:1b}'], wait: 1500 },
    { c: '!findEntities("*", 12)', tag: 'ex4', pre: ['kill @e[type=zombie]', 'tp agent_02 2 -60 9', 'summon item 4 -60 7 {Item:{id:"minecraft:bread",count:3},PickupDelay:32767}'], wait: 1500 },
    { c: '!findEntities("player", 16)', tag: 'ex5' },
    { c: '!inspectContainerAt(5, -60, 0)', tag: 'ex7', pre: ['kill @e[type=item]'] },
    { c: '!takeFromContainerAt(5, -60, 0, "iron_ingot", "12")', tag: 'ex7' },
    { c: '!putInContainerAt(5, -60, 0, "cobblestone", "*")', tag: 'ex8', pre: ['give agent_01 cobblestone 32'] },
    { c: '!travelTo(40, -60, -20, 3)', tag: 'ex11' },
    { c: '!rememberPlace("spot_1", 40, -60, -20, "chest and furnace")', tag: 'ex11' },
    { c: '!travelTo(70, -60, -20, 2, "dig=false place=false timeout=60")', tag: 'ex28', pre: ['fill 67 -61 -23 73 -55 -17 glass hollow'] },
    { c: '!collectBlock("oak_log", 5)', tag: 'ex26' },
    { c: '!startConversation("agent_02", "hi")', tag: 'q17' },
    { c: '!endConversation("agent_02")', tag: 'q17' },
    { c: '!newAction("Build a house.")', tag: 'q18' },
    { c: '!sendMessage("all", "I have 2 bread.")', tag: 'ex24' },
    { c: '!goal("Find a village.")', tag: 'ex25' },
    { c: '!stop', tag: 'ex16' },
    { c: '!digDown(1)', tag: 'q9', pre: ['tp agent_01 0 -60 20'] },
    { c: '!inventory', tag: 'q9' },
    { c: '!stats' },
];
const A2 = [
    { c: '!stats', pre: ['clear agent_02', 'tp agent_02 2 -60 9'] },
    { c: '!inventory' },
    { c: '!sendMessage("all", "I have shears")', tag: 'ex22', wait: 20000 },
    { c: '!sendMessage("agent_01", "meet at 40 -60 -20")', tag: 'ex24' },
    { c: '!readMessageLog(5, "*")' },
];
const SCRIPTS = { agent_01: A1, agent_02: A2 };
const TAGP = { agent_01: 'a1', agent_02: 'a2' };
const state = {
    agent_01: { confirmed: -1, served: new Set(), finished: false, idle: 0 },
    agent_02: { confirmed: -1, served: new Set(), finished: false, idle: 0 },
};
const servedLog = []; // {t, agent, step, cmd}

function idleCmd(agent, k) {
    // after its script an agent keeps doing cheap queries (slowly), so the run looks like a normal session
    return k % 2 === 0 ? '!readMessageLog(5, "*")' : '!stats';
}
function stepText(agent, i) {
    const s = SCRIPTS[agent];
    const tag = `[${TAGP[agent]}-${String(i).padStart(2, '0')}]`;
    if (i < s.length) return `${tag} ${s[i].c}`;
    return `${tag} ${idleCmd(agent, i - s.length)}`;
}

// ------------------------------------------------------------------ stub model server
function vec(text) {
    const out = [];
    for (let i = 0; out.length < 64; i++) {
        const h = crypto.createHash('sha256').update(i + ':' + text).digest();
        for (let j = 0; j < h.length && out.length < 64; j += 2) out.push((h.readUInt16BE(j) / 65535) - 0.5);
    }
    return out;
}
function reply(res, content, body) {
    const promptChars = (body.messages || []).reduce((n, m) => n + String(m.content || '').length, 0);
    const r = { id: 'stub-' + crypto.randomUUID(), object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: body.model,
        choices: [{ index: 0, message: { role: 'assistant', content }, finish_reason: 'stop' }],
        usage: { prompt_tokens: Math.round(promptChars / 3.6), completion_tokens: 12, total_tokens: Math.round(promptChars / 3.6) + 12 } };
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(r));
}
const convReplies = { agent_01: 0, agent_02: 0 };
async function handleChat(body, res) {
    const msgs = body.messages || [];
    const sys = String(msgs[0]?.content || '');
    const last = msgs[msgs.length - 1] || {};
    const lastText = String(last.content || '');
    let agent = (sys.match(/Your name is (agent_\d+)/) || sys.match(/ named (agent_\d+)/) || [])[1] || 'unknown';
    const rec = { t: ts(), agent, n_messages: msgs.length, sys_chars: sys.length, last_role: last.role, last: lastText.slice(0, 160) };
    if (/Update your memory/.test(sys)) {
        rec.kind = 'memory_summary';
        stubLog.write(JSON.stringify(rec) + '\n');
        return reply(res, `${agent} is testing commands in a flat world near 0 -60 0; crafted tools, smelted iron, used a chest.`, body);
    }
    if (/Decide whether to 'respond/.test(sys)) { rec.kind = 'bot_responder'; stubLog.write(JSON.stringify(rec) + '\n'); return reply(res, 'respond', body); }
    const st = state[agent];
    if (!st) { rec.kind = 'unknown_agent'; stubLog.write(JSON.stringify(rec) + '\n'); return reply(res, '!stats', body); }
    convoDump.write(JSON.stringify({ t: ts(), agent, model: body.model, messages: msgs }) + '\n');
    // steps already in the history
    const re = new RegExp(`\\[${TAGP[agent]}-(\\d+)\\]`, 'g');
    for (const m of msgs) if (m.role === 'assistant') for (const x of String(m.content).matchAll(re)) st.confirmed = Math.max(st.confirmed, Number(x[1]));
    // a message from the other agent (conversation): answer it, do not advance the script
    // strictFormat merges consecutive user-role turns, so look at the last turn line ("SYSTEM: ..." or "agent_02: ...")
    const turnLines = lastText.split('\n').filter(l => /^(SYSTEM: |agent_\d+: )/.test(l));
    const lastTurn = turnLines[turnLines.length - 1] || '';
    if (last.role === 'user' && /^agent_\d+: /.test(lastTurn)) {
        rec.kind = 'conversation_reply';
        const k = convReplies[agent]++;
        const other = lastTurn.match(/^(agent_\d+)/)[1];
        const content = agent === 'agent_02' ? `Hi ${other}, message received, I am near the chest.` : `Thanks ${other}! !endConversation("${other}")`;
        rec.reply = content; stubLog.write(JSON.stringify(rec) + '\n');
        return reply(res, content, body);
    }
    const i = st.confirmed + 1;
    const script = SCRIPTS[agent];
    if (i >= script.length) {
        st.finished = true;
        await sleep(agent === 'agent_01' ? 3000 : 12000); // slow idle loop
    }
    const step = script[i];
    if (step && !st.served.has(i)) {
        st.served.add(i);
        if (step.pre) await conAll(step.pre);
        if (step.wait) await sleep(step.wait);
        if (step.post) for (const [ms, cmd] of step.post) setTimeout(() => con(cmd), ms);
    }
    const content = stepText(agent, i);
    rec.kind = 'step'; rec.step = i; rec.reply = content;
    stubLog.write(JSON.stringify(rec) + '\n');
    servedLog.push({ t: Date.now(), agent, step: i, cmd: content });
    return reply(res, content, body);
}
const stats = { chat: 0, embeddings: 0, other: 0 };
const stub = http.createServer((req, res) => {
    let b = '';
    req.on('data', d => b += d);
    req.on('end', async () => {
        try {
            if (req.method === 'GET' && req.url.startsWith('/v1/models')) {
                res.writeHead(200, { 'Content-Type': 'application/json' });
                return res.end(JSON.stringify({ object: 'list', data: [{ id: 'bench-qwen36', object: 'model' }, { id: 'bench-andy42', object: 'model' }, { id: 'text-embedding-nomic-embed-text-v1.5', object: 'model' }] }));
            }
            const body = b ? JSON.parse(b) : {};
            if (req.url.startsWith('/v1/embeddings')) {
                stats.embeddings++;
                const inputs = Array.isArray(body.input) ? body.input : [body.input];
                res.writeHead(200, { 'Content-Type': 'application/json' });
                return res.end(JSON.stringify({ object: 'list', model: body.model, data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: vec(String(t)) })), usage: { prompt_tokens: 1, total_tokens: 1 } }));
            }
            if (req.url.startsWith('/v1/chat/completions')) { stats.chat++; return await handleChat(body, res); }
            stats.other++;
            res.writeHead(404); res.end('{}');
        } catch (e) {
            log('stub error', String(e?.stack || e));
            try { res.writeHead(500); res.end(JSON.stringify({ error: { message: String(e) } })); } catch (_) {}
        }
    });
});

// ------------------------------------------------------------------ main
let mind = null;
const results = { ext: EXT, repo: REPO };
try {
    await new Promise(r => stub.listen(STUB_PORT, '127.0.0.1', r));
    log('stub listening', STUB_PORT);
    log('starting Paper on', MCPORT);
    if (!(await startServer())) throw new Error('Paper did not start');
    log('Paper ready');
    await conAll(['gamerule advance_time false', 'time set day', 'gamerule spawn_mobs false', 'gamerule spawn_monsters false',
        'difficulty easy', 'gamerule fire_spread_radius_around_player 0', 'setworldspawn 0 -60 0', 'gamerule respawn_radius 0']);
    const cfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
    const profs = [];
    for (const [name, model] of [['agent_01', 'qwen36'], ['agent_02', 'andy42']]) {
        const p = JSON.parse(fs.readFileSync(path.join(BENCH, 'profiles', model, name + '.json'), 'utf8'));
        p.model.url = `http://127.0.0.1:${STUB_PORT}/v1`;
        p.embedding.url = `http://127.0.0.1:${STUB_PORT}/v1`;
        fs.writeFileSync(path.join(CWD, name + '.json'), JSON.stringify(p, null, 4));
        profs.push(`./${name}.json`);
    }
    const settings = { ...cfg.mindcraft.settings_overrides, host: '127.0.0.1', port: Number(MCPORT), mindserver_port: MIND_PORT, extended_commands: EXT === 'true' };
    results.settings = settings;
    const env = { ...process.env, SETTINGS_JSON: JSON.stringify(settings), PROFILES: JSON.stringify(profs), BENCH_LOG_DIR: BENCH_DIR,
        BENCH_SELF_PROMPT: cfg.mindcraft.self_prompt, BENCH_KEEP_ALIVE: '1', BENCH_CAPTURE_PROMPTS: '0',
        BENCH_CONTEXT_TOKENS: String(cfg.lmstudio.context_length), BENCH_CHARS_PER_TOKEN_FLOOR: String(cfg.lmstudio.prompt_chars_per_token_floor),
        MINDCRAFT_BIND_HOST: '127.0.0.1' };
    const mout = fs.openSync(path.join(OUT, 'mindcraft_console.log'), 'a');
    mind = spawn(process.execPath, [path.join(REPO, 'main.js')], { cwd: CWD, env, stdio: ['ignore', mout, mout], detached: true });
    log('mindcraft started pid', mind.pid);
    const deadline = Date.now() + 25 * 60 * 1000;
    let lastReport = 0;
    while (Date.now() < deadline) {
        await sleep(2000);
        if (mind.exitCode !== null) { log('mindcraft exited early', mind.exitCode); break; }
        if (server.exitCode !== null) { log('server exited early'); break; }
        if (Date.now() - lastReport > 30000) { lastReport = Date.now(); log('progress', { a1: state.agent_01.confirmed, a2: state.agent_02.confirmed, stats }); }
        // agent_01 has taken its last step and that step's result came back (the idle step was requested)
        if (state.agent_01.finished && state.agent_01.confirmed >= SCRIPTS.agent_01.length - 1) { log('agent_01 script done'); await sleep(8000); break; }
    }
} catch (e) {
    log('ERROR', String(e?.stack || e));
    results.error = String(e?.stack || e);
} finally {
    if (mind && mind.exitCode === null) {
        try { process.kill(-mind.pid, 'SIGINT'); } catch (_) {}
        for (let i = 0; i < 40 && mind.exitCode === null; i++) await sleep(500);
        if (mind.exitCode === null) { log('mindcraft did not exit on SIGINT; SIGKILL group'); try { process.kill(-mind.pid, 'SIGKILL'); } catch (_) {} await sleep(1000); }
    }
    log('mindcraft exit', mind?.exitCode, mind?.signalCode);
    await stopServer();
    stub.close();
    results.stub_stats = stats;
    results.confirmed = { agent_01: state.agent_01.confirmed, agent_02: state.agent_02.confirmed };
    results.served = servedLog;
    results.wall_s = (Date.now() - T0) / 1000;
    fs.writeFileSync(path.join(OUT, 'run.json'), JSON.stringify(results, null, 1));
    log('done', { stats, confirmed: results.confirmed });
    stubLog.end(); convoDump.end();
    await sleep(500);
    process.exit(0);
}
