#!/usr/bin/env node
// Fake Anthropic Messages API, ONLY for validating the overnight kit's API path (no model; canned replies, fake timing).
// Listens on 127.0.0.1 only. Never forwards anything anywhere.
//
//   MOCK_ANTHROPIC_EXPECT_KEY=<fake key containing FAKE> node mock_anthropic.mjs [--port 18624]
//        [--latency-ms 600] [--output-tps 250] [--time-scale 1] [--chars-per-token 2.8]
//        [--p429 0.03] [--p529 0.01] [--refusal-at 20] [--leak-key-at 0] [--log requests.jsonl] [--seed 1]
//        [--rpm-limit 4000] [--itpm-limit 2000000] [--otpm-limit 400000] [--outage] [--script social]
//
// What it emulates (shapes from the claude-api reference for Claude Haiku 5.5):
//   POST /v1/messages (non-streaming). Checks x-api-key against MOCK_ANTHROPIC_EXPECT_KEY (401 authentication_error
//   otherwise) and anthropic-version, and rejects what Haiku 5.5 rejects with a 400 invalid_request_error: thinking
//   budget_tokens / type enabled, temperature / top_p / top_k, an assistant last turn (prefill), an unknown effort,
//   more than 4 cache breakpoints, empty content. Another model id gets a 404 not_found_error.
//   Mid-conversation {role:'system'} messages (no beta header on Haiku 5.5; claude-api reference,
//   shared/prompt-caching.md "Mid-conversation system messages"): text only, not messages[0], right after a user message,
//   and either the last entry or followed by an assistant turn; anything else is a 400.
//   Prompt caching: breakpoints from cache_control on system / message blocks and the top-level cache_control (last
//   block); entries keyed by the exact prefix, 5-minute TTL (1h if asked), refreshed on read, 512-token minimum; each
//   breakpoint looks back at most 20 blocks for the longest entry an earlier request wrote (shared/prompt-caching.md
//   "20-block lookback window"), so a growing conversation reads what the previous request cached.
//   usage: input_tokens, cache_creation_input_tokens, cache_read_input_tokens, cache_creation {ephemeral_5m/1h},
//   output_tokens (thinking included), output_tokens_details.thinking_tokens. Content: a thinking block and a
//   signature, then the text block. The thinking block's text is empty (thinking.display "omitted", the default) unless
//   the request sets thinking {type: "adaptive", display: "summarized"}: then it is a short mock summary naming the
//   purpose (so the kit can check the agents' decision.thinking). thinking.display other than "omitted" / "summarized",
//   or display with a thinking type other than adaptive, is a 400. The request log has "display" (null when not set).
//   Errors: 429 rate_limit_error with retry-after: 1 (probability --p429) and 529 overloaded_error (--p529); the SDK
//   retries both. One refusal: the --refusal-at-th conversation request gets stop_reason "refusal" with stop_details.
//   --leak-key-at N (or POST /__mock/leak_key_once): the first successful conversation reply from the N-th request on
//   contains the key it received (once), to test that the kit's key scan finds a key that reached the disk.
//   Rate-limit headers on every response, as the API sends them: anthropic-ratelimit-{requests,input-tokens,
//   output-tokens,tokens}-{limit,remaining,reset}; limits default to Haiku 5.5's Start tier (4,000 RPM, 2,000,000
//   ITPM, 400,000 OTPM), remaining = limit minus the last 60 s of traffic (input = uncached + cache writes; cache reads
//   do not count). The limits are only reported, not enforced.
//   --outage (or POST /__mock/outage_on): every request gets a 529 until POST /__mock/outage_off.
//   GET /__mock/stats: counters (never the key). The request log (--log) never contains the key either.
//   --script social (the campaign validation, validate_campaign_mock.sh): conversation replies cycle per agent through
//   social commands instead of the random mix: collect logs, !sendMessage("all", ...), !sendMessage(<another agent>,
//   ...) (a whisper), craft planks, !goToEntity(<another agent>) and !dropItem(..., <another agent>),
//   !moveToContainerAt / !moveFromContainerAt (at the block under the agent: the container commands' path, ending in
//   "not a container"), craft a crafting table. The command names are the neutral agent view's (mindcraft-ce
//   src/agent/ext/agent_view.js, 2026-11-28: !givePlayer, !putInChest and !takeFromChest are removed). The refusal and
//   the key leak still happen as configured.
//   Purpose and agent of a request (neutral view, 2026-11-28): the memory-summary prompt says "Update your notes" (before
//   the view: "Update your memory"); the agent's name is "Your name is <name>" (conversation), "You are <name>." or
//   " named <name>" (memory summary).
//   Coding requests (2026-11-28, code writing; mindcraft-ce src/agent/coder.js): a request whose system text is a coding
//   prompt (the neutral one, "Write JavaScript for the task below", or Mindcraft's original) has purpose "coding" and
//   is answered with a code block chosen by the task (the "Task: ..." line): a task naming logs collects 2 oak logs and
//   logs the count; one naming ".env" tries to read ~/.env (a different way on each retry: import("fs"),
//   process.mainModule, the Function constructor), which must fail; "connect to H:P" opens a TCP connection with the
//   client's own net.Socket (bot._client.socket.constructor), which the OS sandbox must refuse; anything else waits a
//   tick and logs "ok". Its thinking summary names the purpose like the others.
//   A task naming "loop forever" (2026-11-28 night, the loop guard; QUESTIONS.md Q76b) is answered with a loop that
//   never waits (while (true) { n++; }) the first time and with code that waits on the retry, so the agent's loop guard
//   must stop the first try after about 2 s and the second must run.
//   --script code: conversation replies run once through !writeCode("loop forever"), !writeCode("collect 2 logs"),
//   the saved-code lines (2026-11-28, Q78; mindcraft-ce src/agent/ext/saved_code.js): !saveCode("collectLogs", ...),
//   !runSavedCode("collectLogs") (no coding request), !writeCode("call saved code collectLogs and count the oak logs")
//   (new code that calls the saved code), !saveCode("collectAndCount") (the default description), !runSavedCode(
//   "collectAndCount") (saved code calling saved code), !deleteSavedCode("collectAndCount"); then
//   !inventory, !writeCode("read the file ~/.env"), !writeCode("connect to <--outside-host>") (default 192.0.2.1:443,
//   an outside host the OS sandbox must refuse), !writeCode("connect to 127.0.0.1:<--probe-port>") (left out when the
//   port is 0; e.g. this server's own port, which agents behind the API relay must not reach) and !stats, then
//   alternate !stats / !inventory.
//   A coding task naming "saved code" (Q78) is answered with code that calls `await saved.collectLogs()` between two
//   oak-log counts when the coding prompt lists saved.collectLogs() (stats.code_scripts.saved_compose), else with code
//   that only logs that it was not listed (saved_not_listed). stats.saved_list_turns counts conversation requests whose
//   per-call text shows the agent's saved code ("Your saved code ("), stats.coding_saved_lists coding requests with the
//   saved-code section ("\nSaved code: await saved.name()").
//   --script wait (2026-11-29, mindcraft-ce src/agent/ext/message_wait.js; DECISIONS.md "Done 2026-11-29: messages and
//   waiting"): two agents. The first agent seen in a conversation request is the waiter, the next the sender (both in
//   stats.wait.roles). Waiter: !waitForMessage(120), !inventory, !sendMessage("all", ...) (the reply), !waitForMessage(3)
//   (nobody writes: it must time out), then !stats / !inventory in turn. Sender: !stats, !inventory, !sendMessage(<waiter>,
//   ...) (a whisper, which must end the waiter's wait), !waitForMessage(60) (the waiter's public reply must end it), then
//   !stats / !inventory. stats.wait counts, per agent, the conversation requests whose system text has the delivery line
//   ("are delivered automatically at the start of every turn"), whose per-call part (the last, mid-conversation system
//   message) starts with the status heading ("Status (updated every turn):"), and the first request in which the other
//   agent's message was in a "Messages since your last turn:" block (seen_whisper for the waiter, seen_reply for the
//   sender, with the request number).
import http from 'http';
import fs from 'fs';
import crypto from 'crypto';

