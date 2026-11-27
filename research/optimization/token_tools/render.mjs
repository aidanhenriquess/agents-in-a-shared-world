// usage: node render.mjs <repoRoot> <on|off> <scenarios.json> <out.json>
// Renders the real Mindcraft prompts (conversing, saving_memory, bot_responder, coding) with the repo's own
// Prompter.replaceStrings for the benchmark profiles (BENCH/profiles/<model>/agent_01.json on base_profile
// 'assistant', bench settings_overrides), and records where each section sits in the system prompt.
// No network, no LLM, no Minecraft: the four state queries (!stats, !entities, !nearbyBlocks, !inventory) return
// real outputs captured from benchmark runs (scenario file); examples are the pair given in the scenario
// (the pair seen in real captured prompts), so selection by embedding is not re-run.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const [root, flag, scenFile, outFile] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const BENCH = '<BENCH>';
const benchCfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const rootSettings = (await import(u('settings.js'))).default;
const settingsMod = await import(u('src/agent/settings.js'));
const merged = { ...rootSettings, ...benchCfg.mindcraft.settings_overrides };
if (flag === 'on') merged.extended_commands = true; else delete merged.extended_commands;
settingsMod.setSettings(merged);
const cmd = await import(u('src/agent/commands/index.js'));
const { Prompter } = await import(u('src/models/prompter.js'));
const { Examples } = await import(u('src/utils/examples.js'));
const text = await import(u('src/utils/text.js'));
const lib = await import(u('src/agent/library/index.js'));
let mapEx = x => x;
if (flag === 'on') {
    try { mapEx = (await import(u('src/agent/commands/legacy_overrides.js'))).mapRemovedCommandsInExamples; } catch { /* older tree */ }
}
const scen = JSON.parse(fs.readFileSync(scenFile, 'utf8'));

function loadProfile(model) {
    const defaults = JSON.parse(fs.readFileSync(path.join(root, 'profiles/defaults/_default.json'), 'utf8'));
    const base = JSON.parse(fs.readFileSync(path.join(root, 'profiles/defaults/assistant.json'), 'utf8'));
    for (const k in defaults) if (base[k] === undefined) base[k] = defaults[k];
    const prof = JSON.parse(fs.readFileSync(path.join(BENCH, `profiles/${model}/agent_01.json`), 'utf8'));
    for (const k in base) if (prof[k] === undefined) prof[k] = base[k];
    return prof;
}

const out = { root, flag, results: [] };
for (const model of ['qwen36', 'andy42']) {
    const profile = loadProfile(model);
    const examplesAll = mapEx(profile.conversation_examples);
    for (const sc of scen.scenarios) {
        if (sc.for_model && sc.for_model !== model) continue;
        const st = sc.state;
        cmd.getCommand('!stats').perform = async () => st.stats;
        cmd.getCommand('!entities').perform = async () => st.entities;
        cmd.getCommand('!nearbyBlocks').perform = async () => st.nearbyBlocks;
        cmd.getCommand('!inventory').perform = async () => st.inventory;
        const agent = {
            name: profile.name, blocked_actions: merged.blocked_actions || [],
            history: { memory: sc.memory ?? '', getHistory: () => JSON.parse(JSON.stringify(sc.turns)) },
            self_prompter: { isStopped: () => false, prompt: benchCfg.mindcraft.self_prompt },
            actions: { currentActionLabel: sc.action_label ?? 'action:collectBlocks' },
            npc: {}, task: { task_id: null },
        };
        const pick = sc.example_pair.map(first => examplesAll.find(ex => ex[0].content.startsWith(first)));
        if (pick.some(x => !x)) throw new Error('example not found: ' + sc.example_pair);
        const ex = new Examples(null, 2); ex.examples = pick; ex.select_num = 2;
        const cex = new Examples(null, 2); cex.examples = profile.coding_examples.slice(0, 2); cex.select_num = 2;
        const fake = { agent, profile, skill_libary: { getRelevantSkillDocs: async (_m, n) => {
            const docs = await lib.getSkillDocs(); return '### RELEVANT CODE DOCS ###\n' + docs.slice(0, n).join('\n'); } } };
        const turns = sc.turns;
        const system = await Prompter.prototype.replaceStrings.call(fake, profile.conversing, turns, ex);
        const vals = {
            COMMAND_DOCS: cmd.getCommandDocs(agent),
            STATS: st.stats + '\n' + st.entities + '\n' + st.nearbyBlocks,
            INVENTORY: st.inventory,
            EXAMPLES: await ex.createExampleMessage(turns),
            MEMORY: agent.history.memory,
            SELF_PROMPT: `YOUR CURRENT ASSIGNED GOAL: "${benchCfg.mindcraft.self_prompt}"\n`,
        };
        const sections = [];
        for (const [k, v] of Object.entries(vals)) {
            if (!v) continue;
            const i = system.indexOf(v);
            if (i < 0) throw new Error('section not found ' + k);
            sections.push({ name: k, start: i, end: i + v.length });
        }
        const s0 = system.indexOf(vals.STATS);
        const modesAt = system.indexOf('Agent Modes:', s0);
        const entAt = system.indexOf(st.entities, s0), nbAt = system.indexOf(st.nearbyBlocks, entAt);
        sections.push({ name: 'STATS.stats_core', start: s0, end: modesAt, sub: true });
        sections.push({ name: 'STATS.agent_modes', start: modesAt, end: entAt, sub: true });
        sections.push({ name: 'STATS.entities', start: entAt, end: nbAt, sub: true });
        sections.push({ name: 'STATS.nearbyBlocks', start: nbAt, end: nbAt + st.nearbyBlocks.length, sub: true });
        const d0 = system.indexOf(vals.COMMAND_DOCS);
        const cmdStarts = [...vals.COMMAND_DOCS.matchAll(/^!\w+:/gm)].map(m => ({ name: m[0].slice(0, -1), at: d0 + m.index }));
        sections.push({ name: 'DOCS.header', start: d0, end: cmdStarts[0].at, sub: true });
        cmdStarts.forEach((c, j) => sections.push({ name: 'DOC' + c.name, start: c.at,
            end: j + 1 < cmdStarts.length ? cmdStarts[j + 1].at : d0 + vals.COMMAND_DOCS.length, sub: true, doc: true }));
        const messages = [{ role: 'system', content: system }].concat(text.strictFormat(turns));
        const chunk = turns.slice(0, 5);
        const memPrompt = await Prompter.prototype.replaceStrings.call(fake, profile.saving_memory, null, null, chunk);
        const brPrompt = await Prompter.prototype.replaceStrings.call(fake, profile.bot_responder, null, null,
            turns.concat([{ role: 'user', content: 'agent_02: hi' }]));
        let codingPrompt = null;
        try {
            const ct = turns.concat([{ role: 'assistant', content: '!newAction("collect wood")' }]);
            codingPrompt = await Prompter.prototype.replaceStrings.call(fake, profile.coding, ct, cex);
        } catch (e) { codingPrompt = 'ERROR ' + e.message; }
        out.results.push({ model, scenario: sc.id, system, sections, messages, n_commands: cmdStarts.length,
            mem_messages: [{ role: 'system', content: memPrompt }].concat(text.strictFormat([])),
            br_messages: [{ role: 'system', content: brPrompt }].concat(text.strictFormat([])),
            coding_messages: [{ role: 'system', content: codingPrompt }].concat(text.strictFormat(turns)) });
    }
}
fs.writeFileSync(outFile, JSON.stringify(out));
console.log('wrote', outFile, out.results.length, 'results; commands', out.results[0]?.n_commands);
process.exit(0);
