// integrate-part1 copy of measure-tokens/render_abc.mjs for the Part 1 tree (P1): the conversing template is
// Prompter._conversingTemplate() (Q5 neutral persona) when the tree has it; examples are the tree's own word-overlap
// selection over each window ('select', the balanced set has no 'wooden pickaxe' pair) unless exMode is 'pair'; with
// modesOff the captured !stats text shows item_collecting and elbow_room off (Q10, Q11).
// usage (run from a scratch cwd: Prompter writes ./bots/<name>/): 
//   node render_p1.mjs <treeRoot> <on|off> <model> <scen.json> <out.json> [pair|select] [modesOff]
// Renders, with the tree's own Prompter (real constructor, initExamples, replaceStrings) and the bench profile
// BENCH/profiles/<model>/agent_01.json on base_profile 'assistant' + bench settings_overrides:
//   conversing prompt for each picked window, and for the *_pair windows also the real next call (two consecutive
//   calls of one agent), memory-summary prompts (5 / 10 / 20 turns), bot_responder and coding prompts.
// No network (fetch throws), no LLM, no Minecraft. The four state queries return captured real text
// (token_tools/scenarios.json); with the flag on, !stats/!nearbyBlocks are turned into the compact form queries.js
// prints in C (checked against state_cmp.mjs output, see check_compact.mjs). Examples: the pair seen in real captured
// prompts, taken from the tree's own processed example list (C rewrites example calls), so embedding selection is not
// re-run.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, flag, model, scenFile, outFile, exMode = 'pair', modesOffArg = ''] = process.argv.slice(2);
const modesOff = modesOffArg === 'modesOff';
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const TT = path.join(BENCH, 'research/optimization/token_tools');
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const settingsMod = await import(u('src/agent/settings.js'));
const merged = { ...rootSettings, ...benchCfg.mindcraft.settings_overrides };
if (flag === 'on') { merged.extended_commands = true; merged.embedding_cache = false; } else delete merged.extended_commands;
settingsMod.setSettings(merged);
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const { Examples } = await import(u('src/utils/examples.js'));
const text = await import(u('src/utils/text.js'));
const lib = await import(u('src/agent/library/index.js'));
export function compactStats(t) { // = queries.js:71,82 in C with the flag on
    t = t.replace(/(- Time: [^\n]*?)- Current Action/, '$1\n- Current Action');
    return t.replace(/Agent Modes:((?:\n- [^\n]+)+)/, (m, list) => {
        const ms = list.slice(3).split('\n- ');
        const on = ms.filter(x => x.endsWith('(ON)')).map(x => x.slice(0, -4)), off = ms.filter(x => x.endsWith('(OFF)')).map(x => x.slice(0, -5));
        return `Agent Modes on: ${on.join(', ') || 'none'}; off: ${off.join(', ') || 'none'}`; });
}
export function compactBlocks(t) { // = queries.js:139 in C with the flag on
    const lead = t.startsWith('\n') ? '\n' : ''; const lines = t.slice(lead.length).split('\n');
    if (lines[0] !== 'NEARBY_BLOCKS') return t;
    const names = [], rest = [];
    for (const l of lines.slice(1)) { if (/^- (Block Below|Block at|First Solid)/.test(l) || !l.startsWith('- ')) rest.push(l); else names.push(l.slice(2)); }
    if (names.length === 0) return t;
    return lead + 'NEARBY_BLOCKS: ' + names.join(', ') + '\n' + rest.join('\n');
}
const scen = JSON.parse(fs.readFileSync(scenFile, 'utf8'));
const S = JSON.parse(fs.readFileSync(path.join(TT, 'scenarios.json'), 'utf8')).scenarios;
const typical = S.find(s => s.id === `${model}:full_median:typical`), rich = S.find(s => s.id === `${model}:full_p90:rich`);
const compact = flag === 'on' && fs.existsSync(path.join(root, 'src/agent/commands/docs_layout.js')); // C only (B prints the old text)
const st = (base) => { const s = { ...base }; if (modesOff) s.stats = s.stats.replace('- item_collecting(ON)', '- item_collecting(OFF)').replace('- elbow_room(ON)', '- elbow_room(OFF)'); if (compact) { s.stats = compactStats(s.stats); s.nearbyBlocks = compactBlocks(s.nearbyBlocks); } return s; };
const moved = (s) => ({ ...s, stats: s.stats.replace(/x: (-?\d+)\.(\d+)/, (m, a, b) => `x: ${Number(a) + 3}.${b}`) });