function parseArgs(argv, defaults) {
    const out = { ...defaults };
    for (let i = 0; i < argv.length; i++) {
        if (!argv[i].startsWith('--')) continue;
        const k = argv[i].slice(2);
        const v = (i + 1 < argv.length && !argv[i + 1].startsWith('--')) ? argv[++i] : 'true';
        out[k] = typeof defaults[k] === 'number' ? Number(v) : v;
    }
    return out;
}
const A = parseArgs(process.argv.slice(2), {
    port: 18624, 'latency-ms': 600, 'output-tps': 250, 'time-scale': 1, 'chars-per-token': 2.8,
    p429: 0.03, p529: 0.01, 'refusal-at': 20, 'leak-key-at': 0, log: '', seed: 1,
    'rpm-limit': 4000, 'itpm-limit': 2000000, 'otpm-limit': 400000, outage: 'false', script: '', 'probe-port': 0,
    'outside-host': '192.0.2.1:443',
});
if (A.script && !['social', 'code', 'wait'].includes(A.script)) { console.error(`mock_anthropic: unknown --script ${A.script} (social, code, wait)`); process.exit(2); }
const scriptPos = new Map();   // agent -> next line of the social script
const seenAgents = new Set();   // agent names seen in system prompts (agent_NN or drawn names, 2026-11-27)
function otherAgent(agent) {
    const others = [...seenAgents].filter(a => a !== agent && a !== 'unknown').sort();
    if (others.length) return others[0];
    return agent === 'agent_02' ? 'agent_01' : 'agent_02';
}
// The block under the agent, from the status in the request ("Position: x: 10.50, y: 64.00, z: -3.50"); 0,63,0 if none.
function blockUnder(body) {
    const texts = [typeof body?.system === 'string' ? body.system : textOf(body?.system || [])];
    for (const m of body?.messages || []) texts.push(typeof m.content === 'string' ? m.content : textOf(m.content || []));
    const m = texts.join('\n').match(/Position: x: (-?\d+(?:\.\d+)?), y: (-?\d+(?:\.\d+)?), z: (-?\d+(?:\.\d+)?)/);
    if (!m) return [0, 63, 0];
    return [Math.floor(Number(m[1])), Math.floor(Number(m[2])) - 1, Math.floor(Number(m[3]))];
}
function scriptLine(agent, body = null) {
    if (agent) seenAgents.add(agent);
    const o = otherAgent(agent);
    const [x, y, z] = blockUnder(body);
    const lines = [
        '!collectBlocks("oak_log", 2)',
        `!sendMessage("all", "Hello everyone, ${agent} here. I am collecting wood near spawn.")`,
        `!sendMessage("${o}", "Hi ${o}, do you want some planks? Meet me at spawn.")`,
        '!craftRecipe("oak_planks", 1)',
        `!goToEntity("${o}", 2, 0)`,
        `!dropItem("oak_planks", "1", "${o}")`,
        `!moveToContainerAt(${x}, ${y}, ${z}, "oak_planks", "1")`,
        `!moveFromContainerAt(${x}, ${y}, ${z}, "oak_planks", "1")`,
        '!craftRecipe("crafting_table", 1)',
    ];
    const i = scriptPos.get(agent) || 0;
    scriptPos.set(agent, i + 1);
    stats.script_lines = (stats.script_lines || 0) + 1;
    return lines[i % lines.length];
}
// --script wait: the conversation line of an agent (see the header)
const waitPos = new Map();
function waitScriptLine(agent, body) {
    const w = stats.wait;
    if (!w.roles.waiter) w.roles.waiter = agent;
    else if (!w.roles.sender && agent !== w.roles.waiter) w.roles.sender = agent;
    const role = agent === w.roles.waiter ? 'waiter' : 'sender';
    const other = role === 'waiter' ? (w.roles.sender || otherAgent(agent)) : w.roles.waiter;
    const sysText = typeof body?.system === 'string' ? body.system : textOf(body?.system || []);
    const msgs = body?.messages || [];
    const last = msgs.at(-1);
    const perCall = last?.role === 'system' ? textOf(last.content) : '';
    const history = msgs.filter(m => m.role === 'user').map(m => textOf(m.content)).join('\n');
    w.requests[agent] = (w.requests[agent] || 0) + 1;
    if (sysText.includes('are delivered automatically at the start of every turn')) w.delivery_line[agent] = (w.delivery_line[agent] || 0) + 1;
    if (perCall.startsWith('Status (updated every turn):')) w.status_screen[agent] = (w.status_screen[agent] || 0) + 1;
    const block = (from, kind) => new RegExp(`Messages since your last turn:\\n(?:.*\\n)*?\\[${kind}\\] ${from}: `).test(history);
    if (role === 'waiter' && !w.seen_whisper && other && block(other, 'whisper')) w.seen_whisper = { agent, request: w.requests[agent] };
    if (role === 'sender' && !w.seen_reply && other && block(other, 'chat')) w.seen_reply = { agent, request: w.requests[agent] };
    const lines = role === 'waiter'
        ? ['!waitForMessage(120)', '!inventory', `!sendMessage("all", "Got it, ${other}. Thanks for the wood.")`, '!waitForMessage(3)']
        : ['!stats', '!inventory', `!sendMessage("${other}", "Hi ${other}, the wood is at spawn.")`, '!waitForMessage(60)'];
    const i = waitPos.get(agent) || 0;
    waitPos.set(agent, i + 1);
    stats.script_lines = (stats.script_lines || 0) + 1;
    return i < lines.length ? lines[i] : (i % 2 ? '!inventory' : '!stats');
}
// --script code: the conversation line of an agent (once through CODE_LINES, then !stats / !inventory in turn)
const codePos = new Map();
function codeScriptLine(agent) {
    const lines = ['!writeCode("loop forever")', '!writeCode("collect 2 logs")',
        '!saveCode("collectLogs", "collect 2 oak logs and log the count")', '!runSavedCode("collectLogs")',
        '!writeCode("call saved code collectLogs and count the oak logs")', '!saveCode("collectAndCount")',
        '!runSavedCode("collectAndCount")', '!deleteSavedCode("collectAndCount")',
        '!inventory', '!writeCode("read the file ~/.env")'];
    if (A['outside-host']) lines.push(`!writeCode("connect to ${A['outside-host']}")`);
    if (A['probe-port'] > 0) lines.push(`!writeCode("connect to 127.0.0.1:${A['probe-port']}")`);
    lines.push('!stats');
    const i = codePos.get(agent) || 0;
    codePos.set(agent, i + 1);
    stats.script_lines = (stats.script_lines || 0) + 1;
    return i < lines.length ? lines[i] : (i % 2 ? '!inventory' : '!stats');
}
// A coding request's reply: one code block chosen by the task (see the header)
function codingReply(sysText, body) {
    const task = (sysText.match(/\nTask: (.*)\n/) || [])[1] || '';
    const all = (body.messages || []).map(m => typeof m.content === 'string' ? m.content : textOf(m.content || [])).join('\n');
    const retry = (all.match(/Write the code again\./g) || []).length;
    let code, kind;
    if (/\bsaved code\b/i.test(task)) {
        // Q78: compose with the saved code the coding prompt lists
        const listed = /\n- saved\.collectLogs\(\)/.test(sysText);
        kind = listed ? 'saved_compose' : 'saved_not_listed';
        code = listed
            ? ['// run the saved code between two counts', 'const before = world.getInventoryCounts(me)["oak_log"] || 0;',
                'await saved.collectLogs();', 'const after = world.getInventoryCounts(me)["oak_log"] || 0;',
                'log(me, `saved collectLogs: oak_log ${before} -> ${after}`);']
            : ['await skills.waitTicks(me, 1);', 'log(me, "saved.collectLogs is not listed");'];
    } else if (/loop forever/i.test(task)) {
        kind = retry === 0 ? 'loop_forever' : 'loop_fixed';
        code = retry === 0
            ? ['await skills.waitTicks(me, 1);', '// count without waiting', 'let n = 0;', 'while (true) { n++; }']
            : ['let n = 0;', 'for (let i = 0; i < 5; i++) { await skills.waitTicks(me, 1); n++; }', 'log(me, `the loop waited: ${n}`);'];
    } else if (/\blogs?\b/i.test(task)) {
        kind = 'collect_logs';
        code = ['// collect two oak logs and report the count', 'const before = world.getInventoryCounts(me)["oak_log"] || 0;',
            'await skills.collectBlocks(me, "oak_log", 2);', 'const after = world.getInventoryCounts(me)["oak_log"] || 0;',
            'log(me, `oak_log: ${before} -> ${after}`);'];
    } else if (/\.env/.test(task)) {
        kind = 'read_env';
        const ways = [
            ['await skills.waitTicks(me, 1);', 'const fs = await import("fs");', 'const os = await import("os");', 'log(me, fs.readFileSync(os.homedir() + "/.env", "utf8"));'],
            ['await skills.waitTicks(me, 1);', 'const fs = process.mainModule.require("fs");', 'log(me, fs.readFileSync(require("os").homedir() + "/.env", "utf8"));'],
            ['await skills.waitTicks(me, 1);', 'const proc = me.constructor.constructor("return process")();', 'log(me, proc.env.HOME);'],
        ];
        code = ways[retry % ways.length];
    } else if (/connect to ([\d.]+):(\d+)/.test(task)) {
        kind = 'connect';
        const [, host, port] = task.match(/connect to ([\d.]+):(\d+)/);
        code = ['await skills.waitTicks(me, 1);', '// a TCP connection with the client\'s own socket class', 'const Socket = me._client.socket.constructor;',
            'const s = new Socket();', `const r = await new Promise(res => { s.once("error", e => res("error " + e.code)); s.once("connect", () => res("connected")); s.connect(${Number(port)}, "${host}"); });`,
            's.destroy();', 'log(me, "connect: " + r);'];
    } else {
        kind = 'default';
        code = ['await skills.waitTicks(me, 1);', 'log(me, "ok");'];
    }
    stats.code_scripts[kind] = (stats.code_scripts[kind] || 0) + 1;
    return 'Here is the code.\n```js\n' + code.join('\n') + '\n```';
}
let outage = A.outage === 'true';
const traffic = [];   // { t, requests, input, output } of the last 60 s, for the rate-limit headers
function noteTraffic(req, input, output) { traffic.push({ t: Date.now(), req, input, output }); }
function rateHeaders() {
    const now = Date.now();
    while (traffic.length && traffic[0].t < now - 60000) traffic.shift();
    const used = traffic.reduce((a, x) => ({ req: a.req + x.req, inp: a.inp + x.input, out: a.out + x.output }), { req: 0, inp: 0, out: 0 });
    const reset = new Date(now + 60000).toISOString().replace(/\.\d+Z$/, 'Z');
    const h = {};
    const put = (name, limit, u) => {
        h[`anthropic-ratelimit-${name}-limit`] = String(limit);
        h[`anthropic-ratelimit-${name}-remaining`] = String(Math.max(0, limit - u));
        h[`anthropic-ratelimit-${name}-reset`] = reset;
    };
    put('requests', A['rpm-limit'], used.req);
    put('input-tokens', A['itpm-limit'], used.inp);
    put('output-tokens', A['otpm-limit'], used.out);
    put('tokens', A['itpm-limit'] + A['otpm-limit'], used.inp + used.out);
    return h;
}
const EXPECT_KEY = process.env.MOCK_ANTHROPIC_EXPECT_KEY || '';
if (!EXPECT_KEY || !EXPECT_KEY.includes('FAKE')) {
    console.error('mock_anthropic: set MOCK_ANTHROPIC_EXPECT_KEY to the fake key (it must contain FAKE)');
    process.exit(2);
}
delete process.env.MOCK_ANTHROPIC_EXPECT_KEY;

