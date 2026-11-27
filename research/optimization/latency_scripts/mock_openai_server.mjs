#!/usr/bin/env node
// Tiny OpenAI-compatible mock server, ONLY for validating the latency scripts (no model, canned replies).
//
//   node mock_openai_server.mjs [--port 18234] [--parallel 10] [--prefill-tps 800] [--decode-tps 70]
//        [--time-scale 1] [--reasoning-tokens 250] [--summary-reasoning-tokens 1400]
//        [--cache block|none] [--block 256] [--log requests.jsonl] [--log-bodies]
//
// Server model: up to --parallel requests share one "GPU" (processor sharing, like LM Studio's parallel slots);
// more requests wait in a FIFO queue. Each request needs uncached_prompt_tokens / prefill-tps + output_tokens /
// decode-tps seconds of exclusive server time. --time-scale 10 runs the simulated server 10x faster.
// Prefix cache (--cache block): reuse = longest common prefix with any of the last 256 prompts, rounded down to
// --block tokens (LM Studio's MLX engine logs reuse in 256-token steps). --cache none = no reuse (andy42/llama.cpp).
// Endpoints: POST /v1/chat/completions (stream or not), POST /v1/embeddings, GET /v1/models, GET /stats.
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
    port: 18234, parallel: 10, 'prefill-tps': 800, 'decode-tps': 70, 'time-scale': 1,
    'reasoning-tokens': 250, 'summary-reasoning-tokens': 1400, cache: 'block', block: 256,
    'chars-per-token': 3.6, 'embed-ms': 15, log: '', 'log-bodies': 'false', seed: 1,
});
const CPT = A['chars-per-token'];
const logBodies = A['log-bodies'] === 'true';
let rngState = A.seed >>> 0 || 1;
const rand = () => { rngState = (rngState * 1664525 + 1013904223) >>> 0; return rngState / 4294967296; };

const COMMANDS = [
    '!collectBlocks("oak_log", 4)', '!craftRecipe("oak_planks", 1)', '!inventory', '!nearbyBlocks',
    '!craftRecipe("crafting_table", 1)', '!collectBlocks("stone", 3)', '!craftable', '!goToSurface',
];
const WORDS = 'I need to think about what to do next given my inventory and the nearby blocks so I will gather some wood first then craft planks and a table'.split(' ');

const recent = [];          // recent prompt strings for the prefix-cache simulation
const lastByAgent = new Map();
const stats = { chat: 0, embeddings: 0, active: 0, queued: 0, done: 0, aborted: 0, cached_tokens: 0, prompt_tokens: 0 };
const logStream = A.log ? fs.createWriteStream(A.log, { flags: 'a' }) : null;

function promptString(messages) {
    return messages.map(m => `<|${m.role}|>\n${typeof m.content === 'string' ? m.content : JSON.stringify(m.content)}\n`).join('');
}
function lcp(a, b) {
    const n = Math.min(a.length, b.length);
    let i = 0;
    while (i < n && a.charCodeAt(i) === b.charCodeAt(i)) i++;
    return i;
}
function agentOf(messages) {
    const s = String(messages?.[0]?.content ?? '');
    const m = s.match(/Your name is ([A-Za-z0-9_]+)/) || s.match(/ named ([A-Za-z0-9_]+)/);
    return m ? m[1] : 'unknown';
}
function purposeOf(messages) {
    const s = String(messages?.[0]?.content ?? '');
    return /Update your memory/.test(s) ? 'memory_summary' : 'conversation';
}

// ---- processor-sharing scheduler ----
const active = [];
const queue = [];
function admit() {
    while (active.length < A.parallel && queue.length) {
        const j = queue.shift();
        j.t_admit = Date.now();
        active.push(j);
    }
    stats.active = active.length; stats.queued = queue.length;
}
setInterval(() => {
    if (!active.length) return;
    const dt = 0.025 * A['time-scale'];
    const share = dt / active.length;
    for (const j of [...active]) {
        j.progress += share;
        j.onProgress();
        if (j.progress >= j.total_s) {
            active.splice(active.indexOf(j), 1);
            j.finish();
        }
    }
    admit();
}, 25);

