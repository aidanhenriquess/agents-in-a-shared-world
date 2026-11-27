// Rebuild the model-visible transcript from stub_io: for each conversation request, the system-prompt lines that changed
// and the new turns (same diff as turn.mjs), then the reply that was sent (from playlog.jsonl). Memory-summary requests
// are listed with the reply only.
import fs from 'fs';
import path from 'path';
const DIR = '<SCRATCH>/opt/playtest-post/stub_io';
const POST = '<BENCH>/research/optimization/playtest/post';
const replies = new Map();
for (const l of fs.readFileSync(path.join(POST, 'playlog.jsonl'), 'utf8').split('\n').filter(Boolean)) {
    const p = JSON.parse(l); replies.set(p.id, p);
}
const ids = fs.readdirSync(DIR).map(f => f.match(/^req_(\d+)\.json$/)).filter(Boolean).map(m => +m[1]).sort((a, b) => a - b);
let prevSys = null, prevTurns = [], t0 = null;
const out = [];
for (const id of ids) {
    const r = JSON.parse(fs.readFileSync(path.join(DIR, `req_${id}.json`), 'utf8'));
    if (t0 === null) t0 = r.t;
    const ab = fs.existsSync(path.join(DIR, `req_${id}.aborted`));
    const rep = replies.get(id);
    out.push(`\n=== #${id} t=${(r.t - t0).toFixed(0)}s purpose=${r.purpose}${ab ? ' [ABORTED before reply]' : ''}`);
    if (r.purpose === 'conversation') {
        const lines = r.systemMessage.split('\n');
        if (prevSys) {
            const prev = new Set(prevSys.split('\n'));
            const added = lines.filter(l => !prev.has(l));
            if (added.length) out.push('[sys+] ' + added.join('\n[sys+] '));
        } else out.push('(first request: full system message in first_prompt_full.txt)');
        const cur = r.turns.map(t => t.role + '|' + t.content);
        let m = 0;
        for (let k = Math.min(cur.length, prevTurns.length); k > 0; k--) {
            let ok = true;
            for (let i = 0; i < k; i++) if (prevTurns[prevTurns.length - k + i] !== cur[i]) { ok = false; break; }
            if (ok) { m = k; break; }
        }
        for (const t of r.turns.slice(m)) out.push(`<${t.role}> ${String(t.content)}`);
        prevSys = r.systemMessage; prevTurns = cur;
    }
    if (rep) out.push(`>>> REPLY (${rep.auto ? 'auto memory text' : `after ${rep.think_s}s`}): ${rep.reply}`);
}
fs.writeFileSync(path.join(POST, 'transcript.txt'), out.join('\n') + '\n');
console.log('requests', ids.length, 'lines', out.length);
