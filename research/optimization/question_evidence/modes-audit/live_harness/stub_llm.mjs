// Stub OpenAI-compatible model server for mode tests (no real model).
// POST /v1/chat/completions  -> scripted reply per agent, after a configurable delay (simulates LLM latency)
// POST /v1/embeddings        -> deterministic hash vectors
// POST /control              -> {agent, queue:[...], default, delay_ms}  (agent "*" = all)
// GET  /log?since=n          -> recorded requests
// Every request is appended to requests.jsonl (agent, purpose, last messages, reply, timings).
import http from 'http';
import fs from 'fs';
import path from 'path';
import crypto from 'crypto';

const PORT = parseInt(process.argv[2] || '46311', 10);
const OUT = process.argv[3] || '.';
const LOG = path.join(OUT, 'requests.jsonl');
const ctl = { '*': { queue: [], def: '!stats', delay_ms: 8000 } };
const getCtl = (a) => ctl[a] || ctl['*'];
let n = 0;

function vec(text) {
    const h = crypto.createHash('sha256').update(String(text)).digest();
    const v = []; for (let i = 0; i < 64; i++) v.push((h[i % 32] - 128) / 128 + (i % 7) * 0.001);
    return v;
}
function body(req) { return new Promise(r => { let b = ''; req.on('data', c => b += c); req.on('end', () => r(b)); }); }
const sleep = ms => new Promise(r => setTimeout(r, ms));

http.createServer(async (req, res) => {
    try {
        if (req.method === 'POST' && req.url.endsWith('/embeddings')) {
            const j = JSON.parse(await body(req));
            const inputs = Array.isArray(j.input) ? j.input : [j.input];
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ object: 'list', data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: vec(t) })), model: 'stub', usage: { prompt_tokens: 1, total_tokens: 1 } }));
            return;
        }
        if (req.method === 'POST' && req.url === '/control') {
            const j = JSON.parse(await body(req));
            const a = j.agent || '*';
            ctl[a] = ctl[a] || { queue: [], def: ctl['*'].def, delay_ms: ctl['*'].delay_ms };
            if (j.queue) ctl[a].queue.push(...j.queue);
            if (j.clear) ctl[a].queue = [];
            if (j.default !== undefined) ctl[a].def = j.default;
            if (j.delay_ms !== undefined) ctl[a].delay_ms = j.delay_ms;
            res.writeHead(200); res.end(JSON.stringify(ctl)); return;
        }
        if (req.method === 'POST' && req.url.endsWith('/chat/completions')) {
            const t0 = Date.now();
            const j = JSON.parse(await body(req));
            const sys = j.messages?.[0]?.content || '';
            const m = /Your name is ([A-Za-z0-9_]+)/.exec(sys) || /named ([A-Za-z0-9_]+)/.exec(sys);
            const agent = m ? m[1] : 'unknown';
            const isConvo = sys.includes('Conversation Begin');
            const c = getCtl(agent);
            let reply, delay;
            if (!isConvo) { reply = 'Summary: playing the game.'; delay = 200; }
            else { if (c.queue.length) reply = c.queue.shift(); else if (Array.isArray(c.def)) { c.i = ((c.i || 0) + 1) % c.def.length; reply = c.def[c.i]; } else reply = c.def; delay = c.delay_ms; }
            const id = ++n;
            let aborted = false;
            req.on('close', () => { if (!res.writableEnded) aborted = true; });
            await sleep(delay);
            const rec = { id, t_start: t0 / 1000, t_end: Date.now() / 1000, agent, purpose: isConvo ? 'conversation' : 'other', aborted,
                reply, n_messages: j.messages.length, system_chars: sys.length,
                stats: (/STATS[\s\S]{0,600}/.exec(sys) || [''])[0].slice(0, 600),
                last_messages: j.messages.slice(-6).map(x => ({ role: x.role, content: String(x.content).slice(0, 1500) })) };
            fs.appendFileSync(LOG, JSON.stringify(rec) + '\n');
            if (aborted) return;
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ id: 'stub-' + id, object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: j.model,
                choices: [{ index: 0, message: { role: 'assistant', content: reply }, finish_reason: 'stop' }],
                usage: { prompt_tokens: Math.round(sys.length / 3.6), completion_tokens: 10, total_tokens: Math.round(sys.length / 3.6) + 10 } }));
            return;
        }
        res.writeHead(404); res.end('not found');
    } catch (e) { try { res.writeHead(500); res.end(String(e)); } catch {} }
}).listen(PORT, '127.0.0.1', () => console.log('stub llm on', PORT));
