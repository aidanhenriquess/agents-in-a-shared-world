// final-verify live run: a REAL Mindcraft start (node main.js -> init_agent.js, as stage_b/run_stage_b.py starts it,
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

const [REPO, SERVER, OUT, EXT, MCPORT = '25643'] = process.argv.slice(2);
const STUB_PORT = 18651, MIND_PORT = 18652;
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
const Z = '{PersistenceRequired:1b,equipment:{head:{id:"minecraft:iron_helmet",count:1}}}';
const A1 = [
    { c: '!stats', pre: ['clear agent_01', 'tp agent_01 0 -60 0', 'give agent_01 iron_sword 1', 'effect give agent_01 minecraft:saturation 600 1 true'] },
    { c: '!inventory' },
    { c: '!nearbyBlocks' },
    // movement: a 2-deep 1x1 hole, then legacy goTo, digDown + goToSurface
    { c: '!travelTo(14, -60, 0, 0)', pre: ['fill 10 -62 0 10 -61 0 air', 'tp agent_01 10.5 -62 0.5'], wait: 2500, tag: 'hole' },
    { c: '!goToCoordinates(16, -60, 4, 0)' },
    { c: '!digDown(2)', tag: 'hole' },
    { c: '!goToSurface', tag: 'hole' },
    // movement: a roofed 1-wide tunnel with a 90 degree corner, digging off
    { c: '!travelTo(38, -60, 6, 0, "dig=false")', tag: 'corner',
      pre: ['fill 29 -60 -2 37 -58 7 stone', 'fill 30 -60 -2 30 -59 6 air', 'fill 31 -60 6 37 -59 6 air', 'tp agent_01 30.5 -60 -0.5'], wait: 2500 },
    { c: '!scanRegion(29, -60, -2, 37, -59, 7, "air")', tag: 'corner' },
    { c: '!travelTo(5, -60, 9, 1)', pre: ['fill 5 -60 12 5 -56 12 oak_log', 'fill 7 -60 12 7 -58 12 oak_log'] },
    // crafting chain to a stone pickaxe, then smelting
    { c: '!collectBlocks("oak_log", 4)', tag: 'craft' },
    { c: '!craftRecipe("oak_planks", 3)', tag: 'craft' },
    { c: '!craftRecipe("stick", 1)', tag: 'craft' },
    { c: '!craftRecipe("crafting_table", 1)', tag: 'craft' },
    { c: '!craftRecipe("wooden_pickaxe", 1)', tag: 'craft' },
    { c: '!getEventLog("*", 120, 0, 10)', tag: 'eventlog' },
    { c: '!collectBlocks("stone", 11)', tag: 'craft', pre: ['fill 0 -62 16 3 -61 18 stone'] },
    { c: '!craftRecipe("stone_pickaxe", 1)', tag: 'craft' },
    { c: '!craftRecipe("furnace", 1)', tag: 'craft' },
    { c: '!collectBlocks("iron_ore", 2)', tag: 'smelt', pre: ['setblock 2 -61 21 iron_ore', 'setblock 3 -61 21 iron_ore'] },
    { c: '!smeltItem("raw_iron", 2)', tag: 'smelt', pre: ['give agent_01 coal 2'] },
    { c: '!inventory' },
    { c: '!getEventLog("*", 300, 0, 15)', tag: 'eventlog' },
    // containers (new and legacy commands)
    { c: '!inspectContainerAt(8, -60, 20)', tag: 'container',
      pre: ['setblock 8 -60 20 minecraft:chest{Items:[{Slot:0b,id:"minecraft:bread",count:5},{Slot:1b,id:"minecraft:torch",count:8}]}'] },
    { c: '!takeFromContainerAt(8, -60, 20, "bread", "2")', tag: 'container' },
    { c: '!putInContainerAt(8, -60, 20, "iron_ingot", "1")', tag: 'container' },
    { c: '!viewChest', tag: 'container' },
    { c: '!takeFromChest("torch", 4)', tag: 'container' },
    { c: '!findBlocks("furnace,crafting_table,chest", 32, 6)' },
    // messaging between the two agents
    { c: '!sendMessage("agent_02", "agent_01 here: the chest at 8 -60 20 has bread")', tag: 'msg' },
    { c: '!startConversation("agent_02", "Hello agent_02, can you come to 8 -60 20?")', tag: 'msg' },
    { c: '!readMessageLog(10, "*")', tag: 'msg', wait: 6000 },
    // perception, memory, blocks, items
    { c: '!findEntities("*", 32)' },
    { c: '!blockInfo(8, -60, 20)' },
    { c: '!rememberPlace("chest", 8, -60, 20, "bread and torches")' },
    { c: '!listPlaces' },
    { c: '!writeNote("plan", "smelt more iron")' },
    { c: '!readNotes' },
    { c: '!placeBlockAt("torch", 12, -60, 20)' },
    { c: '!breakBlockAt(12, -60, 20)' },
    { c: '!collectDroppedItems("*", 8)' },
    { c: '!equipToSlot("iron_sword", "hand")' },
    { c: '!tossItem("bread", "1", "agent_02")' },
    // forced mode interruption: a zombie appears 3 blocks ahead during a long walk -> self_defense
    { c: '!travelTo(0, -60, 50, 1)', tag: 'mode', post: [[2500, `execute at agent_01 run summon zombie ^ ^ ^3 ${Z}`]] },
    { c: '!getEventLog("*", 120, 0, 10)', tag: 'eventlog' },
    { c: '!stats' },
    { c: '!collectBlock("oak_log", 1)', tag: 'error' },          // unknown name -> hint, not executed
    { c: "!craftRecipe('stick', 1)", tag: 'error' },              // single quotes
    { c: '!searchDocs("smelt", 1)' },
    { c: '!goToBed' },
    { c: '!consume("bread")' },
    { c: '!attackEntity("zombie", 5, 20)' },
    { c: '!goToPlayer("agent_02", 2)', tag: 'msg' },
    { c: '!moveAway(6)' },
    { c: '!entities' },
    { c: '!craftable' },
    { c: '!modes' },
];
const A2 = [
    { c: '!stats', pre: ['clear agent_02', 'tp agent_02 4 -60 26'] },
    { c: '!inventory' },
    { c: '!readMessageLog(10, "*")' },
];
// second run (flag on): smelting with ore the bot mines itself on open ground, then a container round trip with the
// ingots, a whisper reply from agent_02 and a second forced mode interruption
const A1_SMELT = [
    { c: '!stats', pre: ['clear agent_01', 'tp agent_01 0 -60 0', 'give agent_01 stone_pickaxe 1', 'give agent_01 coal 3', 'give agent_01 iron_sword 1',
        'setblock 4 -61 0 iron_ore', 'setblock 5 -61 0 iron_ore', 'setblock 6 -61 0 iron_ore'] },
    { c: '!collectBlocks("iron_ore", 3)', tag: 'smelt' },
    { c: '!smeltItem("raw_iron", 3)', tag: 'smelt' },
    { c: '!inventory', tag: 'smelt' },
    { c: '!getEventLog("items,self", 120, 0, 10)', tag: 'eventlog' },
    { c: '!putInContainerAt(2, -60, 4, "iron_ingot", "2")', tag: 'container',
      pre: ['setblock 2 -60 4 minecraft:chest'] },
    { c: '!inspectContainerAt(2, -60, 4)', tag: 'container' },
    { c: '!takeFromContainerAt(2, -60, 4, "iron_ingot", "1")', tag: 'container' },
    { c: '!sendMessage("agent_02", "agent_01: two iron ingots are in the chest at 2 -60 4")', tag: 'msg' },
    { c: '!readMessageLog(5, "agent_02")', tag: 'msg', wait: 8000 },
    { c: '!equipToSlot("iron_sword", "hand")' },
    { c: '!travelTo(0, -60, 40, 1)', tag: 'mode', post: [[2500, `execute at agent_01 run summon zombie ^ ^ ^3 ${Z}`]] },
    { c: '!getEventLog("damage,entities", 120, 0, 10)', tag: 'eventlog' },
    { c: '!stats' },
];
const A2_SMELT = [
    { c: '!stats', pre: ['clear agent_02', 'tp agent_02 3 -60 8'] },
    { c: '!inventory' },
    { c: '!readMessageLog(5, "agent_01")', wait: 15000 },
    { c: '!sendMessage("agent_01", "agent_02: got it, thanks for the ingots")', tag: 'msg' },
];
// flag-off run: commands that exist in both states (event schema check against results/raw); no smelting (restarts)
const A1_OFF = [
    { c: '!stats', pre: ['clear agent_01', 'tp agent_01 0 -60 0', 'fill 5 -60 3 5 -58 3 oak_log', 'give agent_01 iron_sword 1'] },
    { c: '!inventory' },
    { c: '!nearbyBlocks' },
    { c: '!collectBlocks("oak_log", 2)' },
    { c: '!craftRecipe("oak_planks", 2)' },
    { c: '!craftRecipe("crafting_table", 1)' },
    { c: '!goToCoordinates(10, -60, 10, 1)' },
    { c: '!entities' },
    { c: '!moveAway(5)' },
    { c: '!startConversation("agent_02", "hello from agent_01")', wait: 3000 },
    { c: '!goToCoordinates(0, -60, 30, 1)', tag: 'mode', post: [[2500, `execute at agent_01 run summon zombie ^ ^ ^3 ${Z}`]] },
    { c: '!stats' },
];
const A2_OFF = [{ c: '!stats', pre: ['clear agent_02', 'tp agent_02 4 -60 8'] }, { c: '!inventory' }];
// the flush-ore case (3 iron_ore in the ground in a row), same in both flag states
const ORE = (x0, z) => [
    { c: '!collectBlocks("iron_ore", 3)', tag: 'ore', pre: ['give agent_01 stone_pickaxe 1', `tp agent_01 ${x0 - 4} -60 ${z}`,
        `setblock ${x0} -61 ${z} iron_ore`, `setblock ${x0 + 1} -61 ${z} iron_ore`, `setblock ${x0 + 2} -61 ${z} iron_ore`], wait: 1500 },
    { c: '!inventory', tag: 'ore' },
];
A1_OFF.splice(8, 0, ...ORE(20, -10));
// third flag-on run: smelting with a furnace and raw iron given, ingots through a chest, and the flush-ore case twice
const A1_SMELT2 = [
    { c: '!stats', pre: ['clear agent_01', 'tp agent_01 0 -60 0', 'give agent_01 furnace 1', 'give agent_01 raw_iron 3', 'give agent_01 coal 2'] },
    { c: '!smeltItem("raw_iron", 3)', tag: 'smelt' },
    { c: '!inventory', tag: 'smelt' },
    { c: '!putInContainerAt(2, -60, 4, "iron_ingot", "2")', tag: 'container', pre: ['setblock 2 -60 4 minecraft:chest'] },
    { c: '!inspectContainerAt(2, -60, 4)', tag: 'container' },
    { c: '!takeFromContainerAt(2, -60, 4, "iron_ingot", "1")', tag: 'container' },
    { c: '!getEventLog("items,containers", 120, 0, 10)', tag: 'eventlog' },
    ...ORE(20, -10),
    ...ORE(20, 10),
    { c: '!stats' },
];
const A2_SMELT2 = [{ c: '!stats', pre: ['clear agent_02', 'tp agent_02 -6 -60 -6'] }, { c: '!inventory' }];
const PICK = process.argv[7] || 'main';
const SCRIPTS = PICK === 'smelt' ? { agent_01: A1_SMELT, agent_02: A2_SMELT }
    : PICK === 'smelt2' ? { agent_01: A1_SMELT2, agent_02: A2_SMELT2 }
    : PICK === 'off' ? { agent_01: A1_OFF, agent_02: A2_OFF } : { agent_01: A1, agent_02: A2 };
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
    convoDump.write(JSON.stringify({ t: ts(), agent, messages: msgs }) + '\n');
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
                return res.end(JSON.stringify({ object: 'list', data: [{ id: 'bench-qwen36', object: 'model' }, { id: 'text-embedding-nomic-embed-text-v1.5', object: 'model' }] }));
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
    for (const name of ['agent_01', 'agent_02']) {
        const p = JSON.parse(fs.readFileSync(path.join(BENCH, 'profiles/qwen36', name + '.json'), 'utf8'));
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
    const deadline = Date.now() + 40 * 60 * 1000;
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