const profile = JSON.parse(fs.readFileSync(path.join(BENCH, `profiles/${model}/agent_01.json`), 'utf8'));
let state = st(typical.state);
const agent = {
    name: profile.name, blocked_actions: merged.blocked_actions || [],
    history: { memory: typical.memory, getHistory: () => [] },
    self_prompter: { isStopped: () => false, prompt: benchCfg.mindcraft.self_prompt },
    actions: { currentActionLabel: 'action:collectBlocks' }, npc: {}, task: { task_id: null }, bot: {},
};
for (const [n, k] of [['!stats', 'stats'], ['!entities', 'entities'], ['!nearbyBlocks', 'nearbyBlocks'], ['!inventory', 'inventory']])
    cmd.getCommand(n).perform = async () => state[k];
const p = new Prompter(agent, profile);
p.embedding_model = null; p.skill_libary.initSkillLibrary = async () => {};
await p.initExamples();
let ex;
if (exMode === 'pair') {
    const pair = ['You are self-prompting with the goal: "Get a wooden pickaxe"', 'bobby: Craft a plank'];
    const pick = pair.map(first => p.convo_examples.examples.find(ex => ex[0].content.startsWith(first)));
    if (pick.some(x => !x)) throw new Error('example not found');
    ex = new Examples(null, 2); ex.examples = pick;
} else ex = p.convo_examples; // the tree's own selection (no embedding model: word overlap on the window)
const template = () => typeof p._conversingTemplate === 'function' ? p._conversingTemplate() : p.profile.conversing;
const cex = new Examples(null, 2); cex.examples = p.profile.coding_examples.slice(0, 2);
p.skill_libary.getRelevantSkillDocs = async (_m, n) => { const docs = await lib.getSkillDocs(); return '### RELEVANT CODE DOCS ###\n' + docs.slice(0, n).join('\n'); };
async function convo(turns) {
    const system = await p.replaceStrings(template(), turns, ex);
    const exText = await ex.createExampleMessage(turns);
    const messages = [{ role: 'system', content: system }].concat(text.strictFormat(turns));
    const docs = cmd.getCommandDocs(agent);
    const off = { docs: system.indexOf(docs), docs_end: system.indexOf(docs) + docs.length,
        memory: system.indexOf("Summarized memory:'") + "Summarized memory:'".length, stats: system.indexOf(state.stats),
        inventory: system.indexOf(state.inventory), examples: system.indexOf('Examples of how to respond') };
    const retrieved = cmd.getRetrievedCommandDocs ? cmd.getRetrievedCommandDocs(agent, turns) : { names: [], text: '' };
    return { system, messages, off, retrieved: retrieved.names, retrieved_text: retrieved.text, example_text: exText };
}
const out = { root, flag, model, scen: path.basename(scenFile), results: {} };
const nCommands = (cmd.getCommandDocs(agent).match(/^!\w+/gm) || []).length;
out.n_command_lines = nCommands;
out.command_docs = cmd.getCommandDocs(agent);
out.example_text = await ex.createExampleMessage([{ role: 'system', content: 'x' }]);
// first call of a fresh agent: one self-prompt message, empty memory
agent.history.memory = '';
const sp = { role: 'system', content: `You are self-prompting with the goal: '${benchCfg.mindcraft.self_prompt}'. Your next response MUST contain a command with this syntax: !commandName. Respond:` };
out.results.empty = await convo([sp]);
for (const [k, sc] of Object.entries(scen)) {
    state = st(k === 'full_p90' ? rich.state : typical.state);
    agent.history.memory = k === 'full_p90' ? rich.memory : typical.memory;
    const r = await convo(sc.turns);
    if (k.startsWith('pair_') && sc.next_turns) {
        const between = sc.next_turns.slice(sc.next_after_summary ? 0 : sc.turns.length);
        if (k !== 'pair_query') state = moved(state);
        if (k === 'pair_summary') agent.history.memory = rich.memory;
        r.next = await convo(sc.next_turns);
        r.between = sc.next_after_summary ? null : between;
    }
    out.results[k] = r;
}
// other prompt types
agent.history.memory = typical.memory; state = st(typical.state);
const base = scen.full_median.turns, more = scen.full_median.turns.concat(scen.full_p90.turns, scen.median.turns);
out.mem = {};
for (const n of [5, 10, 20]) out.mem[n] = [{ role: 'system', content: await p.replaceStrings(p.profile.saving_memory, null, null, more.slice(0, n)) }].concat(text.strictFormat([]));
out.br = [{ role: 'system', content: await p.replaceStrings(p.profile.bot_responder, null, null, base.concat([{ role: 'user', content: 'agent_02: hi' }])) }].concat(text.strictFormat([]));
try {
    const ct = base.concat([{ role: 'assistant', content: '!newAction("collect wood")' }]);
    out.coding = [{ role: 'system', content: await p.replaceStrings(p.profile.coding, ct, cex) }].concat(text.strictFormat(ct));
} catch (e) { out.coding = null; out.coding_error = String(e.message); }
fs.writeFileSync(outFile, JSON.stringify(out));
console.log('wrote', outFile, Object.keys(out.results).join(','), 'command lines', nCommands);
process.exit(0);
