// Integrator consistency checks (Part 1), flag on with the bench settings_overrides.
//   node check_consistency.mjs <repoRoot> <out.json>
// 1. compact docs (core block A, index block B) and full docs: no removed or hidden command; every core command exists
// 2. every example of the flag-on example set parses with the final command set (after the prompter's own processing,
//    nothing is dropped); no removed/hidden name anywhere in the examples
// 3. the !attack / !attackPlayer example mapping parses with the final !attackEntity signature and its domain
// 4. the queued-message header in the examples is the chat code's QUEUE_HEADER, every queued line has the code's format
// 5. the persona/examples/docs of a full flag-on conversing prompt name no removed/hidden command
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, outFile] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const settingsMod = await import(u('src/agent/settings.js'));
const merged = { ...rootSettings, ...benchCfg.mindcraft.settings_overrides, extended_commands: true, embedding_cache: false,
    minecraft_version: '1.21.11', host: '127.0.0.1', port: 1, auth: 'offline' };
settingsMod.setSettings(merged);
const mcdata = await import(u('src/utils/mcdata.js'));
const origErr = console.error; console.error = () => {};
const bot = mcdata.initBot('consistency_check'); bot.on('error', () => {}); bot.emit('login');
const cmd = await import(u('src/agent/commands/index.js'));
const lo = await import(u('src/agent/commands/legacy_overrides.js'));
const dl = await import(u('src/agent/commands/docs_layout.js'));
const cr = await import(u('src/agent/ext/chat_routing.js'));
const pc = await import(u('src/models/ext/prompt_content.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const res = { checks: {}, fail: [] };
const ok = (name, cond, detail) => { res.checks[name] = { ok: !!cond, detail }; if (!cond) res.fail.push(name); };
const gone = [...lo.REMOVED_COMMANDS, ...lo.hiddenCommandNames()];
const names = t => [...String(t).matchAll(/!([A-Za-z]\w*)/g)].map(m => '!' + m[1]);
const agent = { name: 'agent_01', blocked_actions: merged.blocked_actions || [] };

// 1. docs
const compact = cmd.getCommandDocs(agent);
const [blockA, rest] = compact.split(dl.INDEX_HEADER);
const coreNames = [...blockA.matchAll(/^(![A-Za-z]\w*)\(|^(![A-Za-z]\w*):/gm)].map(m => m[1] || m[2]);
const indexNames = names(rest || '');
ok('docs.compact_has_index', rest !== undefined, { core_lines: coreNames.length, index_names: indexNames.length });
ok('docs.core_list_no_gone', !dl.DEFAULT_CORE_COMMANDS.some(n => gone.includes(n)), dl.DEFAULT_CORE_COMMANDS.filter(n => gone.includes(n)));
ok('docs.core_list_all_exist', dl.DEFAULT_CORE_COMMANDS.every(n => cmd.commandExists(n)), dl.DEFAULT_CORE_COMMANDS.filter(n => !cmd.commandExists(n)));
ok('docs.compact_text_no_gone', !names(compact).some(n => gone.includes(n)), names(compact).filter(n => gone.includes(n)));
const all = cmd.getCommandNames().filter(n => !agent.blocked_actions.includes(n));
const listed = new Set([...coreNames, ...indexNames]);
ok('docs.every_command_listed', all.every(n => listed.has(n)), all.filter(n => !listed.has(n)));
ok('docs.no_unknown_listed', [...listed].every(n => cmd.commandExists(n)), [...listed].filter(n => !cmd.commandExists(n)));
const full = cmd.getFullCommandDocs(agent);
ok('docs.full_no_gone', !names(full).some(n => gone.includes(n)), names(full).filter(n => gone.includes(n)));
ok('commands.gone_not_parsed', gone.every(n => typeof cmd.parseCommandMessage(`${n}("a")`) === 'string' && !cmd.commandExists(n)), gone);
res.counts = { commands: all.length, core: coreNames.length, index: indexNames.length, gone };

// 2. examples
const raw = pc.balancedConversationExamples();
let calls = 0; const badCalls = [];
for (const [i, ex] of raw.entries()) for (const t of ex) {
    for (const n of names(t.content)) if (gone.includes(n)) badCalls.push([i, n]);
    if (t.role !== 'assistant' || !cmd.containsCommand(t.content)) continue;
    calls++;
    const r = cmd.parseCommandMessage(t.content);
    if (typeof r !== 'object' || !cmd.commandExists(r.commandName)) badCalls.push([i, t.content, r]);
}
ok('examples.all_calls_parse', badCalls.length === 0, { calls, bad: badCalls });
const profile = JSON.parse(fs.readFileSync(path.join(BENCH, 'profiles/qwen36/agent_01.json'), 'utf8'));
const p = new Prompter({ name: 'agent_01', blocked_actions: [] , history: {}, bot: {} }, profile);
p.embedding_model = null; p.skill_libary = { initSkillLibrary: async () => {} };
const savedLog = console.log; console.log = () => {};
try { await p.initExamples(); } finally { console.log = savedLog; }
ok('examples.prompter_keeps_all', JSON.stringify(p.convo_examples.examples) === JSON.stringify(raw), { used: p.convo_examples.examples.length, file: raw.length });

// 3. !attack mapping
const ae = cmd.getCommand('!attackEntity');
const paramNames = Object.keys(ae.params);
const mapped = ['!attack("zombie")', "!attackPlayer('joe')"].map(s => lo.mapRemovedCommandCalls(s).text);
const parsed = mapped.map(m => cmd.parseCommandMessage(m));
const dom = ae.params[paramNames[2]].domain;
ok('attack_mapping.signature', JSON.stringify(paramNames) === JSON.stringify(['target', 'stopAtOwnHealth', 'maxSeconds']), paramNames);
ok('attack_mapping.parses', parsed.every(r => typeof r === 'object' && r.commandName === '!attackEntity' && r.args[1] === 0 && r.args[2] === lo.ATTACK_ENTITY_MAX_SECONDS), { mapped, parsed });
ok('attack_mapping.max_in_domain', Array.isArray(dom) && dom[1] === lo.ATTACK_ENTITY_MAX_SECONDS, { domain: dom });
const optional = cmd.getCommandParamInfo ? cmd.getCommandParamInfo(ae) : null;
res.attackEntity = { params: paramNames, info: optional };

// 4. queue header
const qBlocks = raw.flat().filter(t => t.role === 'system' && /^Messages/.test(t.content));
const badQ = [];
for (const b of qBlocks) {
    const [head, ...lines] = b.content.split('\n');
    if (head !== cr.QUEUE_HEADER) badQ.push(['header', b.content]);
    for (const l of lines) {
        if (/^\(\d+ earlier message/.test(l)) continue;
        const m = l.match(/^\[(chat|whisper)\] ([A-Za-z0-9_]+): (.+)$/);
        if (!m) { badQ.push(['line', l]); continue; }
        // the same line through the code's own formatter
        const again = cr.formatQueuedMessages([{ channel: m[1], username: m[2], message: m[3] }]).split('\n')[1];
        if (again !== l) badQ.push(['format', l, again]);
    }
}
ok('queue_header.examples_equal_code', qBlocks.length > 0 && badQ.length === 0, { blocks: qBlocks.length, header: cr.QUEUE_HEADER, bad: badQ });
ok('queue_header.no_as_built_header', !JSON.stringify(raw).includes(cr.QUEUE_HEADER_AS_BUILT), null);

// 5. a full flag-on conversing prompt
p.agent.history = { memory: '', getHistory: () => [] };
p.agent.self_prompter = { isStopped: () => false, prompt: benchCfg.mindcraft.self_prompt };
p.agent.actions = { currentActionLabel: '' }; p.agent.npc = {}; p.agent.task = { task_id: null };
for (const n of ['!stats', '!entities', '!nearbyBlocks', '!inventory']) cmd.getCommand(n).perform = async () => 'STATE';
const sys = await p.replaceStrings(p._conversingTemplate(), [{ role: 'system', content: 'You are self-prompting. Respond:' }], p.convo_examples);
ok('prompt.no_gone_names', !names(sys).some(n => gone.includes(n)), names(sys).filter(n => gone.includes(n)));
ok('prompt.no_optional_word', !sys.includes('(optional'), null);
res.prompt_chars = sys.length;
fs.writeFileSync(outFile, JSON.stringify(res, null, 1));
console.error = origErr;
console.log(res.fail.length ? 'FAIL ' + res.fail.join(', ') : 'ALL OK', Object.keys(res.checks).length, 'checks');
try { bot.end(); } catch {}
process.exit(res.fail.length ? 1 : 0);
