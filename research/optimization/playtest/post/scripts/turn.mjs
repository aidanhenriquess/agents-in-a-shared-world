// Playtest turn tool: shows only what changed in the model's view, sends one reply, waits for the next request.
//   node turn.mjs show                 print the pending request's new tail
//   node turn.mjs reply <id> <text>    send reply to request <id>, then wait for and print the next request
//   node turn.mjs wait [secs]          wait for a request newer than the last shown one
//   node turn.mjs full <id>            print the full system message of request <id>
import fs from 'fs';
import path from 'path';

const ME = '<SCRATCH>/opt/playtest-post';
const DIR = path.join(ME, 'stub_io');
const STATE = path.join(ME, 'turn_state.json');
const PLAYLOG = '<BENCH>/research/optimization/playtest/post/playlog.jsonl';
const sleep = ms => new Promise(r => setTimeout(r, ms));

let st = { shown: 0, prevSys: null, prevTurns: [], lastReplyT: null, lastReplyId: null };
try { st = JSON.parse(fs.readFileSync(STATE, 'utf8')); } catch { /* fresh */ }
const save = () => fs.writeFileSync(STATE, JSON.stringify(st));
const pending = () => { try { return parseInt(fs.readFileSync(path.join(DIR, 'pending'), 'utf8'), 10) || 0; } catch { return 0; } };
const readReq = id => JSON.parse(fs.readFileSync(path.join(DIR, `req_${id}.json`), 'utf8'));
const aborted = id => fs.existsSync(path.join(DIR, `req_${id}.aborted`));
const answered = id => fs.existsSync(path.join(DIR, `resp_${id}.txt`));

function tail(id) {
    const r = readReq(id);
    const out = [];
    const waitFor = st.lastReplyT ? ((r.t - st.lastReplyT)).toFixed(1) : '?';
    out.push(`=== #${id} purpose=${r.purpose} (${waitFor}s after reply #${st.lastReplyId})${aborted(id) ? ' [ABORTED]' : ''}`);
    if (r.purpose === 'conversation') {
        const lines = r.systemMessage.split('\n');
        if (st.prevSys) {
            const prev = new Set(st.prevSys.split('\n'));
            const added = lines.filter(l => !prev.has(l));
            if (added.length) out.push('[sys+] ' + added.join('\n[sys+] '));
        } else {
            out.push('(first request: use `full` to read the system message)');
        }
        const cur = r.turns.map(t => t.role + '|' + t.content);
        const prv = st.prevTurns || [];
        let m = 0;
        for (let k = Math.min(cur.length, prv.length); k > 0; k--) {
            let ok = true;
            for (let i = 0; i < k; i++) if (prv[prv.length - k + i] !== cur[i]) { ok = false; break; }
            if (ok) { m = k; break; }
        }
        for (const t of r.turns.slice(m)) {
            let c = String(t.content);
            if (c.length > 1800) c = c.slice(0, 1800) + ` ...[+${c.length - 1800} chars]`;
            out.push(`<${t.role}> ${c}`);
        }
        const inv = r.systemMessage.match(/INVENTORY:?([\s\S]*?)\nWEARING:([^\n]*)/);
        if (inv) out.push('[inv] ' + inv[1].trim().replace(/\n- /g, ', ').replace(/^- /, '') + ' | wearing:' + inv[2]);
        st.prevSys = r.systemMessage;
        st.prevTurns = r.turns.map(t => t.role + '|' + t.content);
    } else {
        out.push(r.systemMessage.slice(-2500));
        for (const t of r.turns) out.push(`<${t.role}> ${String(t.content).slice(0, 800)}`);
    }
    st.shown = Math.max(st.shown, id);
    save();
    return out.join('\n');
}

async function waitNew(maxS) {
    const t0 = Date.now();
    while (Date.now() - t0 < maxS * 1000) {
        // auto-answer memory_summary requests from mem.txt (logged)
        for (const f of fs.readdirSync(DIR)) {
            const mm = f.match(/^req_(\d+)\.json$/);
            if (!mm) continue;
            const id = parseInt(mm[1], 10);
            if (id <= (st.autoDone || 0) || answered(id) || aborted(id)) continue;
            const rq = readReq(id);
            if (rq.purpose !== 'memory_summary') continue;
            const mem = fs.readFileSync(path.join(ME, 'mem.txt'), 'utf8');
            fs.writeFileSync(path.join(DIR, `resp_${id}.txt`), mem);
            fs.appendFileSync(PLAYLOG, JSON.stringify({ id, purpose: rq.purpose, t_req: rq.t, t_reply: Date.now() / 1000, auto: true, reply: mem }) + '\n');
            st.autoDone = Math.max(st.autoDone || 0, id); save();
            console.log(`[auto-answered memory_summary #${id}]`);
        }
        const p = pending();
        if (p > st.shown && !answered(p)) {
            await sleep(100);
            const p2 = pending();
            if (p2 !== p) continue;
            // skip intermediate aborted ones
            return p;
        }
        await sleep(250);
    }
    return 0;
}

const [cmd, a1, ...rest] = process.argv.slice(2);
if (cmd === 'show') {
    const p = pending();
    console.log(p ? tail(p) : 'no request yet');
} else if (cmd === 'full') {
    const r = readReq(parseInt(a1, 10));
    console.log(r.systemMessage);
    for (const t of r.turns) console.log(`<${t.role}> ${t.content}`);
} else if (cmd === 'wait') {
    const p = await waitNew(parseInt(a1 || '150', 10));
    console.log(p ? tail(p) : `(no new request after ${a1 || 150}s; pending=#${pending()} shown=#${st.shown})`);
} else if (cmd === 'reply') {
    const id = parseInt(a1, 10);
    let text = rest.join(' ');
    if (text.startsWith('@')) text = fs.readFileSync(text.slice(1), 'utf8');
    const p = pending();
    if (!fs.existsSync(path.join(DIR, `req_${id}.json`)) || aborted(id) || answered(id)) {
        console.log(`NOT SENT: request #${id} is ${aborted(id) ? 'aborted' : answered(id) ? 'already answered' : 'not current'}; pending=#${p}`);
        if (p > st.shown && !answered(p)) console.log(tail(p));
        process.exit(0);
    }
    const r = readReq(id);
    fs.writeFileSync(path.join(DIR, `resp_${id}.txt`), text);
    const now = Date.now() / 1000;
    fs.mkdirSync(path.dirname(PLAYLOG), { recursive: true });
    fs.appendFileSync(PLAYLOG, JSON.stringify({ id, purpose: r.purpose, t_req: r.t, t_reply: now, think_s: +(now - r.t).toFixed(1), reply: text }) + '\n');
    st.lastReplyT = now; st.lastReplyId = id; save();
    if (p !== id) { console.log(`(sent #${id}; pending #${p})`); }
    const n = await waitNew(parseInt(process.env.WAIT || '150', 10));
    console.log(n ? tail(n) : `(no new request after ${process.env.WAIT || 150}s; command still running? use: node turn.mjs wait)`);
} else {
    console.log('usage: show | reply <id> <text> | wait [s] | full <id>');
}
