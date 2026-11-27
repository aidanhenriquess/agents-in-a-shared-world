#!/usr/bin/env node
// Mock of LM Studio, ONLY for validating the overnight kit end to end (no model; canned replies, fake timing).
//
//   node mock_lmstudio.mjs [--port 18622] [--parallel 10] [--prefill-tps 4000] [--decode-tps 300] [--time-scale 1]
//        [--reasoning-tokens 120] [--summary-reasoning-tokens 300] [--bad-reply-prob 0.08] [--load-ms 300] [--batch-exp 0.6]
//        [--log requests.jsonl] [--events events.jsonl] [--seed 1]
//
// What it emulates:
//   OpenAI API      GET /v1/models, POST /v1/chat/completions (stream or not), POST /v1/embeddings
//   LM Studio REST  GET /api/v0/models, GET /api/v1/models, POST /api/v1/models/load (strict body, like 0.4.28),
//                   POST /api/v1/models/unload
//   admin (fake_lms) POST /__mock/load, POST /__mock/unload, GET /__mock/ps, POST /__mock/crash, GET /__mock/events
// A request for an identifier that is not loaded gets an LM Studio-like "No models loaded" error, so the kit's
// load/unload flow and run_health.py's "model died" check are exercised. /__mock/crash unloads every LLM and fails
// in-flight requests with "The model has crashed", like the MLX crash seen on 2026-11-10.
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
    port: 18622, parallel: 10, 'prefill-tps': 4000, 'decode-tps': 300, 'time-scale': 1,
    'reasoning-tokens': 120, 'summary-reasoning-tokens': 300, 'bad-reply-prob': 0.08, 'load-ms': 300, 'batch-exp': 0.6,
    'chars-per-token': 3.6, 'embed-ms': 5, log: '', events: '', seed: 1,
});
const CPT = A['chars-per-token'];
let rng = A.seed >>> 0 || 1;
const rand = () => { rng = (rng * 1664525 + 1013904223) >>> 0; return rng / 4294967296; };
const pick = (xs) => xs[Math.floor(rand() * xs.length)];

const CATALOG = {
    'qwen3.6-35b-a3b-mlx': { type: 'llm', path: 'mc-bench/Qwen3.6-35B-A3B-MLX-4bit-fp16', maxContextLength: 262144 },
    'andy-4.2': { type: 'llm', path: 'Mindcraft-CE/Andy-4.2-GGUF/andy-4.2.q8_0.gguf', maxContextLength: 262144 },
    'text-embedding-nomic-embed-text-v1.5': { type: 'embedding', path: 'nomic-ai/nomic-embed-text-v1.5-GGUF/nomic-embed-text-v1.5.Q4_K_M.gguf', maxContextLength: 2048 },
};
// Keys LM Studio 0.4.28's REST load accepts (restfulApiModelLoadRequestSchema); anything else is a 400, as there.
const REST_LOAD_KEYS = new Set(['model', 'echo_load_config', 'context_length', 'eval_batch_size', 'physical_batch_size',
    'parallel', 'flash_attention', 'lazy_mode', 'context_checkpoints', 'reasoning_budget_message', 'speculative_draft_mtp',
    'speculative_draft_simple', 'speculative_draft_model', 'speculative_draft_max_tokens', 'speculative_draft_min_tokens',
    'speculative_draft_min_continue_probability', 'num_experts', 'offload_kv_cache_to_gpu', 'prompt_template', 'ttl_seconds']);

// Commands that exist with extended_commands on AND off, plus a few replies that must fail to parse
// (no command, unknown name, single quotes, a command removed with the flag on).
const GOOD = ['!nearbyBlocks', '!inventory', '!stats', '!entities', '!craftable', '!collectBlocks("oak_log", 1)',
    '!collectBlocks("dirt", 2)', '!goToSurface', '!moveAway(4)', '!craftRecipe("oak_planks", 1)',
    '!searchForBlock("oak_log", 32)', '!rememberHere("spot")', '!goToRememberedPlace("spot")', '!savedPlaces'];
