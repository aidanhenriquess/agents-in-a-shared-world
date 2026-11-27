// usage (from a scratch cwd; Prompter writes ./bots/<name>/):
//   node render_full.mjs <treeRoot> <on|off> <model> <out.json> [examples: pair|select]
// Renders with the tree's own Prompter (real constructor, initExamples, replaceStrings) the bench profile
// BENCH/profiles/<model>/agent_01.json on base_profile 'assistant' + bench settings_overrides:
// conversing prompts for the token_tools scenarios of that model, memory-summary, bot_responder and coding prompts.
// The conversing template is Prompter._conversingTemplate() when the tree has it (neutral persona with the flag on),
// else profile.conversing. Examples: 'pair' = the pair seen in real captured prompts (old example set only), 'select'
// = the tree's own Examples selection without an embedding model (word overlap) over the window's turns.
// No network, no LLM, no Minecraft: the four state queries return captured real text (token_tools/scenarios.json).
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, flag, model, outFile, exMode = 'select'] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const TT = path.join(BENCH, 'research/optimization/token_tools');
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const settingsMod = await import(u('src/agent/settings.js'));
const merged = { ...rootSettings, ...benchCfg.mindcraft.settings_overrides };
if (flag === 'on') { merged.extended_commands = true; merged.embedding_cache = false; } else { delete merged.extended_commands; delete merged.craft_fix; }
settingsMod.setSettings(merged);
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const { Examples } = await import(u('src/utils/examples.js'));
const text = await import(u('src/utils/text.js'));
const lib = await import(u('src/agent/library/index.js'));
const S = JSON.parse(fs.readFileSync(path.join(TT, 'scenarios.json'), 'utf8')).scenarios.filter(s => s.for_model === model);

const profile = JSON.parse(fs.readFileSync(path.join(BENCH, `profiles/${model}/agent_01.json`), 'utf8'));
let state = S[0].state;
const agent = {
    name: profile.name, blocked_actions: merged.blocked_actions || [],
    history: { memory: '', getHistory: () => [] },
    self_prompter: { isStopped: () => false, prompt: benchCfg.mindcraft.self_prompt },
    actions: { currentActionLabel: 'action:collectBlocks' }, npc: {}, task: { task_id: null }, bot: {},
};
for (const [n, k] of [['!stats', 'stats'], ['!entities', 'entities'], ['!nearbyBlocks', 'nearbyBlocks'], ['!inventory', 'inventory']])
    cmd.getCommand(n).perform = async () => state[k];
const p = new Prompter(agent, profile);
p.embedding_model = null; p.skill_libary.initSkillLibrary = async () => {};
const savedLog = console.log; console.log = () => {};
await p.initExamples();
console.log = savedLog;
const template = typeof p._conversingTemplate === 'function' ? p._conversingTemplate() : p.profile.conversing;
p.skill_libary.getRelevantSkillDocs = async (_m, n) => { const docs = await lib.getSkillDocs(); return '### RELEVANT CODE DOCS ###\n' + docs.slice(0, n).join('\n'); };
function examplesFor(sc) {
    if (exMode === 'pair') {
        const pick = sc.example_pair.map(first => p.convo_examples.examples.find(ex => ex[0].content.startsWith(first)));
        if (pick.some(x => !x)) throw new Error('example not found');
        const ex = new Examples(null, 2); ex.examples = pick; return ex;
    }
    const ex = new Examples(null, p.convo_examples.select_num); ex.examples = JSON.parse(JSON.stringify(p.convo_examples.examples)); return ex;
}
const out = { root, flag, model, exMode, template, n_examples: p.convo_examples.examples.length, results: {} };
out.command_docs = cmd.getCommandDocs(agent);
console.log = () => {};
for (const sc of S) {
    state = sc.state; agent.history.memory = sc.memory ?? '';
    const ex = examplesFor(sc);
    const system = await p.replaceStrings(template, sc.turns, ex);
    const messages = [{ role: 'system', content: system }].concat(text.strictFormat(sc.turns));
    const exText = await examplesFor(sc).createExampleMessage(sc.turns);
    out.results[sc.id] = { system, messages, examples_text: exText };
}
const sc0 = S.find(s => s.id.includes(':full_median:')) || S[0];
state = sc0.state; agent.history.memory = sc0.memory ?? '';
out.mem = [{ role: 'system', content: await p.replaceStrings(p.profile.saving_memory, null, null, sc0.turns.slice(0, 5)) }];
out.br = [{ role: 'system', content: await p.replaceStrings(p.profile.bot_responder, null, null, sc0.turns.concat([{ role: 'user', content: 'agent_02: hi' }])) }];
const cex = new Examples(null, 2); cex.examples = p.profile.coding_examples.slice(0, 2);
try {
    const ct = sc0.turns.concat([{ role: 'assistant', content: '!newAction("collect wood")' }]);
    out.coding = [{ role: 'system', content: await p.replaceStrings(p.profile.coding, ct, cex) }].concat(text.strictFormat(ct));
} catch (e) { out.coding = null; out.coding_error = String(e.message); }
console.log = savedLog;
fs.writeFileSync(outFile, JSON.stringify(out));
console.log('wrote', outFile, Object.keys(out.results).length, 'scenarios; examples', out.n_examples);
process.exit(0);
