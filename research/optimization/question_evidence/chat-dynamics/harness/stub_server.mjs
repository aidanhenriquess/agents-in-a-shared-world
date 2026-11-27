// Stub OpenAI-compatible model server for the chat-dynamics experiment (no real LLM).
// All agents point their lmstudio provider here. Deterministic per-agent response policy,
// processor-sharing latency model (shared capacity like one LM Studio instance).
//
// env: STUB_PORT, STUB_LOG, SEED, LAT_MODE (ps|fixed), WORK_S, CAPACITY, FIXED_S,
//      P_CHAT, P_REPLY_MENTION, P_REPLY_OTHER, P_CONVO, P_END, P_PLAIN_IN_CONVO, P_QUERY, WORK_ACTION_S,
//      P_RESPOND_BOT, AGENTS (count), HUMAN (name)
import http from 'http';
import fs from 'fs';
import crypto from 'crypto';

const E = process.env;
const PORT = +(E.STUB_PORT || 18632);
const LOG = E.STUB_LOG || './stub_log.jsonl';
const SEED = E.SEED || 'chat1';
const LAT_MODE = E.LAT_MODE || 'ps';
const WORK_S = +(E.WORK_S || 3.0);
const CAPACITY = +(E.CAPACITY || 2.0);
const FIXED_S = +(E.FIXED_S || 6.0);
const P_CHAT = +(E.P_CHAT ?? 0.2);
const P_REPLY_MENTION = +(E.P_REPLY_MENTION ?? 0.8);
const P_REPLY_OTHER = +(E.P_REPLY_OTHER ?? 0.1);
const P_CONVO = +(E.P_CONVO ?? 0);        // share of spontaneous mention-messages sent with !startConversation
const P_END = +(E.P_END ?? 0.15);         // per turn, inside a conversation
const P_PLAIN_IN_CONVO = +(E.P_PLAIN_IN_CONVO ?? 0.5);
const P_QUERY = +(E.P_QUERY ?? 0.3);
const WORK_ACTION_S = +(E.WORK_ACTION_S || 6);
const P_RESPOND_BOT = +(E.P_RESPOND_BOT ?? 0.5);
const N_AGENTS = +(E.AGENTS || 8);
const HUMAN = E.HUMAN || 'Steve';
const AGENT_NAMES = Array.from({ length: N_AGENTS }, (_, i) => `agent_${String(i + 1).padStart(2, '0')}`);

const logStream = fs.createWriteStream(LOG, { flags: 'a' });
const log = (o) => logStream.write(JSON.stringify({ t: Date.now() / 1000, ...o }) + '\n');

// deterministic per-agent random stream
const counters = {};
const msgCounters = {};
function rnd(agent, label) {
    counters[agent] = (counters[agent] || 0) + 1;
    const h = crypto.createHash('sha256').update(`${SEED}|${agent}|${counters[agent]}|${label}`).digest();
    return h.readUInt32BE(0) / 2 ** 32;
}
function pick(agent, arr, label) { return arr[Math.floor(rnd(agent, label) * arr.length) % arr.length]; }
function newId(agent) {
    msgCounters[agent] = (msgCounters[agent] || 0) + 1;
    return `m${agent.slice(-2)}-${msgCounters[agent]}`;
}
const TAG_RE = /#([hm][-\w]+)/g;
function senderOfId(id) { return id.startsWith('h') ? HUMAN : `agent_${id.slice(1, 3)}`; }

function classify(body) {
    const sys = body.messages?.[0]?.content || '';
    if (/has been talking and playing minecraft by using commands\. Update your memory/.test(sys)) return 'memory_summary';
    if (/currently in conversation with another AI bot/.test(sys)) return 'bot_responder';
    return 'conversation';
}

function agentNameOf(body) {
    const sys = body.messages?.[0]?.content || '';
    let m = sys.match(/Your name is (\w+)/) || sys.match(/bot named (\w+)/);
    return m ? m[1] : 'unknown';
}

