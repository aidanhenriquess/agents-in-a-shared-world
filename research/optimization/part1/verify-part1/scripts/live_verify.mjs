// integrate-part1 live check: every Part 1 item with two REAL Mindcraft agent processes (node REPO/main.js, started the
// way stage_b/run_stage_b.py starts it: SETTINGS_JSON = bench.config.json settings_overrides, BENCH_LOG_DIR, self-prompt,
// keep-alive, context cap), a scripted stub model server (no LM Studio, nothing sent to port 1234) and a scripted
// mineflayer player "Steve", on a private Paper 1.21.11 server.
//   agent_01: BENCH/profiles/qwen36/agent_01.json (static_first prompt order); agent_02: BENCH/profiles/andy42/agent_02.json
//   (Mindcraft's default order). Only model/embedding are pointed at the stub (model "stub-<agent>").
// The stub answers each conversation request with the next queued reply of that agent, else (after a pause) "!stats".
// usage: node live_verify.mjs <outDir>      (ports: Minecraft 25676, MindServer 8098, stub 18676)
// verify-part1: copy of integrate-part1/scripts/live_part1.mjs with verify-part1's ports and extra steps (marked VERIFY).
import fs from 'fs';
import path from 'path';
import http from 'http';
import crypto from 'crypto';
import { spawn, execFileSync } from 'child_process';
import { createRequire } from 'module';
import { pathToFileURL } from 'url';

const OUT = path.resolve(process.argv[2] || './run');
const REPO = '<BENCH>/mindcraft-ce';
const BENCH = '<BENCH>';
const PAPER_SRC = '<SCRATCH>/paper_test';
const JAVA = '/opt/homebrew/opt/openjdk@21/bin/java';
const MC_PORT = 25676, MIND_PORT = 8098, STUB_PORT = 18676;
const TOKEN = 'verify-part1-live';
const A = 'agent_01', B = 'agent_02', Y = -60;
const require = createRequire(path.join(REPO, 'package.json'));
const mineflayer = require('mineflayer');
const { io } = require('socket.io-client');
const { Vec3 } = require('vec3');