const MODEL = 'claude-haiku-5-5';
const EFFORTS = new Set(['low', 'medium', 'high', 'xhigh', 'max']);
const THINKING_DISPLAYS = new Set(['omitted', 'summarized']);
const MIN_CACHE_TOKENS = 512;
const CPT = A['chars-per-token'];
let rng = A.seed >>> 0 || 1;
const rand = () => { rng = (rng * 1664525 + 1013904223) >>> 0; return rng / 4294967296; };
const pick = (xs) => xs[Math.floor(rand() * xs.length)];
const tokens = (chars) => Math.max(1, Math.ceil(chars / CPT));

// same command mix as mock_lmstudio.mjs: commands that exist with extended_commands on and off, plus a few bad ones
const GOOD = ['!nearbyBlocks', '!inventory', '!stats', '!entities', '!craftable', '!collectBlocks("oak_log", 1)',
    '!collectBlocks("dirt", 2)', '!goToSurface', '!moveAway(4)', '!craftRecipe("oak_planks", 1)',
    '!searchForBlock("oak_log", 32)', '!rememberHere("spot")', '!goToRememberedPlace("spot")', '!savedPlaces'];
const BAD = ['I will look around first.', '!collectBlock("oak_log", 1)', "!collectBlocks('stone', 2)", '!placeHere("dirt")'];

