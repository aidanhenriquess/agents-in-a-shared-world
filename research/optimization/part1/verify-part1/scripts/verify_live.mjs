// verify-part1: my own checks over a live_verify.mjs run folder (extras X1-X4 and independent cross-checks).
import fs from 'fs'; import path from 'path';
const RUN = path.resolve(process.argv[2]);
const A = 'agent_01', B = 'agent_02';
const rd = f => fs.existsSync(f) ? fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean) : [];
const run = JSON.parse(fs.readFileSync(path.join(RUN, 'run.json'), 'utf8'));
const S = run.steps, M = run.marks;
const all = rd(path.join(RUN, 'stub_requests.jsonl'));
const reqs = all.filter(r => r.purpose === 'conversation');
const ev = { [A]: rd(path.join(RUN, 'bench', `${A}.jsonl`)), [B]: rd(path.join(RUN, 'bench', `${B}.jsonl`)) };
const player = rd(path.join(RUN, 'player.jsonl'));
const serverLog = fs.readFileSync(path.join(RUN, 'server_out.log'), 'utf8');
const mc = fs.readFileSync(path.join(RUN, 'mindcraft_console.log'), 'utf8');
const sys = f => fs.readFileSync(path.join(RUN, 'systems', f), 'utf8');
const systemsOf = agent => [...new Set(reqs.filter(r => r.agent === agent).map(r => r.sha))].map(s => sys(`${s}.txt`));
const out = []; const chk = (id, what, ok, detail) => out.push({ id, what, ok: !!ok, detail });
// X1
chk('X1', "a player's whispered '!inventory #h6' is not run by agent_02", S.X1 && S.X1.inventory_runs_B === 0, S.X1);
// X2
const stayOk = S.X2?.stay_result !== undefined && !/interrupt|stopped/i.test(String(S.X2?.stay_result ?? ''));
chk('X2', 'a chat line during !stay(15) stops nothing and starts no model call', S.X2 && S.X2.calls_A_during === 0 && S.X2.stay_cmd_t && (S.X2.stay_cmd_t - S.X2.t_queued) >= 14, S.X2);
const h7 = reqs.filter(r => r.agent === A && (r.messages || []).some(m => String(m.content).includes('[chat] Steve: during action #h7')));
chk('X2', '#h7 reaches agent_01 in a queued block after the action', h7.length > 0 && S.X2?.stay_cmd_t && h7[0].t_start >= S.X2.stay_cmd_t - 0.5, { first_after_s: h7[0] ? +(h7[0].t_start - (S.X2?.stay_cmd_t || 0)).toFixed(1) : null });
// X3
chk('X3', 'crafting a wooden_pickaxe at a crafting table works (craft fix path)', /Successfully crafted wooden_pickaxe/.test(S.X3?.craft || '') && /wooden_pickaxe: 1/.test(S.X3?.inventory || ''), S.X3);
// X4
chk('X4', '!travelTo reaches the target; !goToPlayer reaches Steve', /success/i.test(S.X4?.travel || '') && S.X4?.pos_after_travel && Math.abs(S.X4.pos_after_travel.z - 14.5) < 2.5 && /reached|You have/i.test(S.X4?.goToPlayer || ''), S.X4);
// prompts
const GONE = /!(startConversation|endConversation|newAction|attackPlayer|placeHere)\b|!attack\(/;
const PERSONA = /friendly|robot|refuse|extremely important|deep breath|have fun|AI Minecraft bot|converse with players|assistant/i;
for (const ag of [A, B]) {
  const ss = systemsOf(ag);
  chk('P', `${ag}: ${ss.length} distinct system prompts: no removed/hidden command, no persona word, no '(optional'`, ss.length > 0 && ss.every(s => !GONE.test(s) && !PERSONA.test(s) && !s.includes('(optional')), ss.map(s => (s.match(GONE) || s.match(PERSONA) || [])[0]).filter(Boolean).slice(0, 5));
  const botCtx = [...new Set(ss.flatMap(s => [...s.matchAll(/[^\n]{0,40}\b[Bb]ots?\b[^\n]{0,40}/g)].map(m => m[0])))];
  chk('P', `${ag}: every remaining 'bot' word in system prompts (listed)`, true, botCtx.slice(0, 10));
  const hdrs = new Set(reqs.filter(r => r.agent === ag).flatMap(r => (r.messages || []).flatMap(m => (String(m.content).match(/Messages[^\n:]*:/g) || []))));
  chk('P', `${ag}: queued-block header in history is only 'Messages since your last turn:'`, [...hdrs].every(h => h === 'Messages since your last turn:'), [...hdrs]);
  // no in-game chat ever arrives as its own user turn; every request's last message is not a raw chat line
  const userChat = reqs.filter(r => r.agent === ag).flatMap(r => (r.messages || []).filter(m => m.role === 'user' && /^(Steve|agent_0\d)\b/.test(String(m.content))));
  chk('Q16b', `${ag}: 0 user turns that are a chat line`, userChat.length === 0, userChat.slice(0, 2));
  const dec = ev[ag].filter(e => e.event === 'decision');
  chk('Q16b', `${ag}: decisions by source`, true, dec.reduce((a, e) => (a[e.source] = (a[e.source] || 0) + 1, a), {}));
  const ci = ev[ag].filter(e => e.event === 'chat_in');
  chk('Q16b', `${ag}: chat_in routes`, ci.length > 0 && ci.every(e => e.route === 'queue'), ci.reduce((a, e) => (a[`${e.route}:${e.from_agent ? 'agent' : 'player'}:${e.channel}`] = (a[`${e.route}:${e.from_agent ? 'agent' : 'player'}:${e.channel}`] || 0) + 1, a), {}));
  const mi = ev[ag].filter(e => e.event === 'modes_init');
  chk('Q10/11', `${ag}: modes_init (every start)`, mi.length > 0 && mi.every(e => e.modes.item_collecting === false && e.modes.elbow_room === false && e.scripted_chat_off === true && e.narrate_modes_in_chat === false), mi.map(e => ({ started_off: e.started_off, unstuck: e.modes.unstuck, self_defense: e.modes.self_defense })));
}
// every Steve message reaches each intended recipient (independently matched)
const sent = player.filter(p => p.ev === 'send' && p.channel !== 'ui');
const miss = [];
for (const s of sent) for (const to of (s.channel === 'whisper' ? [s.to] : [A, B])) {
  const line = `[${s.channel === 'whisper' ? 'whisper' : 'chat'}] Steve: ${s.text}`;
  const r = reqs.find(r => r.agent === to && r.t_start >= s.t && (r.messages || []).some(m => String(m.content).includes(line)));
  if (!r) { // a recipient that restarted may have it in the saved message log only
    miss.push({ to, line });
  }
}
chk('Q16b', `every Steve line (${sent.length} sends) reaches each recipient's prompt`, miss.length === 0, miss);
// public chat seen by the server: all agent lines, none scripted
const agentLines = serverLog.split('\n').filter(l => /INFO\]: (\[Not Secure\] )?<agent_0\d> /.test(l)).map(l => l.replace(/^.*INFO\]: (\[Not Secure\] )?/, ''));
const SCRIPT = /Hello world|Exiting\.|Restarting\.|Shutting up|Agent did not use|Picking up item|Fighting|I'm stuck|I'm free|I'm dying|Aaa!|Hunting|on fire|that's better|Could not move|\*\w+ used /;
chk('Q13', `server chat: ${agentLines.length} agent lines, none scripted`, agentLines.length > 0 && !agentLines.some(l => SCRIPT.test(l)), { sample: agentLines.slice(0, 6), scripted: agentLines.filter(l => SCRIPT.test(l)).slice(0, 5) });
const sl = [A, B].flatMap(a => ev[a].filter(e => e.event === 'scripted_line').map(e => `${a}:${e.kind}:${String(e.text).slice(0, 40)}`));
chk('Q13', 'scripted_line events (operators log)', sl.length > 0, [...new Set(sl)].slice(0, 20));
chk('noLLM', 'no :1234 in the Mindcraft console; stub served every call', !/:1234|localhost:1234/.test(mc), run.stub_stats);
chk('server', 'Paper exit code 0', run.server_exit === 0, run.server_exit);
const pass = out.filter(c => c.ok).length;
fs.writeFileSync(path.join(RUN, 'verify_checks.json'), JSON.stringify({ pass, total: out.length, checks: out }, null, 1));
for (const c of out) console.log(`${c.ok ? 'PASS' : 'FAIL'} ${c.id.padEnd(7)} ${c.what}  ${JSON.stringify(c.detail)?.slice(0, 600)}`);
console.log(`${pass} of ${out.length}`);