fs.mkdirSync(OUT, { recursive: true });
const SERVER = path.join(OUT, 'server'), CWD = path.join(OUT, 'cwd'), BLOG = path.join(OUT, 'bench');
for (const d of [SERVER, CWD, BLOG]) fs.mkdirSync(d, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const T0 = Date.now();
const now = () => Date.now() / 1000;
const ts = () => ((Date.now() - T0) / 1000).toFixed(1);
const logf = path.join(OUT, 'driver.log');
const log = (...a) => { const s = `[${ts()}] ` + a.map(x => typeof x === 'string' ? x : JSON.stringify(x)).join(' '); console.log(s); fs.appendFileSync(logf, s + '\n'); };
const jsonl = (f) => { const w = fs.createWriteStream(path.join(OUT, f), { flags: 'a' }); return o => w.write(JSON.stringify({ t: now(), ...o }) + '\n'); };
const stubLog = jsonl('stub_requests.jsonl'), playerLog = jsonl('player.jsonl'), markLog = jsonl('marks.jsonl');
const marks = {};
const mark = (name, extra = {}) => { marks[name] = now(); markLog({ name, ...extra }); log('== step', name); };

// ------------------------------------------------------------------ Paper (fresh flat world, console on stdin)
for (const f of ['paper-1.21.11-132.jar', 'eula.txt', 'server.properties', 'harness.mjs']) fs.copyFileSync(path.join(PAPER_SRC, f), path.join(SERVER, f));
for (const d of ['libraries', 'cache']) fs.cpSync(path.join(PAPER_SRC, d), path.join(SERVER, d), { recursive: true });
{
    const p = path.join(SERVER, 'server.properties');
    let t = fs.readFileSync(p, 'utf8').replace(/^server-port=.*$/m, `server-port=${MC_PORT}`).replace(/^online-mode=.*$/m, 'online-mode=false');
    fs.writeFileSync(p, t);
}
let server = null, serverOut = '';
function con(cmd) { if (server && server.stdin.writable) { server.stdin.write(cmd + '\n'); fs.appendFileSync(path.join(OUT, 'console_in.txt'), `[${ts()}] ${cmd}\n`); } }
async function conAll(cmds, gap = 150) { for (const c of cmds) { con(c); await sleep(gap); } }
async function query(cmd, re, timeout = 5000) {
    const start = serverOut.length; con(cmd);
    for (let t = 0; t < timeout; t += 100) { const m = serverOut.slice(start).match(re); if (m) return m; await sleep(100); }
    return null;
}
async function startServer() {
    const out = fs.openSync(path.join(OUT, 'server_out.log'), 'a');
    server = spawn(JAVA, ['-Xms1G', '-Xmx2G', '-Djava.awt.headless=true', '-jar', 'paper-1.21.11-132.jar', 'nogui'], { cwd: SERVER, stdio: ['pipe', 'pipe', 'pipe'] });
    server.stdout.on('data', d => { serverOut += d.toString(); fs.writeSync(out, d); if (serverOut.length > 4e6) serverOut = serverOut.slice(-2e6); });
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

// ------------------------------------------------------------------ stub model server
const agentsState = { [A]: { queue: [], delay: 4000 }, [B]: { queue: [], delay: 4000 } };
const DEFAULT_REPLY = '!stats';
const stubStats = { chat: 0, memory: 0, embeddings: 0, other: 0, aborted: 0 };
const systems = {}; // sha -> full system text
let reqId = 0;
function vec(text) { const h = crypto.createHash('sha256').update(String(text)).digest(); const v = []; for (let i = 0; i < 64; i++) v.push((h[i % 32] - 128) / 128 + (i % 7) * 0.001); return v; }
function purposeOf(sys) {
    if (/Update your memory|update your memory/.test(sys)) return 'memory';
    if (/currently in conversation with another AI bot|Decide whether to 'respond/.test(sys)) return 'bot_responder';
    return 'conversation';
}
function sendReply(res, body, content) {
    const r = { id: 'stub-' + (++reqId), object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: body.model,
        choices: [{ index: 0, message: { role: 'assistant', content }, finish_reason: 'stop' }], usage: { prompt_tokens: 100, completion_tokens: 5, total_tokens: 105 } };
    res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify(r));
}
const stub = http.createServer((req, res) => {
    let data = '';
    req.on('data', c => data += c);
    req.on('end', async () => {
        try {
            const url = new URL(req.url, 'http://x');
            if (req.method === 'GET' && url.pathname.endsWith('/models')) {
                res.writeHead(200, { 'content-type': 'application/json' });
                return res.end(JSON.stringify({ object: 'list', data: [{ id: 'stub-agent_01' }, { id: 'stub-agent_02' }, { id: 'stub-embed' }] }));
            }
            const body = data ? JSON.parse(data) : {};
            if (url.pathname.endsWith('/embeddings')) {
                stubStats.embeddings++;
                const inputs = Array.isArray(body.input) ? body.input : [body.input];
                res.writeHead(200, { 'content-type': 'application/json' });
                return res.end(JSON.stringify({ object: 'list', model: body.model, data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: vec(t) })), usage: { prompt_tokens: 1, total_tokens: 1 } }));
            }
            if (!url.pathname.endsWith('/chat/completions')) { stubStats.other++; res.writeHead(404); return res.end('{}'); }
            const msgs = body.messages || [];
            const sys = String(msgs[0]?.content ?? '');
            const sha = crypto.createHash('sha256').update(sys).digest('hex').slice(0, 16);
            const agent = String(body.model || '').replace(/^stub-/, '');
            const purpose = purposeOf(sys);
            if (purpose !== 'conversation') {
                stubStats.memory++;
                stubLog({ agent, purpose, sha, reply: 'summary' });
                return sendReply(res, body, purpose === 'memory' ? `${agent} is testing commands near spawn in a flat world.` : 'respond');
            }
            stubStats.chat++;
            if (!systems[sha]) { systems[sha] = sys; fs.writeFileSync(path.join(OUT, 'systems', `${sha}.txt`), sys); }
            const st = agentsState[agent];
            const t0 = now();
            let closed = false; res.on('close', () => { if (!res.writableEnded) closed = true; });
            let content = DEFAULT_REPLY;
            if (st) {
                const until = Date.now() + st.delay;
                while (!st.queue.length && Date.now() < until && !closed) await sleep(150);
                if (st.queue.length) content = st.queue.shift();
            }
            if (closed) { stubStats.aborted++; stubLog({ agent, purpose, sha, t_start: t0, aborted: true, messages: msgs.slice(1) }); return; }
            stubLog({ agent, purpose, sha, t_start: t0, reply: content, aborted: false, messages: msgs.slice(1) });
            sendReply(res, body, content);
        } catch (e) {
            log('stub error', String(e?.stack || e));
            try { res.writeHead(500); res.end(JSON.stringify({ error: { message: String(e) } })); } catch (_) { }
        }
    });
});
fs.mkdirSync(path.join(OUT, 'systems'), { recursive: true });
const queue = (agent, ...replies) => { agentsState[agent].queue.push(...replies); log('queue', agent, replies); };

