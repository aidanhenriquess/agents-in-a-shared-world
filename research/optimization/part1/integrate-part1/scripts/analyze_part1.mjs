// Checks of an integrate-part1 live run (live_part1.mjs output folder). Writes checks.json and prints a table.
//   node analyze_part1.mjs <runDir>
import fs from 'fs';
import path from 'path';
import { pathToFileURL } from 'url';

const RUN = path.resolve(process.argv[2]);
const REPO = '<BENCH>/mindcraft-ce';
const u = p => pathToFileURL(path.join(REPO, p)).href;
const { stringifyTurns } = await import(u('src/utils/text.js'));
const { REMOVED_COMMANDS, HIDDEN_COMMANDS, INVENTORY_CREATIVE_LINE, DESCRIPTION_OVERRIDES } = await import(u('src/agent/commands/legacy_overrides.js'));
const { QUEUE_HEADER, QUEUE_HEADER_AS_BUILT } = await import(u('src/agent/ext/chat_routing.js'));
const balanced = JSON.parse(fs.readFileSync(path.join(REPO, 'profiles/defaults/extended/conversation_examples_balanced.json'), 'utf8')).conversation_examples;
const persona = JSON.parse(fs.readFileSync(path.join(REPO, 'profiles/defaults/extended/neutral_persona.json'), 'utf8')).replacements;
const A = 'agent_01', B = 'agent_02';
const readJsonl = f => fs.existsSync(f) ? fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean) : [];
const run = JSON.parse(fs.readFileSync(path.join(RUN, 'run.json'), 'utf8'));
const S = run.steps;
const reqs = readJsonl(path.join(RUN, 'stub_requests.jsonl')).filter(r => r.purpose === 'conversation');
const ev = { [A]: readJsonl(path.join(RUN, 'bench', `${A}.jsonl`)), [B]: readJsonl(path.join(RUN, 'bench', `${B}.jsonl`)) };
const player = readJsonl(path.join(RUN, 'player.jsonl'));
const serverLog = fs.readFileSync(path.join(RUN, 'server_out.log'), 'utf8');
const mcLog = fs.readFileSync(path.join(RUN, 'mindcraft_console.log'), 'utf8');
const sysOf = sha => fs.readFileSync(path.join(RUN, 'systems', `${sha}.txt`), 'utf8');
const M = run.marks;
const checks = [];
const check = (id, item, ok, detail) => { checks.push({ id, item, ok: !!ok, detail }); };