const BAD = ['I will look around first.', '!collectBlock("oak_log", 1)', "!collectBlocks('stone', 2)", '!placeHere("dirt")'];
const WORDS = 'look at the stats and inventory then decide on the next command that moves toward more resources'.split(' ');

const loaded = new Map();   // identifier -> instance
const events = [];
const stats = { chat: 0, embeddings: 0, done: 0, aborted: 0, errors: 0, crashed: 0, requests: 0, by_path: {} }; // requests: every HTTP request but GET /stats
const logStream = A.log ? fs.createWriteStream(A.log, { flags: 'a' }) : null;
const evStream = A.events ? fs.createWriteStream(A.events, { flags: 'a' }) : null;
function event(kind, data) {
    const e = { t: Date.now() / 1000, kind, ...data };
    events.push(e); if (events.length > 2000) events.shift();
    if (evStream) evStream.write(JSON.stringify(e) + '\n');
    console.log(`[mock] ${kind} ${JSON.stringify(data)}`);
}

function findInstance(name, type) {
    if (loaded.has(name)) { const i = loaded.get(name); return (!type || i.type === type) ? i : null; }
    const byKey = [...loaded.values()].filter(i => i.modelKey === name && (!type || i.type === type));
    return byKey.length === 1 ? byKey[0] : null;
}
function loadInstance({ key, identifier, context_length, parallel, via, config }) {
    const cat = CATALOG[key] || Object.entries(CATALOG).find(([, c]) => c.path === key)?.[1];
    const modelKey = CATALOG[key] ? key : Object.keys(CATALOG).find(k => CATALOG[k].path === key);
    if (!cat) return { status: 404, body: { error: { message: `Model not found: ${key}` } } };
    let id = identifier || modelKey;
    if (loaded.has(id)) {
        if (identifier) return { status: 409, body: { error: { message: `Identifier already in use: ${id}` } } };
        let n = 2; while (loaded.has(`${modelKey}:${n}`)) n++; id = `${modelKey}:${n}`;
    }
    const inst = {
        identifier: id, modelKey, path: cat.path, type: cat.type, maxContextLength: cat.maxContextLength,
        contextLength: context_length || (cat.type === 'llm' ? 4096 : 2048), parallel: cat.type === 'llm' ? (parallel || 4) : null,
        loadConfig: config || {}, via, loadedAt: Date.now() / 1000,
    };
    loaded.set(id, inst);
    event('load', { identifier: id, modelKey, via, contextLength: inst.contextLength, parallel: inst.parallel, config: inst.loadConfig });
    return { status: 200, body: inst };
}
function unloadInstance(id, why) {
    const inst = loaded.get(id);
    if (!inst) return false;
    loaded.delete(id);
    event('unload', { identifier: id, why });
    for (const j of [...active, ...queue]) if (j.model === id) j.fail(500, why === 'crash'
        ? 'The model has crashed without additional information. (Model unloaded.)' : 'Model unloaded.');
    return true;
}

// ---- processor-sharing "GPU": up to --parallel jobs share the server, the rest wait in FIFO order ----
const active = [];
const queue = [];
function admit() {
    while (active.length < A.parallel && queue.length) active.push(queue.shift());
}
setInterval(() => {
    if (!active.length) return;
    // n requests together run n^batch-exp times faster in total than one alone (batching), shared equally
    const share = 0.025 * A['time-scale'] * Math.pow(active.length, A['batch-exp']) / active.length;
    for (const j of [...active]) {
        j.progress += share;
        j.onProgress();
        if (j.progress >= j.total_s) { active.splice(active.indexOf(j), 1); j.finish(); }
    }
    admit();
}, 25);