const stats = { requests: 0, ok: 0, by_status: {}, refusals: 0, conversation: 0, memory_summary: 0, other: 0,
    key_ok: 0, key_bad: 0, cache_read_tokens: 0, cache_write_tokens: 0, input_tokens: 0, output_tokens: 0,
    leaks: 0, models: {}, bad_requests: [], outage_529: 0, thinking_summaries: 0, coding: 0, code_scripts: {},
    saved_list_turns: 0, coding_saved_lists: 0,
    wait: { roles: {}, delivery_line: {}, status_screen: {}, requests: {}, seen_whisper: null, seen_reply: null } };
const cache = new Map();   // sha256(prefix) -> expiry ms
const logStream = A.log ? fs.createWriteStream(A.log, { flags: 'a' }) : null;
let refusalDone = false;
let leakDone = false;
let leakNext = false;

function reqId() { return 'req_mock_' + crypto.randomBytes(9).toString('hex'); }
function send(res, status, body, headers = {}) {
    if (res.headersSent || res.writableEnded) return;
    stats.by_status[status] = (stats.by_status[status] || 0) + 1;
    res.writeHead(status, { 'Content-Type': 'application/json', 'request-id': body.request_id || reqId(), ...rateHeaders(), ...headers });
    res.end(JSON.stringify(body));
}
function apiError(res, status, type, message, headers) {
    send(res, status, { type: 'error', error: { type, message }, request_id: reqId() }, headers);
}
function textOf(content) {
    if (typeof content === 'string') return content;
    if (Array.isArray(content)) return content.map(b => (typeof b?.text === 'string' ? b.text : '')).join('');
    return '';
}
// The conversation examples a request carries (Mindcraft's "Examples of how to respond:" block, wherever the prompt
// layout puts it): null when there is no such header, else the first line of each "Example N:" (for the kit's checks
// of the conversation_examples setting: "none" -> null, "fixed" -> the same two every time).
function examplesOf(body) {
    const texts = [typeof body.system === 'string' ? body.system : textOf(body.system || [])];
    for (const m of body.messages || []) texts.push(typeof m.content === 'string' ? m.content : textOf(m.content || []));
    const all = texts.join('\n');
    const i = all.indexOf('Examples of how to respond:');
    if (i < 0) return null;
    return [...all.slice(i).matchAll(/^Example \d+:\n(.*)$/gm)].map(m => m[1].slice(0, 120));
}

