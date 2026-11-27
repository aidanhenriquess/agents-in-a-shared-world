// usage: node check_live.mjs <repo> <outDir>: each scripted command's result in the live history against the result
// text patterns of tests/ext_prompt_content_result_text.js
import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const [repo, out] = process.argv.slice(2);
const { RESULT_TEXT, SYSTEM_TEXT } = await import(pathToFileURL(path.join(repo, 'tests/ext_prompt_content_result_text.js')).href);
const reqs = fs.readFileSync(path.join(out, 'convo_requests.jsonl'), 'utf8').trim().split('\n').map(l => JSON.parse(l));
const seen = new Map();
for (const r of reqs) {
    const m = r.messages;
    for (let i = 0; i + 1 < m.length; i++) {
        if (m[i].role !== 'assistant') continue;
        const t = m[i].content.match(/\[(a\d)-(\d+)\] (!\w+)/);
        if (!t) continue;
        const key = `${r.agent}#${t[2]}`;
        if (seen.has(key)) continue;
        let res = String(m[i + 1].content).replace(/^SYSTEM: /, '');
        res = res.split('\n\nMessages since your last turn:')[0].trim();
        seen.set(key, { agent: r.agent, step: Number(t[2]), cmd: t[3], call: m[i].content.replace(/^\[\w+-\d+\] /, ''), res });
    }
}
let checked = 0, failed = 0;
for (const s of [...seen.values()].sort((a, b) => a.agent.localeCompare(b.agent) || a.step - b.step)) {
    const re = RESULT_TEXT[s.cmd];
    let verdict = 'not in the examples';
    if (re) { checked++; verdict = re.test(s.res) ? 'MATCH' : (failed++, 'NO MATCH'); }
    else if (SYSTEM_TEXT.some(x => x.test(s.res))) verdict = 'matches a system-turn form';
    console.log(`${s.agent} ${String(s.step).padStart(2)} ${s.call}\n   -> ${JSON.stringify(s.res)}\n   ${verdict}`);
}
console.log(`\n${checked} results of example commands checked, ${failed} did not match`);