function messagesText(messages) {
    return (messages || []).map(m => `<|${m.role}|>\n${typeof m.content === 'string' ? m.content : JSON.stringify(m.content)}\n`).join('');
}
function purposeOf(messages) {
    const s = String(messages?.[0]?.content ?? '');
    if (/Update your memory/.test(s)) return 'memory_summary';
    if (/Decide whether to 'respond/.test(s) || /in conversation with another AI bot/.test(s)) return 'bot_responder';
    return 'conversation';
}
function agentOf(messages) {
    const s = String(messages?.[0]?.content ?? '');
    const m = s.match(/Your name is ([A-Za-z0-9_]+)/) || s.match(/ named ([A-Za-z0-9_]+)/);
    return m ? m[1] : 'unknown';
}
function sendJson(res, status, body) {
    if (res.headersSent || res.writableEnded) return;
    res.writeHead(status, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(body));
}

function chat(body, res) {
    const inst = findInstance(body.model, 'llm');
    if (!inst) {
        stats.errors++;
        const n = [...loaded.values()].filter(i => i.type === 'llm').length;
        return sendJson(res, 404, { error: { message: n === 0
            ? 'No models loaded. Please load a model in the developer page or use the `lms load` command.'
            : `Model "${body.model}" is not loaded (No models loaded with this identifier).`, type: 'invalid_request_error' } });
    }
    stats.chat++;
    const messages = body.messages || [];
    const ps = messagesText(messages);
    const promptTokens = Math.max(1, Math.round(ps.length / CPT));
    const purpose = purposeOf(messages);
    const meanR = purpose === 'memory_summary' ? A['summary-reasoning-tokens'] : A['reasoning-tokens'];
    const reasoningTokens = Math.max(8, Math.round(meanR * (0.4 + 1.2 * rand())));
    let content;
    if (purpose === 'memory_summary') content = 'Summary: explored near spawn, collected logs and dirt, crafted planks.';
    else if (purpose === 'bot_responder') content = 'respond';
    else content = rand() < A['bad-reply-prob'] ? pick(BAD) : `Next step. ${pick(GOOD)}`;
    const contentTokens = Math.max(1, Math.round(content.length / CPT));
    let outTokens = reasoningTokens + contentTokens;
    let finish = 'stop';
    if (body.max_tokens && outTokens > body.max_tokens) { outTokens = body.max_tokens; finish = 'length'; content = ''; }
    const prefill_s = promptTokens / A['prefill-tps'];
    const total_s = prefill_s + outTokens / A['decode-tps'];
    const rec = { t: Date.now() / 1000, model: body.model, agent: agentOf(messages), purpose, stream: !!body.stream,
        n_messages: messages.length, prompt_chars: ps.length, prompt_tokens_est: promptTokens, max_tokens: body.max_tokens ?? null };
    const usage = { prompt_tokens: promptTokens, completion_tokens: outTokens, total_tokens: promptTokens + outTokens,
        completion_tokens_details: { reasoning_tokens: Math.min(reasoningTokens, outTokens) } };
    const id = 'chatcmpl-mock-' + crypto.randomBytes(6).toString('hex');
    const t0 = Date.now();
    const reasoning = Array.from({ length: Math.min(reasoningTokens, outTokens) }, (_, i) => WORDS[i % WORDS.length]).join(' ');
    const chunk = (delta, fin = null) => `data: ${JSON.stringify({ id, object: 'chat.completion.chunk', created: Math.floor(t0 / 1000), model: body.model, choices: [{ index: 0, delta, finish_reason: fin }] })}\n\n`;
    if (body.stream) {
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
        res.write(chunk({ role: 'assistant' }));
    }
    const job = { model: inst.identifier, progress: 0, total_s, sent: false, closed: false };
    job.onProgress = () => {
        if (!body.stream || job.closed || job.sent || job.progress < prefill_s) return;
        res.write(chunk({ reasoning_content: reasoning.split(' ').slice(0, 4).join(' ') + ' ' }));
        job.sent = true;
    };
    job.finish = () => {
        if (job.closed) return;
        job.closed = true; stats.done++;
        rec.latency_s = (Date.now() - t0) / 1000;
        if (logStream) logStream.write(JSON.stringify(rec) + '\n');
        if (body.stream) {
            if (content) res.write(chunk({ content }));
            res.write(chunk({}, finish));
            if (body.stream_options?.include_usage) res.write(`data: ${JSON.stringify({ id, object: 'chat.completion.chunk', choices: [], usage })}\n\n`);
            res.end('data: [DONE]\n\n');
        } else {
            sendJson(res, 200, { id, object: 'chat.completion', created: Math.floor(t0 / 1000), model: body.model,
                choices: [{ index: 0, finish_reason: finish, message: { role: 'assistant', content, reasoning_content: reasoning } }], usage });
        }
    };
    job.fail = (status, message) => {
        if (job.closed) return;
        job.closed = true; stats.errors++; stats.crashed++;
        const i = active.indexOf(job); if (i >= 0) active.splice(i, 1);
        const q = queue.indexOf(job); if (q >= 0) queue.splice(q, 1);
        rec.error = message; rec.latency_s = (Date.now() - t0) / 1000;
        if (logStream) logStream.write(JSON.stringify(rec) + '\n');
        if (body.stream) { try { res.end(`data: ${JSON.stringify({ error: { message } })}\n\n`); } catch { } }
        else sendJson(res, status, { error: { message } });
    };
    res.on('close', () => {
        if (job.closed) return;
        job.closed = true; stats.aborted++;
        const i = active.indexOf(job); if (i >= 0) active.splice(i, 1);
        const q = queue.indexOf(job); if (q >= 0) queue.splice(q, 1);
        rec.aborted = true; rec.latency_s = (Date.now() - t0) / 1000;
        if (logStream) logStream.write(JSON.stringify(rec) + '\n');
        admit();
    });
    queue.push(job);
    admit();
}

function embedVec(text) {
    const h = crypto.createHash('sha256').update(String(text)).digest();
    return Array.from({ length: 768 }, (_, i) => (h[i % 32] - 128) / 128 + Math.sin(i * (h[(i + 7) % 32] + 1)) * 0.01);
}

function psRows() {
    return [...loaded.values()].map(i => ({
        type: i.type, modelKey: i.modelKey, path: i.path, identifier: i.identifier, contextLength: i.contextLength,
        maxContextLength: i.maxContextLength, parallel: i.parallel, status: 'idle', queued: 0, loadConfig: i.loadConfig, via: i.via,
    }));
}

const server = http.createServer((req, res) => {
    let raw = '';
    req.on('data', d => { raw += d; });
    req.on('end', () => {
        const url = req.url.split('?')[0];
        if (url !== '/stats') { stats.requests++; const k = `${req.method} ${url}`; stats.by_path[k] = (stats.by_path[k] || 0) + 1; }
        let body = {};
        if (raw) { try { body = JSON.parse(raw); } catch { return sendJson(res, 400, { error: { message: 'bad json' } }); } }
        if (req.method === 'GET' && url === '/v1/models')
            return sendJson(res, 200, { object: 'list', data: [...loaded.values()].map(i => ({ id: i.identifier, object: 'model', owned_by: 'organization_owner' })) });
        if (req.method === 'GET' && url === '/api/v0/models')
            return sendJson(res, 200, { object: 'list', data: Object.entries(CATALOG).map(([k, c]) => ({ id: k, object: 'model', type: c.type === 'llm' ? 'llm' : 'embeddings', state: [...loaded.values()].some(i => i.modelKey === k) ? 'loaded' : 'not-loaded', max_context_length: c.maxContextLength })) });
        if (req.method === 'GET' && url === '/api/v1/models')
            return sendJson(res, 200, { models: Object.entries(CATALOG).map(([k, c]) => ({ type: c.type, key: k, path: c.path, loaded_instances: [...loaded.values()].filter(i => i.modelKey === k).map(i => ({ id: i.identifier, config: { context_length: i.contextLength, parallel: i.parallel, ...i.loadConfig } })) })) });
        if (req.method === 'POST' && url === '/api/v1/models/load') {
            const bad = Object.keys(body).filter(k => !REST_LOAD_KEYS.has(k));
            if (bad.length || typeof body.model !== 'string') return sendJson(res, 400, { error: { message: `Invalid request: unrecognized keys ${JSON.stringify(bad)} or missing model` } });
            const { model, echo_load_config, context_length, parallel, ...config } = body;
            return setTimeout(() => {
                const r = loadInstance({ key: model, context_length, parallel, via: 'rest', config });
                if (r.status !== 200) return sendJson(res, r.status, r.body);
                sendJson(res, 200, { type: r.body.type, instance_id: r.body.identifier, load_time_seconds: A['load-ms'] / 1000, status: 'loaded',
                    ...(echo_load_config ? { load_config: { context_length: r.body.contextLength, parallel: r.body.parallel, ...config } } : {}) });
            }, A['load-ms']);
        }
        if (req.method === 'POST' && url === '/api/v1/models/unload')
            return sendJson(res, unloadInstance(body.instance_id, 'rest') ? 200 : 404, { instance_id: body.instance_id });
        if (req.method === 'POST' && url === '/__mock/load')
            return setTimeout(() => { const r = loadInstance({ ...body, via: 'lms', config: body.flags || {} }); sendJson(res, r.status, r.body); }, A['load-ms']);
        if (req.method === 'POST' && url === '/__mock/unload') {
            const ids = body.all ? [...loaded.keys()] : [body.identifier];
            const done = ids.filter(id => unloadInstance(id, 'lms'));
            return sendJson(res, body.all || done.length ? 200 : 404, { unloaded: done });
        }
        if (req.method === 'GET' && url === '/__mock/ps') return sendJson(res, 200, psRows());
        if (req.method === 'POST' && url === '/__mock/crash') {
            const ids = [...loaded.values()].filter(i => i.type === 'llm').map(i => i.identifier);
            ids.forEach(id => unloadInstance(id, 'crash'));
            return sendJson(res, 200, { crashed: ids });
        }
        if (req.method === 'GET' && url === '/__mock/events') return sendJson(res, 200, events);
        if (req.method === 'GET' && url === '/stats') return sendJson(res, 200, { ...stats, active: active.length, queued: queue.length, loaded: [...loaded.keys()] });
        if (req.method === 'POST' && url === '/v1/embeddings') {
            const inst = findInstance(body.model, 'embedding');
            if (!inst) return sendJson(res, 404, { error: { message: `No models loaded with identifier "${body.model}" (embedding).` } });
            stats.embeddings++;
            const inputs = Array.isArray(body.input) ? body.input : [body.input];
            return setTimeout(() => sendJson(res, 200, { object: 'list', model: body.model,
                data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: embedVec(t) })), usage: { prompt_tokens: 0, total_tokens: 0 } }),
            A['embed-ms'] / A['time-scale']);
        }
        if (req.method === 'POST' && url === '/v1/chat/completions') return chat(body, res);
        sendJson(res, 404, { error: { message: `not found: ${req.method} ${url}` } });
    });
});
server.keepAliveTimeout = 120000;
server.listen(A.port, '127.0.0.1', () => console.log(`[mock] LM Studio mock on http://127.0.0.1:${A.port}/v1 (parallel ${A.parallel}, prefill ${A['prefill-tps']} tok/s, decode ${A['decode-tps']} tok/s, x${A['time-scale']})`));
process.on('SIGTERM', () => process.exit(0));
process.on('SIGINT', () => process.exit(0));