function makeJob(body, res, abortedRef) {
    const messages = body.messages || [];
    const ps = promptString(messages);
    const promptTokens = Math.max(1, Math.round(ps.length / CPT));
    let reuseChars = 0;
    if (A.cache === 'block') for (const r of recent) reuseChars = Math.max(reuseChars, lcp(r, ps));
    const cached = Math.min(promptTokens, Math.floor(reuseChars / CPT / A.block) * A.block);
    recent.push(ps); if (recent.length > 256) recent.shift();
    const purpose = purposeOf(messages);
    const agent = agentOf(messages);
    const meanR = purpose === 'memory_summary' ? A['summary-reasoning-tokens'] : A['reasoning-tokens'];
    const reasoningTokens = Math.max(8, Math.round(meanR * (0.4 + 1.2 * rand())));
    const content = purpose === 'memory_summary'
        ? 'Gathered oak logs, crafted planks and a table. Next: pickaxe, stone tools.'
        : `Next step. ${COMMANDS[Math.floor(rand() * COMMANDS.length)]}`;
    const contentTokens = Math.max(1, Math.round(content.length / CPT));
    const outTokens = reasoningTokens + contentTokens;
    const prefill_s = (promptTokens - cached) / A['prefill-tps'];
    const total_s = prefill_s + outTokens / A['decode-tps'];
    const prev = lastByAgent.get(agent + '|' + purpose);
    const rec = {
        t: Date.now() / 1000, agent, purpose, stream: !!body.stream, n_messages: messages.length,
        prompt_chars: ps.length, prompt_tokens_est: promptTokens, cached_tokens: cached,
        lcp_prev_same_agent_chars: prev ? lcp(prev, ps) : 0, max_tokens: body.max_tokens ?? null,
        params: Object.fromEntries(Object.entries(body).filter(([k]) => !['messages', 'model', 'stream', 'stream_options'].includes(k))),
    };
    if (logBodies) rec.messages = messages;
    lastByAgent.set(agent + '|' + purpose, ps);
    stats.cached_tokens += cached; stats.prompt_tokens += promptTokens;
    const usage = {
        prompt_tokens: promptTokens, completion_tokens: outTokens, total_tokens: promptTokens + outTokens,
        completion_tokens_details: { reasoning_tokens: reasoningTokens }, prompt_tokens_details: { cached_tokens: cached },
    };
    const id = 'chatcmpl-mock-' + crypto.randomBytes(6).toString('hex');
    const t0 = Date.now();
    const job = { progress: 0, total_s, prefill_s, sent: 0, rec };
    const reasoningWords = Array.from({ length: reasoningTokens }, (_, i) => WORDS[i % WORDS.length]);
    const chunk = (delta, finish = null) => `data: ${JSON.stringify({ id, object: 'chat.completion.chunk', created: Math.floor(t0 / 1000), model: body.model, choices: [{ index: 0, delta, finish_reason: finish }] })}\n\n`;
    if (body.stream) {
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
        res.write(chunk({ role: 'assistant' }));
    }
    job.onProgress = () => {
        if (!body.stream || abortedRef.aborted) return;
        if (job.progress < prefill_s) return;
        const want = Math.min(outTokens, Math.floor((job.progress - prefill_s) * A['decode-tps']));
        while (job.sent < want) {
            if (job.sent < reasoningTokens) {
                const n = Math.min(want, reasoningTokens) - job.sent;
                res.write(chunk({ reasoning_content: reasoningWords.slice(job.sent, job.sent + n).join(' ') + ' ' }));
                job.sent += n;
            } else {
                res.write(chunk({ content: content }));
                job.sent = outTokens;
            }
        }
    };
    job.finish = () => {
        stats.done++;
        rec.latency_s = (Date.now() - t0) / 1000; rec.queue_s = (job.t_admit - t0) / 1000;
        if (logStream) logStream.write(JSON.stringify(rec) + '\n');
        if (abortedRef.aborted) return;
        if (body.stream) {
            if (job.sent < outTokens) { job.progress = total_s; job.onProgress(); }
            res.write(chunk({}, 'stop'));
            if (body.stream_options?.include_usage)
                res.write(`data: ${JSON.stringify({ id, object: 'chat.completion.chunk', choices: [], usage })}\n\n`);
            res.end('data: [DONE]\n\n');
        } else {
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({
                id, object: 'chat.completion', created: Math.floor(t0 / 1000), model: body.model,
                choices: [{ index: 0, finish_reason: 'stop', message: { role: 'assistant', content, reasoning_content: reasoningWords.join(' ') } }],
                usage,
            }));
        }
    };
    return job;
}

function embedVec(text) {
    const h = crypto.createHash('sha256').update(String(text)).digest();
    return Array.from({ length: 768 }, (_, i) => (h[i % 32] - 128) / 128 + Math.sin(i * (h[(i + 7) % 32] + 1)) * 0.01);
}

const server = http.createServer((req, res) => {
    let raw = '';
    req.on('data', d => { raw += d; });
    req.on('end', () => {
        const url = req.url.split('?')[0];
        if (req.method === 'GET' && url.endsWith('/models')) {
            res.writeHead(200, { 'Content-Type': 'application/json' });
            return res.end(JSON.stringify({ object: 'list', data: [{ id: 'mock', object: 'model' }] }));
        }
        if (req.method === 'GET' && url === '/stats') {
            res.writeHead(200, { 'Content-Type': 'application/json' });
            return res.end(JSON.stringify(stats));
        }
        let body;
        try { body = JSON.parse(raw || '{}'); } catch { res.writeHead(400); return res.end('bad json'); }
        if (url.endsWith('/embeddings')) {
            stats.embeddings++;
            const inputs = Array.isArray(body.input) ? body.input : [body.input];
            return setTimeout(() => {
                res.writeHead(200, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ object: 'list', model: body.model, data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: embedVec(t) })), usage: { prompt_tokens: 0, total_tokens: 0 } }));
            }, A['embed-ms'] / A['time-scale']);
        }
        if (url.endsWith('/chat/completions')) {
            stats.chat++;
            const abortedRef = { aborted: false };
            const job = makeJob(body, res, abortedRef);
            res.on('close', () => {
                if (res.writableEnded) return;
                abortedRef.aborted = true; stats.aborted++;
                const i = active.indexOf(job); if (i >= 0) active.splice(i, 1);
                const q = queue.indexOf(job); if (q >= 0) queue.splice(q, 1);
                job.rec.aborted = true;
                if (logStream) logStream.write(JSON.stringify({ ...job.rec, latency_s: Date.now() / 1000 - job.rec.t }) + '\n');
                admit();
            });
            queue.push(job);
            admit();
            return;
        }
        res.writeHead(404); res.end('not found');
    });
});
server.keepAliveTimeout = 120000;
server.listen(A.port, '127.0.0.1', () => console.log(`mock OpenAI server on http://127.0.0.1:${A.port}/v1 (parallel ${A.parallel}, prefill ${A['prefill-tps']} tok/s, decode ${A['decode-tps']} tok/s, x${A['time-scale']}, cache ${A.cache})`));
process.on('SIGTERM', () => process.exit(0));
process.on('SIGINT', () => process.exit(0));