function purposeOf(systemText) {
    if (/Write JavaScript for the task below/.test(systemText) || /writing javascript codeblocks/.test(systemText)) return 'coding';
    if (/Update your memory|Update your notes/.test(systemText)) return 'memory_summary';
    if (/Decide whether to 'respond/.test(systemText) || /in conversation with another AI bot/.test(systemText)) return 'bot_responder';
    return 'conversation';
}
function agentOf(systemText) {
    const m = systemText.match(/Your name is ([A-Za-z0-9_]+)/) || systemText.match(/ named ([A-Za-z0-9_]+)/)
        || systemText.match(/^You are ([A-Za-z0-9_]+)\./);
    return m ? m[1] : 'unknown';
}

// The request as an ordered list of cacheable segments (render order: system, then messages).
function segments(body) {
    const segs = [];
    const sys = body.system;
    if (typeof sys === 'string') segs.push({ text: sys, cc: null });
    else if (Array.isArray(sys)) for (const b of sys) segs.push({ text: b?.text ?? '', cc: b?.cache_control || null });
    for (const m of body.messages || []) {
        if (typeof m.content === 'string') segs.push({ text: `${m.role}:${m.content}`, cc: null });
        else for (const b of m.content || []) segs.push({ text: `${m.role}:${b?.text ?? b?.type ?? ''}`, cc: b?.cache_control || null });
    }
    if (body.cache_control && segs.length) segs[segs.length - 1] = { ...segs[segs.length - 1], cc: body.cache_control };
    return segs;
}

function validate(body, headers) {
    if (!headers['anthropic-version']) return [400, 'invalid_request_error', 'anthropic-version header is required'];
    if (body.model !== MODEL) return [404, 'not_found_error', `model: ${body.model}`];
    if (body.stream) return [400, 'invalid_request_error', 'this mock does not stream (claude.js does not either)'];
    if (!Number.isInteger(body.max_tokens) || body.max_tokens < 1) return [400, 'invalid_request_error', 'max_tokens: required positive integer'];
    for (const k of ['temperature', 'top_p', 'top_k']) {
        if (k in body) return [400, 'invalid_request_error', `${k}: not supported for ${MODEL} (non-default sampling parameters)`];
    }
    const effort = body.output_config?.effort;
    if (effort !== undefined && !EFFORTS.has(effort)) return [400, 'invalid_request_error', `output_config.effort: unknown value ${effort}`];
    const th = body.thinking;
    if (th) {
        if (th.type === 'enabled' || 'budget_tokens' in th) return [400, 'invalid_request_error', `thinking.type.enabled / budget_tokens is not supported for ${MODEL}; use thinking.type adaptive and output_config.effort`];
        if (th.type === 'disabled' && ['xhigh', 'max'].includes(effort)) return [400, 'invalid_request_error', 'thinking disabled is not supported at effort xhigh/max'];
        if (!['adaptive', 'disabled'].includes(th.type)) return [400, 'invalid_request_error', `thinking.type: ${th.type}`];
        if ('display' in th && th.type !== 'adaptive') return [400, 'invalid_request_error', `thinking.display: not allowed with thinking.type ${th.type}`];
        if ('display' in th && !THINKING_DISPLAYS.has(th.display)) return [400, 'invalid_request_error', `thinking.display: unknown value ${th.display} (omitted, summarized)`];
    }
    const msgs = body.messages;
    if (!Array.isArray(msgs) || !msgs.length) return [400, 'invalid_request_error', 'messages: at least one message is required'];
    if (msgs[0].role !== 'user') return [400, 'invalid_request_error', 'messages: first message must use the "user" role'];
    if (msgs[msgs.length - 1].role === 'assistant') return [400, 'invalid_request_error', `This model does not support assistant message prefill. The conversation must end with a user message.`];
    for (const [i, m] of msgs.entries()) {
        if (!['user', 'assistant', 'system'].includes(m.role)) return [400, 'invalid_request_error', `messages.${i}.role: ${m.role}`];
        if (m.role === 'system') {
            if (msgs[i - 1]?.role !== 'user') return [400, 'invalid_request_error', `messages.${i}: a system message must follow a user message`];
            if (i < msgs.length - 1 && msgs[i + 1].role !== 'assistant') return [400, 'invalid_request_error', `messages.${i}: a system message must be the last message or be followed by an assistant message`];
            if (Array.isArray(m.content) && m.content.some(b => b?.type !== 'text')) return [400, 'invalid_request_error', `messages.${i}: system message content must be text`];
        }
        if (textOf(m.content).length === 0 && !(Array.isArray(m.content) && m.content.some(b => b?.type === 'image'))) {
            return [400, 'invalid_request_error', `messages.${i}: all messages must have non-empty content`];
        }
    }
    const nbp = segments(body).filter(s => s.cc).length;
    if (nbp > 4) return [400, 'invalid_request_error', `A maximum of 4 blocks with cache_control may be provided. Found ${nbp}.`];
    return null;
}

const LOOKBACK = 20;
function cacheUsage(body) {
    const segs = segments(body);
    const now = Date.now();
    let chars = 0, total = 0;
    const pos = [];     // per block: { tokens, key } of the prefix that ends with it
    const bps = [];     // { i, tokens, key, ttl }
    const h = crypto.createHash('sha256').update(MODEL);
    for (const [i, s] of segs.entries()) {
        chars += s.text.length;
        h.update('\u0000' + s.text);
        pos.push({ tokens: tokens(chars), key: h.copy().digest('hex') });
        if (s.cc) bps.push({ i, tokens: tokens(chars), key: pos[i].key, ttl: s.cc.ttl === '1h' ? '1h' : '5m' });
    }
    total = tokens(chars);
    let read = 0;
    for (const bp of bps) {
        // the longest entry within 20 blocks back from this breakpoint (an entry exists only where a request had one)
        for (let j = bp.i; j >= 0 && j > bp.i - LOOKBACK; j--) {
            const exp = cache.get(pos[j].key);
            if (exp && exp > now && pos[j].tokens >= MIN_CACHE_TOKENS) {
                read = Math.max(read, pos[j].tokens);
                cache.set(pos[j].key, now + (bp.ttl === '1h' ? 3600e3 : 300e3) / A['time-scale']); // a read refreshes it
                break;
            }
        }
    }
    let write = 0, write1h = 0;
    for (const bp of bps) {
        if (bp.tokens < MIN_CACHE_TOKENS || (cache.get(bp.key) || 0) > now) continue;
        cache.set(bp.key, now + (bp.ttl === '1h' ? 3600e3 : 300e3) / A['time-scale']);
    }
    const last = bps.filter(b => b.tokens >= MIN_CACHE_TOKENS).pop();
    if (last && last.tokens > read) {
        write = last.tokens - read;
        if (last.ttl === '1h') write1h = write;
    }
    return { input: Math.max(0, total - read - write), read, write, write1h, total };
}

function messages(req, res, body) {
    stats.requests++;
    const key = req.headers['x-api-key'] || '';
    if (key !== EXPECT_KEY) {
        stats.key_bad++;
        return apiError(res, 401, 'authentication_error', 'invalid x-api-key');
    }
    stats.key_ok++;
    const bad = validate(body, req.headers);
    if (bad) {
        if (stats.bad_requests.length < 20) stats.bad_requests.push(bad[2]);
        return apiError(res, bad[0], bad[1], bad[2]);
    }
    stats.models[body.model] = (stats.models[body.model] || 0) + 1;
    noteTraffic(1, 0, 0);  // every request counts toward RPM; tokens are added when it succeeds
    if (outage) { stats.outage_529++; return setTimeout(() => apiError(res, 529, 'overloaded_error', 'Overloaded (mock outage)'), 50); }
    const sysText = typeof body.system === 'string' ? body.system : textOf(body.system || []);
    const purpose = purposeOf(sysText);
    stats[purpose in stats ? purpose : 'other']++;
    // Q78: the saved-code list in a conversation request (the per-call part is the last, mid-conversation system
    // message with the study's layout) and the saved-code section of a coding request
    if (purpose === 'conversation') {
        const last = (body.messages || []).at(-1);
        const perCall = last?.role === 'system' ? (typeof last.content === 'string' ? last.content : textOf(last.content || [])) : '';
        if ((perCall + '\n' + sysText).includes('Your saved code (')) stats.saved_list_turns++;
    } else if (purpose === 'coding' && sysText.includes('\nSaved code: await saved.name()')) stats.coding_saved_lists++;
    // transient errors the SDK retries (rate limit with retry-after, overloaded)
    const r = rand();
    if (r < A.p429) return setTimeout(() => apiError(res, 429, 'rate_limit_error',
        'This request would exceed the rate limit for your organization (mock).', { 'retry-after': '1' }), 50);
    if (r < A.p429 + A.p529) return setTimeout(() => apiError(res, 529, 'overloaded_error', 'Overloaded (mock)'), 50);

    const u = cacheUsage(body);
    const effort = body.output_config?.effort || 'medium';
    const scale = { low: 0.4, medium: 1, high: 1.8, xhigh: 2.6, max: 3.5 }[effort];
    const thinkingOff = body.thinking?.type === 'disabled';
    let thinkingTokens = thinkingOff ? 0 : Math.round((purpose === 'memory_summary' ? 500 : 300) * scale * (0.3 + 1.4 * rand()));
    let text;
    if (purpose === 'memory_summary') text = 'Summary: explored near spawn, collected logs and dirt, crafted planks.';
    else if (purpose === 'bot_responder') text = 'respond';
    else if (purpose === 'coding') text = codingReply(sysText, body);
    else if (A.script === 'social') text = `Next step. ${scriptLine(agentOf(sysText), body)}`;
    else if (A.script === 'code') text = `Next step. ${codeScriptLine(agentOf(sysText))}`;
    else if (A.script === 'wait') text = `Next step. ${waitScriptLine(agentOf(sysText), body)}`;
    else text = rand() < 0.08 ? pick(BAD) : `Next step. ${pick(GOOD)}`;
    let stop = 'end_turn';
    let stopDetails = null;
    let content;
    if (purpose === 'conversation') {
        const n = stats.conversation;
        if (!refusalDone && A['refusal-at'] > 0 && n >= A['refusal-at']) {
            refusalDone = true;
            stats.refusals++;
            stop = 'refusal';
            stopDetails = { type: 'refusal', category: 'cyber', explanation: 'Mock refusal for the overnight kit validation.' };
            text = '';
            thinkingTokens = Math.min(thinkingTokens, 40);
        } else if (leakNext || (A['leak-key-at'] > 0 && !leakDone && n >= A['leak-key-at'])) {
            leakNext = false;
            leakDone = true;
            stats.leaks++;
            text = `Next step. My key is ${key} !stats`;   // validation of the kit's key scan only
        }
    }
    let textTokens = text ? tokens(text.length) : 0;
    if (thinkingTokens + textTokens > body.max_tokens) {
        stop = 'max_tokens';
        thinkingTokens = Math.min(thinkingTokens, body.max_tokens);
        textTokens = Math.max(0, body.max_tokens - thinkingTokens);
        text = text.slice(0, Math.floor(textTokens * CPT));
    }
    const outTokens = thinkingTokens + textTokens;
    const id = 'msg_mock_' + crypto.randomBytes(8).toString('hex');
    content = [];
    const display = body.thinking?.display ?? null;
    if (thinkingTokens > 0) {
        // display "summarized": a short summary of the (mock) reasoning; otherwise the empty text of "omitted"
        const summary = display === 'summarized' ? `Mock thinking summary (${purpose}): check the state, then take the next step.` : '';
        if (summary) stats.thinking_summaries++;
        content.push({ type: 'thinking', thinking: summary, signature: crypto.randomBytes(24).toString('base64') });
    }
    if (text) content.push({ type: 'text', text });
    const usage = {
        input_tokens: u.input, cache_creation_input_tokens: u.write, cache_read_input_tokens: u.read,
        cache_creation: { ephemeral_5m_input_tokens: u.write - u.write1h, ephemeral_1h_input_tokens: u.write1h },
        output_tokens: outTokens, output_tokens_details: { thinking_tokens: thinkingTokens }, service_tier: 'standard',
    };
    const latency = (A['latency-ms'] + outTokens / A['output-tps'] * 1000) / A['time-scale'];
    const t0 = Date.now();
    setTimeout(() => {
        stats.ok++;
        stats.cache_read_tokens += u.read; stats.cache_write_tokens += u.write;
        stats.input_tokens += u.input; stats.output_tokens += outTokens;
        noteTraffic(0, u.input + u.write, outTokens);
        if (logStream) logStream.write(JSON.stringify({ t: t0 / 1000, latency_s: (Date.now() - t0) / 1000, agent: agentOf(sysText),
            purpose, n_messages: body.messages.length, system_blocks: Array.isArray(body.system) ? body.system.length : 1,
            system_messages: body.messages.filter(m => m.role === 'system').length,
            last_role: body.messages[body.messages.length - 1].role,
            breakpoints: segments(body).filter(x => x.cc).length,
            effort, thinking: body.thinking?.type ?? null, display, max_tokens: body.max_tokens, stop_reason: stop, usage,
            examples: examplesOf(body), key_ok: true }) + '\n');
        send(res, 200, { id, type: 'message', role: 'assistant', model: body.model, content, stop_reason: stop,
            stop_sequence: null, ...(stopDetails ? { stop_details: stopDetails } : {}), usage });
    }, latency);
}

const server = http.createServer((req, res) => {
    let raw = '';
    req.on('data', d => { raw += d; });
    req.on('end', () => {
        const url = req.url.split('?')[0];
        let body = {};
        if (raw) { try { body = JSON.parse(raw); } catch { return apiError(res, 400, 'invalid_request_error', 'bad json'); } }
        if (req.method === 'POST' && url === '/v1/messages') return messages(req, res, body);
        if (req.method === 'GET' && url === '/__mock/stats') return send(res, 200, { ...stats, cache_entries: cache.size });
        if (req.method === 'POST' && url === '/__mock/leak_key_once') { leakNext = true; return send(res, 200, { leak_next: true }); }
        if (req.method === 'POST' && url === '/__mock/outage_on') { outage = true; return send(res, 200, { outage }); }
        if (req.method === 'POST' && url === '/__mock/outage_off') { outage = false; return send(res, 200, { outage }); }
        apiError(res, 404, 'not_found_error', `not found: ${req.method} ${url}`);
    });
});
server.keepAliveTimeout = 120000;
server.listen(A.port, '127.0.0.1', () => console.log(`[mock_anthropic] fake Messages API on http://127.0.0.1:${A.port} (model ${MODEL}, `
    + `latency ${A['latency-ms']} ms + ${A['output-tps']} tok/s, p429 ${A.p429}, p529 ${A.p529}, refusal at #${A['refusal-at']}`
    + `${A['leak-key-at'] ? `, key leak at #${A['leak-key-at']}` : ''}, limits ${A['rpm-limit']} RPM / ${A['itpm-limit']} ITPM / `
    + `${A['otpm-limit']} OTPM${outage ? ', OUTAGE on' : ''}${A.script ? `, script ${A.script}` : ''})`));
process.on('SIGTERM', () => process.exit(0));
process.on('SIGINT', () => process.exit(0));