// ---------- settings (Q1, Q41)
check('Q1', 'bench settings_overrides used: extended_commands true', run.settings?.extended_commands === true, { extended_commands: run.settings?.extended_commands });
// ---------- system prompts (Q5, Q7, Q17, Q18, Q23 wording)
const SCRIPTED = /(Hello world! I am|^Exiting\.|^Restarting\.|Agent did not use command|Shutting up\.|Picking up item!|Fighting \w+!|I'm stuck!|I'm free\.|I'm dying!|Aaa! A |Hunting \w+!|I'm on fire!|ahhhh that's better|Could not move \d+ blocks away|\*\w+ used \w+\*)/;
const PERSONA_WORDS = /friendly|casual|robot|refuse|extremely important|deep breath|have fun|AI Minecraft bot|converse with players|Sure,|pretend to be someone else/;
const exBlocks = new Set(balanced.map(ex => stringifyTurns(ex)));
for (const agent of [A, B]) {
    const shas = [...new Set(reqs.filter(r => r.agent === agent).map(r => r.sha))];
    const systems = shas.map(sysOf);
    const intro = agent === A ? persona[1].to.replace('$NAME', agent) : persona[0].to.replace('$NAME', agent);
    const rules = persona[2].to.replaceAll('$NAME', agent);
    check('Q5', `${agent}: neutral intro and rules in every system prompt (${agent === A ? 'static_first' : 'default order'})`,
        systems.length > 0 && systems.every(s => s.startsWith(intro) && s.includes(rules) && (agent !== A || s.includes(`Your name is ${agent}.`))),
        { prompts: systems.length, intro });
    check('Q5', `${agent}: no persona words`, systems.every(s => !PERSONA_WORDS.test(s)), systems.map(s => (s.match(PERSONA_WORDS) || [])[0]).filter(Boolean));
    const prefixes = new Set(systems.map(s => s.split('YOUR CURRENT ASSIGNED GOAL')[0]));
    check('Q5', `${agent}: one static prefix before the goal line`, prefixes.size === 1, { distinct: prefixes.size, chars: [...prefixes].map(p => p.length) });
    let blocks = 0, bad = [];
    for (const s of systems) {
        const exPart = s.split('Examples of how to respond:\n')[1];
        if (!exPart) { bad.push('no examples block'); continue; }
        for (const b of exPart.split(/\nConversation Begin:/)[0].split(/\n?Example \d+:\n/).filter(x => x.trim())) {
            blocks++; if (!exBlocks.has(b.trim())) bad.push(b.slice(0, 80));
        }
    }
    check('Q7', `${agent}: every example shown is from the balanced set`, blocks > 0 && bad.length === 0, { blocks, bad: bad.slice(0, 3) });
    const gone = [...REMOVED_COMMANDS, ...HIDDEN_COMMANDS];
    const named = systems.flatMap(s => [...s.matchAll(/!([A-Za-z]\w*)/g)].map(m => '!' + m[1])).filter(n => gone.includes(n));
    check('Q17/Q18', `${agent}: no removed or hidden command in any system prompt`, named.length === 0, [...new Set(named)]);
    check('Q23', `${agent}: no "(optional" wording in system prompts`, systems.every(s => !s.includes('(optional')), null);
    check('Q13', `${agent}: no mode or scripted line in any prompt (system or history)`,
        reqs.filter(r => r.agent === agent).every(r => (r.messages || []).every(m => !String(m.content).split('\n').some(l => /^\[(chat|whisper)\] /.test(l) && SCRIPTED.test(l.replace(/^\[\w+\] \w+: /, ''))))),
        null);
}
// ---------- command results
const has = (s, re) => typeof s === 'string' && re.test(s);
check('Q17', '!startConversation / !endConversation do not exist', S.Q17?.start && S.Q17?.end, { start: S.Q17?.start?.text, end: S.Q17?.end?.text });
check('Q18', '!newAction does not exist (coding off)', S.Q18?.newAction, S.Q18?.newAction?.text);
const sd = S.Q9_Q23_searchDocs?.results || [];
check('Q9', '!searchDocs("digDown") shows the neutral description', sd.some(r => has(r, new RegExp(DESCRIPTION_OVERRIDES['!digDown'].replace(/[.+()]/g, '\\$&')))), sd.map(r => String(r).slice(0, 220)));
check('Q23', '!searchDocs("findEntities") shows "(default 16)"', sd.some(r => has(r, /radius[^\n]*\(default 16\)/)), null);
check('Q9', 'creative-mode !inventory prints the neutral line', has(S.Q9_creative?.result, new RegExp(INVENTORY_CREATIVE_LINE.replace(/[.()]/g, '\\$&'))), S.Q9_creative?.result);
check('Q24', '!getCraftingPlan("stick") runs with the quantity left out', has(S.Q24?.result, /stick/) && !has(S.Q24?.result, /requires|not a command|was given/), S.Q24?.result?.slice(0, 200));
check('Q45', '!inventory lists worn armor once (under WEARING); a carried spare counts', has(S.Q45?.inventory, /- iron_helmet: 1\n/) && !has(S.Q45?.inventory, /- iron_boots/) && has(S.Q45?.inventory, /Head: iron_helmet/) && has(S.Q45?.inventory, /Feet: iron_boots/), S.Q45?.inventory);
check('Q45', '!getCraftingPlan counts only the carried helmet', has(S.Q45?.plan, /You already have 1 iron_helmet/), S.Q45?.plan?.slice(0, 200));
check('Q26', '!breakBlocksInRegion leaves the drops by default', /passed\. Count: [1-9]/.test(S.Q26?.items_on_ground_after_default || '') && has(S.Q26?.default_result, /3/), S.Q26);
check('Q26', 'pickup=true collects the drops', S.Q26?.items_on_ground_after_pickup === 'failed' && has(S.Q26?.pickup_result, /dirt/), null);
check('Q28', '!placeBlockAt without replace: occupied', has(S.Q28?.without_replace, /occupied by stone/), S.Q28?.without_replace);
check('Q28', '!placeBlockAt replace=true breaks then places', has(S.Q28?.with_replace, /Broke stone( \([^)]*\))?, then placed oak_planks/i) && S.Q28?.cell_is_planks === 'passed', S.Q28?.with_replace);
const elog = S.Q32?.event_log || '';
const lidLines = elog.split('\n').filter(l => /chest|lid/i.test(l));
check('Q32', 'chestLidMove: own open lists no player; Steve\'s open lists Steve; the recording bot is never listed', lidLines.some(l => /players near: none/.test(l)) && lidLines.some(l => /Steve/.test(l)) && !lidLines.some(l => /players near:[^\n]*agent_01/.test(l)), lidLines);
const fe = S.Q23_findEntities?.result || '';
check('Q23', '!findEntities("cow") uses radius 16: the cow at 10 m, not the one at 25 m', (fe.match(/ cow at /g) || []).length === 1 && /\(10(\.\d)?m\)/.test(fe) && !/\(25(\.\d)?m\)/.test(fe), fe.slice(0, 300));
check('Q41', 'crafting result reads the count after the craft', has(S.Q41?.result, /Successfully crafted oak_planks, you now have 4 oak_planks/), S.Q41?.result);
// ---------- modes (Q10, Q11, Q13)
for (const agent of [A, B]) {
    const mi = ev[agent].find(e => e.event === 'modes_init');
    check('Q10/Q11', `${agent}: item_collecting and elbow_room start off (modes_init)`, mi && ['item_collecting', 'elbow_room'].every(m => mi.started_off?.includes(m)) && mi.modes?.item_collecting === false && mi.modes?.elbow_room === false, mi && { started_off: mi.started_off, scripted_chat_off: mi.scripted_chat_off });
}
check('Q10', 'dropped items 4 blocks away are not picked up (mode off)', /passed\. Count: [1-9]/.test(S.Q10?.items_after_20s_off || '') && S.Q10?.activations_off === 0, S.Q10);
check('Q10', '!setMode("item_collecting", true) turns it back on', S.Q10?.items_after_setMode_on === 'failed' && S.Q10?.activations_on >= 1 && has(S.Q10?.inventory_after, /cobblestone: 8/), null);
check('Q11', 'a player standing on agent_02 for 20 s does not move it', S.Q11?.moved !== null && S.Q11?.moved < 0.5 && S.Q11?.activations === 0 && S.Q11?.decisions_during >= 2, S.Q11);
const zw = [M.zombie - 1, M.wall];
const zEv = ev[A].filter(e => e.t_wall >= zw[0] && e.t_wall <= zw[1]);
check('Q13', '"Fighting zombie!" goes to the operators\' log (scripted_line kind mode) when self_defense fights', zEv.some(e => e.event === 'mode_activation' && e.mode === 'self_defense') && zEv.some(e => e.event === 'scripted_line' && e.kind === 'mode' && /Fighting zombie/.test(e.text)),
    { activations: zEv.filter(e => e.event === 'mode_activation').map(e => e.mode), lines: zEv.filter(e => e.event === 'scripted_line').map(e => e.text) });