// ------------------------------------------------------------------ bench log and stub log readers
function events(agent, t0 = 0, t1 = Infinity) {
    const f = path.join(BLOG, `${agent}.jsonl`);
    if (!fs.existsSync(f)) return [];
    return fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } })
        .filter(e => e && e.t_wall >= t0 && e.t_wall <= t1);
}
function stubReqs(agent, t0 = 0) {
    const f = path.join(OUT, 'stub_requests.jsonl');
    return fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l)).filter(r => r.agent === agent && r.purpose === 'conversation' && r.t >= t0);
}
async function waitResult(agent, command, since, timeout = 60000) {
    for (let t = 0; t < timeout; t += 300) {
        const e = events(agent, since).find(x => x.event === 'command_result' && x.command === command);
        if (e) return e;
        await sleep(300);
    }
    log('TIMEOUT waiting for', agent, command); return null;
}
// the next conversation request of agent whose history holds text matching re (e.g. an unknown-command result)
async function waitHistory(agent, re, since, timeout = 60000) {
    for (let t = 0; t < timeout; t += 300) {
        for (const r of stubReqs(agent, since)) for (const m of r.messages || []) if (re.test(String(m.content))) return { req: r, text: String(m.content) };
        await sleep(300);
    }
    log('TIMEOUT waiting for history', agent, String(re)); return null;
}
async function waitQueueTaken(agent, timeout = 60000) {
    for (let t = 0; t < timeout && agentsState[agent].queue.length; t += 200) await sleep(200);
}
const results = { steps: {}, checks: [] };
const rec = (step, o) => { results.steps[step] = { ...(results.steps[step] || {}), ...o }; };

