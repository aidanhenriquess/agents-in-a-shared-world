// Stub OpenAI-compatible model server for the build-chat live check (no real LLM, never LM Studio).
// Each agent profile uses model "stub-<agent name>". Conversation calls answer from a per-agent directive queue,
// else the default reply; memory summaries get a fixed text; embeddings are hash vectors.
// Control: GET /control?hold=1|0 (hold every chat reply until released), POST /control {agent, replies: [...]}.
// env: STUB_PORT, STUB_LOG, STUB_LATENCY_MS, STUB_DEFAULT
import http from 'http';
import fs from 'fs';
import crypto from 'crypto';

const PORT = +(process.env.STUB_PORT || 18661);
const LOG = process.env.STUB_LOG || './stub.jsonl';
const LATENCY = +(process.env.STUB_LATENCY_MS || 1000);
const DEFAULT = process.env.STUB_DEFAULT || '!stay(5)';
const out = fs.createWriteStream(LOG, { flags: 'a' });
const log = (o) => out.write(JSON.stringify({ t: Date.now() / 1000, ...o }) + '\n');

const directives = {};
let hold = false;
const held = [];
let nextId = 1;

function purposeOf(body) {
    const sys = String(body.messages?.[0]?.content ?? '');
    if (/Update your memory|update your memory/.test(sys)) return 'memory';
    if (/currently in conversation with another AI bot/.test(sys)) return 'bot_responder';
    return 'conversation';
}
function embed(text) {
    const h = crypto.createHash('sha256').update(String(text)).digest();
    const v = []; for (let i = 0; i < 64; i++) v.push((h[i % 32] - 128) / 128 + (i % 7) * 0.001);
    return v;
}

const server = http.createServer((req, res) => {
    let data = '';
    req.on('data', c => data += c);
    req.on('end', () => {
        const url = new URL(req.url, 'http://x');
        if (url.pathname === '/control') {
            if (url.searchParams.has('hold')) {
                hold = url.searchParams.get('hold') === '1';
                log({ ev: 'control', hold });
                if (!hold) while (held.length) held.shift()();
            }
            if (req.method === 'POST' && data) {
                const c = JSON.parse(data);
                (directives[c.agent] ||= []).push(...c.replies);
                log({ ev: 'control', agent: c.agent, replies: c.replies });
            }
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ hold, directives }));
            return;
        }
        let body = {};
        try { body = JSON.parse(data || '{}'); } catch { }
        if (url.pathname.endsWith('/embeddings')) {
            const inputs = Array.isArray(body.input) ? body.input : [body.input];
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ object: 'list', data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: embed(t) })), model: body.model, usage: { prompt_tokens: 1, total_tokens: 1 } }));
            return;
        }
        if (!url.pathname.endsWith('/chat/completions')) { res.writeHead(404); res.end('{}'); return; }
        const id = nextId++;
        const agent = String(body.model || '').replace(/^stub-/, '');
        const purpose = purposeOf(body);
        const t0 = Date.now();
        const msgs = body.messages || [];
        let done = false;
        const finish = () => {
            if (done) return;
            done = true;
            let content;
            if (purpose === 'memory') content = 'Standing near spawn and chatting.';
            else if (purpose === 'bot_responder') content = 'respond';
            else content = (directives[agent] && directives[agent].length) ? directives[agent].shift() : DEFAULT;
            const reply = { id: `stub-${id}`, object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: body.model,
                choices: [{ index: 0, message: { role: 'assistant', content }, finish_reason: 'stop' }],
                usage: { prompt_tokens: Math.round(data.length / 3.6), completion_tokens: 5, total_tokens: Math.round(data.length / 3.6) + 5 } };
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify(reply));
            log({ ev: 'req', id, agent, purpose, t_start: t0 / 1000, t_end: Date.now() / 1000, reply: content, aborted: false,
                system_chars: String(msgs[0]?.content ?? '').length,
                system_sha: crypto.createHash('sha256').update(String(msgs[0]?.content ?? '')).digest('hex').slice(0, 12),
                messages: msgs.slice(1) });
        };
        res.on('close', () => {
            if (done) return;
            done = true;
            log({ ev: 'req', id, agent, purpose, t_start: t0 / 1000, t_end: Date.now() / 1000, aborted: true, messages: msgs.slice(1) });
        });
        const go = () => setTimeout(finish, LATENCY);
        if (hold && purpose === 'conversation') held.push(go); else go();
    });
});
server.listen(PORT, '127.0.0.1', () => log({ ev: 'start', PORT, LATENCY, DEFAULT }));
process.on('SIGTERM', () => { out.end(); process.exit(0); });
process.on('SIGINT', () => { out.end(); process.exit(0); });