// ---------- public chat: no scripted or mode line, from any agent, over the whole run
const agentChat = player.filter(p => p.ev === 'chat' && p.from !== 'Steve').map(p => `${p.from}: ${p.text}`);
const serverChat = serverLog.split('\n').filter(l => /INFO\]: (\[Not Secure\] )?<agent_0\d> /.test(l)).map(l => l.replace(/^.*INFO\]: (\[Not Secure\] )?/, ''));
const scriptedInChat = [...agentChat, ...serverChat].filter(l => SCRIPTED.test(l.replace(/^<?\w+>?:? /, '').trim()));
check('Q13', 'no mode line or scripted line in public chat (player view and server chat log)', scriptedInChat.length === 0, { agent_lines_seen_by_player: agentChat.length, server_chat_lines: serverChat.length, scripted: scriptedInChat.slice(0, 5) });
const kinds = agent => [...new Set(ev[agent].filter(e => e.event === 'scripted_line').map(e => e.kind))];
check('Q13', 'scripted lines logged: spawn (both), clean_kill + typed_command_reply (agent_01), stfu + self_prompt_stopped (agent_02)',
    ['spawn', 'clean_kill', 'typed_command_reply'].every(k => kinds(A).includes(k)) && ['spawn', 'stfu', 'self_prompt_stopped'].every(k => kinds(B).includes(k)), { [A]: kinds(A), [B]: kinds(B) });