// ------------------------------------------------------------------ main
let mind = null, steve = null;
const procOut = path.join(OUT, 'mindcraft_console.log');
try {
    await new Promise(r => stub.listen(STUB_PORT, '127.0.0.1', r));
    log('stub listening', STUB_PORT);
    if (!(await startServer())) throw new Error('Paper did not start');
    log('Paper ready on', MC_PORT);
    await conAll(['gamerule advance_time false', 'time set day', 'gamerule spawn_mobs false', 'gamerule spawn_monsters false',
        'difficulty easy', 'setworldspawn 0 -60 0', 'gamerule respawn_radius 0', 'gamerule fire_spread_radius_around_player 0']);

    // profiles: the bench profiles, model and embedding pointed at the stub
    const cfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
    const profs = [];
    for (const [name, model] of [[A, 'qwen36'], [B, 'andy42']]) {
        const p = JSON.parse(fs.readFileSync(path.join(BENCH, 'profiles', model, name + '.json'), 'utf8'));
        p.model = { ...p.model, model: 'stub-' + name, url: `http://127.0.0.1:${STUB_PORT}/v1` };
        p.embedding = { ...p.embedding, model: 'stub-embed', url: `http://127.0.0.1:${STUB_PORT}/v1` };
        fs.writeFileSync(path.join(CWD, name + '.json'), JSON.stringify(p, null, 4));
        profs.push(`./${name}.json`);
    }
    // exactly what the bench runner passes (bench.config.json settings_overrides: extended_commands true, craft_fix true),
    // plus this run's ports
    const settings = { ...cfg.mindcraft.settings_overrides, host: '127.0.0.1', port: MC_PORT, mindserver_port: MIND_PORT };
    results.settings = settings;
    const env = { ...process.env, SETTINGS_JSON: JSON.stringify(settings), PROFILES: JSON.stringify(profs), BENCH_LOG_DIR: BLOG,
        BENCH_SELF_PROMPT: cfg.mindcraft.self_prompt, BENCH_KEEP_ALIVE: '1', BENCH_CAPTURE_PROMPTS: '2',
        BENCH_CONTEXT_TOKENS: String(cfg.lmstudio.context_length), BENCH_CHARS_PER_TOKEN_FLOOR: String(cfg.lmstudio.prompt_chars_per_token_floor),
        MINDCRAFT_BIND_HOST: '127.0.0.1', MINDCRAFT_CONTROL_TOKEN: TOKEN, MINDCRAFT_EMBEDDING_CACHE_DIR: path.join(CWD, 'bots', '_embedding_cache') };
    const mout = fs.openSync(procOut, 'a');
    mind = spawn(process.execPath, [path.join(REPO, 'main.js')], { cwd: CWD, env, stdio: ['ignore', mout, mout], detached: true });
    log('mindcraft started pid', mind.pid);

    // Steve
    steve = mineflayer.createBot({ host: '127.0.0.1', port: MC_PORT, username: 'Steve', auth: 'offline', version: '1.21.11' });
    steve.on('chat', (u, m) => playerLog({ ev: 'chat', from: u, text: m }));
    steve.on('whisper', (u, m) => playerLog({ ev: 'whisper_in', from: u, text: m }));
    steve.on('messagestr', (text, position) => playerLog({ ev: 'messagestr', position, text }));
    steve.on('kicked', r => playerLog({ ev: 'kicked', r: String(r) }));
    steve.on('error', e => playerLog({ ev: 'error', e: String(e?.message || e) }));
    await new Promise(r => steve.once('spawn', r));
    con('op Steve');
    const say = (text) => { steve.chat(text); playerLog({ ev: 'send', channel: 'chat', text }); };
    const tell = (to, text) => { steve.whisper(to, text); playerLog({ ev: 'send', channel: 'whisper', to, text }); };
    const pos = (name) => { const p = steve.players[name]?.entity?.position; return p ? { x: +p.x.toFixed(2), y: +p.y.toFixed(2), z: +p.z.toFixed(2) } : null; };
    for (let i = 0; i < 360 && !(steve.players[A] && steve.players[B]); i++) await sleep(500);
    if (!(steve.players[A] && steve.players[B])) throw new Error('agents did not join');
    mark('agents_in_game');
    await conAll([`tp ${A} 0.5 ${Y} 0.5`, `tp ${B} 8.5 ${Y} 0.5`, `tp Steve 4.5 ${Y} -6.5`, `clear ${A}`, `clear ${B}`,
        `effect give ${A} minecraft:resistance 99999 4 true`, `effect give ${B} minecraft:resistance 99999 4 true`,
        `effect give ${A} minecraft:saturation 99999 1 true`, `effect give ${B} minecraft:saturation 99999 1 true`, 'kill @e[type=item]']);
    await sleep(20000); // past the spawn lines, self-prompting with "!stats"

    // ---- Q17, Q18, Q9, Q23, Q24 (agent_01) ----
    mark('commands_a');
    let t = now();
    queue(A, '!startConversation("agent_02", "hi")', '!endConversation("agent_02")', '!newAction("build a house")',
        '!searchDocs("digDown", 1)', '!searchDocs("findEntities", 1)', '!getCraftingPlan("stick")');
    rec('Q17', { start: await waitHistory(A, /Command !startConversation does not exist/, t), end: await waitHistory(A, /Command !endConversation does not exist/, t) });
    rec('Q18', { newAction: await waitHistory(A, /Command !newAction does not exist/, t) });
    const sd = []; for (let i = 0; i < 2; i++) { const e = await waitResult(A, '!searchDocs', sd.length ? sd[sd.length - 1].t_wall + 0.001 : t); if (e) sd.push(e); }
    rec('Q9_Q23_searchDocs', { results: sd.map(e => e.result) });
    rec('Q24', { result: (await waitResult(A, '!getCraftingPlan', t))?.result });

    // ---- Q9 creative !inventory (agent_02) ----
    mark('creative_inventory');
    await conAll([`gamemode creative ${B}`, `give ${B} dirt 3`]); await sleep(1500);
    t = now(); queue(B, '!inventory');
    rec('Q9_creative', { result: (await waitResult(B, '!inventory', t))?.result });
    await conAll([`gamemode survival ${B}`, `clear ${B}`]);

    // ---- Q45 worn armor (agent_01) ----
    mark('armor');
    await conAll([`clear ${A}`, `item replace entity ${A} armor.head with minecraft:iron_helmet`, `item replace entity ${A} armor.feet with minecraft:iron_boots`,
        `give ${A} minecraft:iron_helmet 1`]); await sleep(1500);
    t = now(); queue(A, '!inventory', '!getCraftingPlan("iron_helmet")');
    rec('Q45', { inventory: (await waitResult(A, '!inventory', t))?.result, plan: (await waitResult(A, '!getCraftingPlan', t))?.result });
    await conAll([`clear ${A}`]);

    // ---- Q26 breakBlocksInRegion pickup default, Q28 placeBlockAt replace (agent_01 at 0.5,-60,0.5) ----
    mark('blocks');
    await conAll(['kill @e[type=item]', `fill 2 ${Y} 2 4 ${Y} 2 dirt`, `setblock 1 ${Y} -3 stone`, `give ${A} oak_planks 4`]); await sleep(1000);
    t = now(); queue(A, `!breakBlocksInRegion(2, ${Y}, 2, 4, ${Y}, 2, "dirt")`);
    const brk1 = await waitResult(A, '!breakBlocksInRegion', t, 90000);
    await sleep(1500);
    const itemsLeft = await query('execute if entity @e[type=item]', /Test (passed(?:\. Count: \d+)?|failed)/);
    await conAll(['kill @e[type=item]', `fill 2 ${Y} 3 4 ${Y} 3 dirt`]);
    t = now(); queue(A, `!breakBlocksInRegion(2, ${Y}, 3, 4, ${Y}, 3, "dirt", "pickup=true")`);
    const brk2 = await waitResult(A, '!breakBlocksInRegion', t, 90000);
    await sleep(1500);
    const itemsLeft2 = await query('execute if entity @e[type=item]', /Test (passed(?:\. Count: \d+)?|failed)/);
    rec('Q26', { default_result: brk1?.result, items_on_ground_after_default: itemsLeft?.[1], pickup_result: brk2?.result, items_on_ground_after_pickup: itemsLeft2?.[1] });
    t = now(); queue(A, `!placeBlockAt("oak_planks", 1, ${Y}, -3)`);
    const pl1 = await waitResult(A, '!placeBlockAt', t, 60000);
    t = now(); queue(A, `!placeBlockAt("oak_planks", 1, ${Y}, -3, "auto", "replace=true")`);
    const pl2 = await waitResult(A, '!placeBlockAt', t, 90000);
    const cell = await query(`execute if block 1 ${Y} -3 minecraft:oak_planks`, /Test (passed|failed)/);
    rec('Q28', { without_replace: pl1?.result, with_replace: pl2?.result, cell_is_planks: cell?.[1] });

    // ---- Q32 chestLidMove without the recording bot (agent_01) ----
    mark('chest');
    await conAll(['kill @e[type=item]', `setblock -4 ${Y} 0 chest`, `tp ${A} 0.5 ${Y} 0.5`]); await sleep(1000);
    t = now(); queue(A, `!inspectContainerAt(-4, ${Y}, 0)`);
    rec('Q32', { inspect: (await waitResult(A, '!inspectContainerAt', t, 60000))?.result });
    await sleep(3000);
    await conAll([`tp Steve -4.5 ${Y} 1.5`]); await sleep(2500);
    try {
        const w = await steve.openContainer(steve.blockAt(new Vec3(-4, Y, 0)));
        playerLog({ ev: 'steve_opened_chest' }); await sleep(2000); w.close(); playerLog({ ev: 'steve_closed_chest' });
    } catch (e) { log('steve chest open failed', String(e)); rec('Q32', { steve_open_error: String(e) }); }
    await sleep(2000);
    t = now(); queue(A, '!getEventLog("containers")');
    rec('Q32', { event_log: (await waitResult(A, '!getEventLog', t))?.result });
    await conAll([`tp Steve 4.5 ${Y} -6.5`]);

    // ---- Q23 default radius (agent_02 at 8.5,-60,0.5) ----
    mark('find_entities');
    await conAll([`summon cow 18.5 ${Y} 0.5 {NoAI:1b}`, `summon cow 33.5 ${Y} 0.5 {NoAI:1b}`]); await sleep(1500);
    t = now(); queue(B, '!findEntities("cow")');
    rec('Q23_findEntities', { result: (await waitResult(B, '!findEntities', t))?.result });
    await conAll(['kill @e[type=cow]']);

    // ---- Q10 item_collecting off at start; !setMode turns it on ----
    mark('items');
    await conAll(['kill @e[type=item]', `clear ${B}`, `tp ${B} 8.5 ${Y} 0.5`, `summon item 12.5 ${Y} 0.5 {Item:{id:"minecraft:cobblestone",count:8}}`]);
    t = now(); await sleep(20000);
    const itemsQ10 = await query('execute if entity @e[type=item]', /Test (passed(?:\. Count: \d+)?|failed)/);
    const actsOff = events(B, t).filter(e => e.event === 'mode_activation' && e.mode === 'item_collecting').length;
    const t2 = now(); queue(B, '!setMode("item_collecting", true)');
    await waitResult(B, '!setMode', t2); await sleep(12000);
    const itemsQ10b = await query('execute if entity @e[type=item]', /Test (passed(?:\. Count: \d+)?|failed)/);
    const actsOn = events(B, t2).filter(e => e.event === 'mode_activation' && e.mode === 'item_collecting').length;
    const t3 = now(); queue(B, '!setMode("item_collecting", false)', '!inventory');
    await waitResult(B, '!setMode', t3);
    rec('Q10', { items_after_20s_off: itemsQ10?.[1], activations_off: actsOff, items_after_setMode_on: itemsQ10b?.[1], activations_on: actsOn,
        inventory_after: (await waitResult(B, '!inventory', t3))?.result });

    // ---- Q11 elbow_room off: Steve stands on agent_02 for 20 s ----
    mark('elbow_room');
    await conAll([`tp ${B} 8.5 ${Y} 0.5`]); await sleep(2000);
    const p0 = pos(B); t = now();
    for (let i = 0; i < 20; i++) { con(`tp Steve ${B}`); await sleep(1000); }
    const p1 = pos(B);
    rec('Q11', { pos_before: p0, pos_after: p1, moved: p0 && p1 ? +Math.hypot(p1.x - p0.x, p1.z - p0.z).toFixed(2) : null,
        activations: events(B, t).filter(e => e.event === 'mode_activation' && e.mode === 'elbow_room').length,
        decisions_during: events(B, t).filter(e => e.event === 'decision').length });
    await conAll([`tp Steve 4.5 ${Y} -6.5`]);

    // ---- Q13 mode lines: a zombie next to agent_01 ----
    mark('zombie');
    t = now();
    await conAll([`tp ${A} 0.5 ${Y} 0.5`, `summon zombie 4.5 ${Y} 0.5 {PersistenceRequired:1b}`]);
    await sleep(25000);
    const zLeft = await query('execute if entity @e[type=zombie]', /Test (passed(?:\. Count: \d+)?|failed)/);
    await conAll(['kill @e[type=zombie]', 'kill @e[type=item]']);
    rec('Q13_mode', { zombie_left_after_25s: zLeft?.[1], activations: events(A, t).filter(e => e.event === 'mode_activation').map(e => e.mode),
        mode_lines_logged: events(A, t).filter(e => e.event === 'scripted_line' && e.kind === 'mode').map(e => e.text) });

    // ---- Q8 old movement with library-default movements: a 3-high dirt wall, opening 12 blocks to the side ----
    mark('wall');
    await conAll([`fill -20 ${Y} -4 20 ${Y + 3} 12 air`, `fill -20 ${Y} 5 20 ${Y + 2} 5 dirt`, `fill 12 ${Y} 5 12 ${Y + 2} 5 air`, `clear ${A}`, `tp ${A} 0.5 ${Y} 0.5`]);
    await sleep(2000);
    t = now(); queue(A, `!goToCoordinates(0.5, ${Y}, 10.5, 1)`);
    const go = await waitResult(A, '!goToCoordinates', t, 90000);
    const endPos = pos(A);
    const remaining = await query(`fill -20 ${Y} 5 20 ${Y + 2} 5 stone replace dirt`, /(Successfully filled (\d+) block|No blocks were filled)/);
    const left = remaining ? (remaining[2] ? Number(remaining[2]) : 0) : null;
    rec('Q8', { result: go?.result, seconds: go ? +(go.t_wall - t).toFixed(1) : null, end_pos: endPos, wall_blocks: 120, wall_blocks_broken: left === null ? null : 120 - left });
    await conAll([`fill -20 ${Y} -4 20 ${Y + 3} 12 air`, `tp ${A} 0.5 ${Y} 0.5`, `tp ${B} 8.5 ${Y} 0.5`]);

    // ---- Q41 crafting (craft_fix from bench.config.json; the flag also turns it on) ----
    mark('craft');
    await conAll([`clear ${B}`, `give ${B} oak_log 2`]); await sleep(1500);
    t = now(); queue(B, '!craftRecipe("oak_planks", 1)');
    rec('Q41', { result: (await waitResult(B, '!craftRecipe', t))?.result });

    // ---- Q16 (b): chat and whispers from a player and from agents are queued; nothing wakes an agent ----
    mark('chat');
    t = now();
    say('hello everyone #h1'); await sleep(8000);
    tell(A, 'psst agent_01 #h2'); await sleep(8000);
    queue(B, '!sendMessage("agent_01", "note from agent_02 #b1")');
    queue(A, '!sendMessage("all", "public from agent_01 #a1")');
    await sleep(12000);
    say('!stop #h3'); await sleep(10000);
    mark('chat_end');

    // ---- VERIFY extras ----
    // X1: a player's whispered !command is queued as text, not run
    mark('x1_whisper_cmd');
    t = now();
    tell(B, '!inventory #h6'); await sleep(10000);
    rec('X1', { inventory_runs_B: events(B, t).filter(e => e.event === 'command_result' && e.command === '!inventory').length });
    // X2: a message during a long action stops nothing and starts no call
    mark('x2_long_action');
    t = now(); queue(A, '!stay(15)');
    const stayStart = await waitHistory(A, /./, t, 30000);
    await sleep(3000);
    say('during action #h7');
    const stay = await waitResult(A, '!stay', t, 60000);
    rec('X2', { stay_result: stay?.result, stay_cmd_t: stay?.t_wall, t_queued: t,
        calls_A_during: stubReqs(A, t + 4).filter(r => stay && r.t_start < stay.t_wall - 0.5).length });
    // X3: crafting that needs a crafting table (the crafting bug path), with the table in the inventory
    mark('x3_craft_table');
    await conAll([`clear ${B}`, `give ${B} oak_planks 3`, `give ${B} stick 2`, `give ${B} crafting_table 1`, `tp ${B} 8.5 ${Y} 0.5`]); await sleep(1500);
    t = now(); queue(B, '!craftRecipe("wooden_pickaxe", 1)', '!inventory');
    rec('X3', { craft: (await waitResult(B, '!craftRecipe', t, 90000))?.result, inventory: (await waitResult(B, '!inventory', t, 60000))?.result });
    // X4: movement with the new command and an old one
    mark('x4_move');
    t = now(); queue(B, `!travelTo(8.5, ${Y}, 14.5, 1)`, '!goToPlayer("Steve", 2)');
    const tv = await waitResult(B, '!travelTo', t, 90000);
    const p_after_travel = pos(B);
    const gp = await waitResult(B, '!goToPlayer', t, 90000);
    rec('X4', { travel: tv?.result, pos_after_travel: p_after_travel, goToPlayer: gp?.result, pos_after_goto: pos(B), steve: pos('Steve') });
    await conAll([`tp ${B} 8.5 ${Y} 0.5`]);

    // ---- Q13 scripted lines: operator UI command, !stfu, self-prompt stop line, restart ----
    mark('ui_command');
    const sock = io(`http://127.0.0.1:${MIND_PORT}`, { auth: { controlToken: TOKEN } });
    await new Promise(r => { sock.once('connect', r); setTimeout(r, 5000); });
    sock.emit('send-message', A, { from: 'ADMIN', message: '!stats' });
    playerLog({ ev: 'send', channel: 'ui', to: A, text: '!stats' });
    await sleep(6000); sock.close();
    mark('stfu');
    t = now(); queue(B, '!stfu');
    await waitResult(B, '!stfu', t); await sleep(8000);
    say('wake up #h4'); await sleep(15000);
    mark('no_command');
    queue(B, 'just looking around', 'still looking', 'nothing to do here', 'standing here');
    await sleep(25000);
    mark('restart');
    queue(A, '!restart');
    const tr = Date.now(); await sleep(3000);
    while (steve.players[A] && Date.now() - tr < 30000) await sleep(250);
    rec('restart', { left: !steve.players[A] });
    while (!steve.players[A] && Date.now() - tr < 120000) await sleep(500);
    rec('restart', { back: !!steve.players[A] });
    await sleep(20000);
    say('after restart #h5'); await sleep(15000);
    mark('end');
} catch (e) {
    log('ERROR', String(e?.stack || e)); results.error = String(e?.stack || e);
} finally {
    try { steve?.quit(); } catch (_) { }
    if (mind && mind.exitCode === null) {
        try { process.kill(-mind.pid, 'SIGINT'); } catch (_) { }
        for (let i = 0; i < 40 && mind.exitCode === null; i++) await sleep(500);
        if (mind.exitCode === null) { log('mindcraft did not exit on SIGINT; SIGKILL group'); try { process.kill(-mind.pid, 'SIGKILL'); } catch (_) { } await sleep(1000); }
    }
    log('mindcraft exit', mind?.exitCode, mind?.signalCode);
    await stopServer();
    stub.close();
    results.stub_stats = stubStats; results.marks = marks; results.wall_s = (Date.now() - T0) / 1000;
    results.server_exit = server?.exitCode;
    fs.writeFileSync(path.join(OUT, 'run.json'), JSON.stringify(results, null, 1));
    log('done', stubStats);
    await sleep(500);
    process.exit(0);
}