function decide(body) {
    const purpose = classify(body);
    const me = agentNameOf(body);
    const msgs = body.messages || [];
    const allText = msgs.slice(1).map(m => typeof m.content === 'string' ? m.content : '').join('\n');
    const idsInPrompt = [...new Set([...allText.matchAll(TAG_RE)].map(x => x[1]))];
    if (purpose === 'memory_summary') return { purpose, me, content: 'Playing the game.', idsInPrompt, trigger: 'memory' };
    if (purpose === 'bot_responder') {
        const r = rnd(me, 'bot_responder') < P_RESPOND_BOT ? 'respond' : 'ignore';
        return { purpose, me, content: r, idsInPrompt, trigger: 'bot_responder' };
    }
    // new inputs since my last assistant turn
    let lastA = -1;
    for (let i = msgs.length - 1; i >= 1; i--) if (msgs[i].role === 'assistant') { lastA = i; break; }
    const newMsgs = msgs.slice(lastA === -1 ? 1 : lastA + 1).filter(m => m.role !== 'assistant');
    const newText = newMsgs.map(m => typeof m.content === 'string' ? m.content : '').join('\n');
    const lastUserFull = newMsgs.length ? String(newMsgs[newMsgs.length - 1].content) : '';
    const lastUser = lastUserFull.split('\n').filter(l => l.trim()).slice(-1)[0] || '';
    let trigger = 'cont';
    if (lastUser.includes('You are self-prompting')) trigger = 'self';
    else if (lastUser.includes('(FROM OTHER BOT)')) trigger = 'convo';
    else if (/hasn't responded in/.test(lastUser)) trigger = 'stall';
    else if (/Conversation with \w+ ended/.test(lastUser)) trigger = 'convo_end';
    else if (/^(?!SYSTEM:)(?!\[(chat|whisper)\])\w+: .*#[hm][-\w]+/.test(lastUser)) trigger = 'wake';
    // incoming tagged items in the new inputs (one per line)
    const items = [];
    for (const line of newText.split('\n')) {
        const ids = [...line.matchAll(TAG_RE)].map(x => x[1]);
        if (ids.length === 0) continue;
        const id = ids[0];
        const sender = senderOfId(id);
        if (sender === me) continue;
        const body_ = line.replace(/^(SYSTEM: )?(\[(chat|whisper)\] )?\w+: /, '');
        const mentionsMe = new RegExp(`\\b${me}\\b`).test(body_) || line.startsWith('[whisper]');
        items.push({ id, sender, mentionsMe, convo: line.includes('(FROM OTHER BOT)') });
    }
    const otherAgents = AGENT_NAMES.filter(n => n !== me);
    let content, kind, reply_to = null, target = null, emitted = null;
    if (trigger === 'convo') {
        const it = items.filter(i => i.convo).slice(-1)[0];
        const partner = it ? it.sender : (lastUser.match(/^(\w+): \(FROM OTHER BOT\)/m) || [])[1] || otherAgents[0];
        if (rnd(me, 'end') < P_END) {
            kind = 'convo_end_cmd'; content = `!endConversation("${partner}")`;
        } else {
            emitted = newId(me); reply_to = it?.id || null; target = partner;
            if (rnd(me, 'plain') < P_PLAIN_IN_CONVO) { kind = 'convo_plain'; content = `${partner}, sounds good #${emitted}`; }
            else { kind = 'convo_cmd'; content = `${partner}, ok, working #${emitted} !work(${WORK_ACTION_S})`; }
        }
    } else {
        const mention = items.filter(i => i.mentionsMe);
        if (mention.length && rnd(me, 'reply_m') < P_REPLY_MENTION) {
            const it = mention[mention.length - 1];
            emitted = newId(me); reply_to = it.id; target = it.sender; kind = 'reply_mention';
            content = `!sendMessage("all", "${it.sender}, ok noted #${emitted}")`;
        } else if (items.length && rnd(me, 'reply_o') < P_REPLY_OTHER) {
            const it = items[items.length - 1];
            emitted = newId(me); reply_to = it.id; target = it.sender; kind = 'reply_other';
            content = `!sendMessage("all", "${it.sender}, ok noted #${emitted}")`;
        } else if ((trigger === 'self' || trigger === 'cont') && rnd(me, 'chat') < P_CHAT) {
            emitted = newId(me);
            if (rnd(me, 'mention') < 0.7) {
                target = pick(me, otherAgents, 'target');
                if (rnd(me, 'convo') < P_CONVO) { kind = 'start_convo'; content = `!startConversation("${target}", "${target}, want to trade wood? #${emitted}")`; }
                else { kind = 'chat_mention'; content = `!sendMessage("all", "${target}, want to trade wood? #${emitted}")`; }
            } else {
                kind = 'chat_general'; content = `!sendMessage("all", "anyone have spare iron? #${emitted}")`;
            }
        } else if (rnd(me, 'query') < P_QUERY) {
            kind = 'query'; content = '!inventory';
        } else {
            kind = 'work'; content = `!work(${WORK_ACTION_S})`;
        }
    }
    return { purpose, me, content, kind, trigger, items: items.map(i => i.id), mention_items: items.filter(i => i.mentionsMe).map(i => i.id), reply_to, target, emitted, idsInPrompt };
}

// ---- latency model ----
const active = new Map();
let nextReq = 1;
const TICK = 50;
setInterval(() => {
    if (active.size === 0) return;
    const n = active.size;
    const rate = LAT_MODE === 'ps' ? Math.min(1, CAPACITY / n) : 1;
    for (const [id, r] of active) {
        r.remaining -= (TICK / 1000) * rate;
        if (r.remaining <= 0) { active.delete(id); r.finish(); }
    }
}, TICK);

function workFor(purpose) {
    if (LAT_MODE === 'fixed') return FIXED_S;
    if (purpose === 'bot_responder') return WORK_S * 0.6;
    return WORK_S;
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
        let body = {};
        try { body = JSON.parse(data || '{}'); } catch { }
        if (req.url.endsWith('/embeddings')) {
            const inputs = Array.isArray(body.input) ? body.input : [body.input];
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ object: 'list', data: inputs.map((t, i) => ({ object: 'embedding', index: i, embedding: embed(t) })), model: body.model, usage: { prompt_tokens: 1, total_tokens: 1 } }));
            return;
        }
        if (!req.url.endsWith('/chat/completions')) { res.writeHead(404); res.end('{}'); return; }
        const d = decide(body);
        const rid = nextReq++;
        const t0 = Date.now();
        const conc = active.size + 1;
        const work = workFor(d.purpose);
        const rec = { remaining: work, finish: null };
        let done = false;
        rec.finish = () => {
            done = true;
            const out = { id: `stub-${rid}`, object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: body.model,
                choices: [{ index: 0, message: { role: 'assistant', content: d.content }, finish_reason: 'stop' }],
                usage: { prompt_tokens: Math.round(data.length / 3.6), completion_tokens: 20, total_tokens: Math.round(data.length / 3.6) + 20 } };
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify(out));
            log({ ev: 'req', rid, agent: d.me, purpose: d.purpose, trigger: d.trigger, kind: d.kind, content: d.content,
                t_start: t0 / 1000, latency_s: (Date.now() - t0) / 1000, conc_at_start: conc, aborted: false, work_s: work,
                items: d.items, mention_items: d.mention_items, reply_to: d.reply_to, target: d.target, emitted: d.emitted, ids_in_prompt: d.idsInPrompt,
                prompt_chars: data.length });
        };
        res.on('close', () => {
            if (done) return;
            const r = active.get(rid);
            active.delete(rid);
            // emitted id is not sent; roll back nothing (ids are unique anyway)
            log({ ev: 'req', rid, agent: d.me, purpose: d.purpose, trigger: d.trigger, kind: d.kind, content: d.content,
                t_start: t0 / 1000, latency_s: (Date.now() - t0) / 1000, conc_at_start: conc, aborted: true, work_s: work,
                wasted_work_s: r ? work - Math.max(0, r.remaining) : null,
                items: d.items, mention_items: d.mention_items, reply_to: d.reply_to, target: d.target, emitted: d.emitted, ids_in_prompt: d.idsInPrompt,
                prompt_chars: data.length });
        });
        active.set(rid, rec);
    });
});
server.listen(PORT, '127.0.0.1', () => log({ ev: 'start', PORT, LAT_MODE, WORK_S, CAPACITY, P_CHAT, P_REPLY_MENTION, P_REPLY_OTHER, P_CONVO, P_END, P_QUERY, WORK_ACTION_S, SEED }));
process.on('SIGTERM', () => { logStream.end(); process.exit(0); });
process.on('SIGINT', () => { logStream.end(); process.exit(0); });