// ---------- Q8
check('Q8', '!goToCoordinates goes through the dirt wall (no detour search)', S.Q8?.wall_blocks_broken >= 1 && S.Q8?.end_pos?.z >= 9 && !has(S.Q8?.result, /non-destructive/), S.Q8);
// ---------- Q16 (b): nothing wakes an agent; every message is shown in a queued block before the recipient's next call
const decisions = agent => ev[agent].filter(e => e.event === 'decision');
for (const agent of [A, B]) {
    const others = decisions(agent).filter(e => e.source !== 'self');
    check('Q16b', `${agent}: every model call is self-prompted (no decision started by a message)`, decisions(agent).length > 0 && others.length === 0, { decisions: decisions(agent).length, not_self: others.map(e => e.source) });
    const userTurns = reqs.filter(r => r.agent === agent).flatMap(r => (r.messages || []).filter(m => m.role === 'user').flatMap(m => String(m.content).split('\n').filter(l => /^(Steve|agent_0\d|ADMIN): /.test(l))));
    check('Q16b', `${agent}: no chat message arrives as its own "name: text" turn`, userTurns.length === 0, userTurns.slice(0, 3));
}
const sent = player.filter(p => p.ev === 'send' && p.channel !== 'ui');
const expect = [];
for (const s of sent) {
    const ch = s.channel === 'whisper' ? 'whisper' : 'chat';
    const to = s.channel === 'whisper' ? [s.to] : [A, B];
    for (const r of to) expect.push({ to: r, line: `[${ch}] Steve: ${s.text}`, t: s.t });
}
const tagTime = tag => { const r = reqs.find(x => x.reply && x.reply.includes(tag)); return r ? r.t_start : null; };
expect.push({ to: A, line: '[whisper] agent_02: note from agent_02 #b1', t: tagTime('#b1') }, { to: B, line: '[chat] agent_01: public from agent_01 #a1', t: tagTime('#a1') });
const shown = expect.map(x => {
    const first = reqs.filter(r => r.agent === x.to && r.t_start >= (x.t ?? 0)).find(r => (r.messages || []).some(m => String(m.content).includes(x.line)));
    const inBlock = first && (first.messages || []).some(m => { const c = String(m.content); const i = c.indexOf(x.line); return i > 0 && c.lastIndexOf(QUEUE_HEADER, i) >= 0; });
    return { ...x, shown_after_s: first ? +(first.t_start - x.t).toFixed(1) : null, in_queued_block: !!inBlock };
});
check('Q16b', 'every chat line and whisper (player and agents) is shown to its recipient in a "Messages since your last turn:" block',
    shown.length >= 10 && shown.every(x => x.shown_after_s !== null && x.in_queued_block), shown);
const abortedBeforeEnd = readJsonl(path.join(RUN, 'stub_requests.jsonl')).filter(r => r.aborted && r.t < M.end);
check('Q16b', 'no request was aborted before the shutdown (nothing cancels a call)', abortedBeforeEnd.length === 0, { before_end: abortedBeforeEnd.length, all: run.stub_stats?.aborted });
check('Q16b', 'the old agents-only header never appears', reqs.every(r => (r.messages || []).every(m => !String(m.content).includes(QUEUE_HEADER_AS_BUILT))), null);
const stopRun = [A, B].flatMap(a => ev[a].filter(e => e.event === 'command_result' && e.command === '!stop' && e.t_wall >= (M.chat || 0)));
check('Q16b', 'a player\'s typed "!stop #h3" is queued as text, not run', stopRun.length === 0, { stop_results: stopRun.length });
check('Q16b', '!stfu ends at the next queued message (shut_up_ended)', ev[B].some(e => e.event === 'shut_up_ended'), null);
// ---------- misc
const ck = ev[A].find(e => e.event === 'clean_kill' && e.t_wall >= M.restart);
const back = ck && ev[A].some(e => e.event === 'agent_start' && e.t_wall > ck.t_wall);
check('restart', '!restart: agent_01 exited (clean_kill) and a new process started; Steve saw it in game again', ck && back && S.restart?.back, { clean_kill: ck?.msg, restarted: back, seen_back: S.restart?.back });
const evNames = new Set([...ev[A], ...ev[B]].map(e => e.event));
check('bench', 'new bench events present: modes_init, chat_in, chat_queue_shown, scripted_line, shut_up_ended', ['modes_init', 'chat_in', 'chat_queue_shown', 'scripted_line', 'shut_up_ended'].every(e => evNames.has(e)), [...evNames].sort());
check('noLLM', 'no request to LM Studio (port 1234); every model call went to the stub', !/:1234/.test(mcLog) && run.stub_stats?.chat > 0, run.stub_stats);
check('server', 'Paper stopped with exit code 0', run.server_exit === 0, run.server_exit);

const passed = checks.filter(c => c.ok).length;
fs.writeFileSync(path.join(RUN, 'checks.json'), JSON.stringify({ passed, total: checks.length, checks }, null, 1));
for (const c of checks) console.log(`${c.ok ? 'PASS' : 'FAIL'}  ${c.id.padEnd(8)} ${c.item}${c.ok ? '' : '  ' + JSON.stringify(c.detail)?.slice(0, 400)}`);
console.log(`\n${passed} of ${checks.length} checks pass`);
