// usage: node retrieval_stats.mjs <repoRoot> <out.json>
// Replays real Stage B histories (bots/*/histories/*.json, the turns that left the 15-message window, plus
// memory.json turns) and, for each assistant turn, computes the block-C docs that would be retrieved from the
// messages before it (flag on, compact layout, command_docs_retrieved 3). Offline; no LLM, no server.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async (x) => { throw new Error('network blocked: ' + x); };
const [root, outFile] = process.argv.slice(2);
const u = p => pathToFileURL(path.join(root, p)).href;
const rootSettings = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...rootSettings, extended_commands: true, command_docs_layout: 'compact' });
const cmd = await import(u('src/agent/commands/index.js'));
const RAW = '<BENCH>/results/raw/stageB';
const agent = { blocked_actions: rootSettings.blocked_actions };
const stats = { calls: 0, with_docs: 0, docs: 0, chars: 0, by_name: {}, per_model: {} };
for (const run of fs.readdirSync(RAW)) {
  const model = run.split('_')[0];
  const pm = stats.per_model[model] ??= { calls: 0, with_docs: 0, docs: 0, chars: 0 };
  const bots = path.join(RAW, run, 'bots');
  if (!fs.existsSync(bots)) continue;
  for (const bot of fs.readdirSync(bots)) {
    const hdir = path.join(bots, bot, 'histories');
    let turns = [];
    if (fs.existsSync(hdir)) for (const f of fs.readdirSync(hdir).sort()) {
      try { turns = turns.concat(JSON.parse(fs.readFileSync(path.join(hdir, f), 'utf8'))); } catch {}
    }
    try { turns = turns.concat(JSON.parse(fs.readFileSync(path.join(bots, bot, 'memory.json'), 'utf8')).turns || []); } catch {}
    for (let i = 1; i < turns.length; i++) {
      if (turns[i].role !== 'assistant') continue;
      const window = turns.slice(Math.max(0, i - 15), i);
      const r = cmd.getRetrievedCommandDocs(agent, window);
      for (const s of [stats, pm]) { s.calls++; if (r.names.length) { s.with_docs++; s.docs += r.names.length; s.chars += r.text.length; } }
      for (const n of r.names) stats.by_name[n] = (stats.by_name[n] || 0) + 1;
    }
  }
}
stats.by_name = Object.fromEntries(Object.entries(stats.by_name).sort((a, b) => b[1] - a[1]));
fs.writeFileSync(outFile, JSON.stringify(stats, null, 1));
console.log(JSON.stringify({ ...stats, by_name: Object.entries(stats.by_name).slice(0, 15) }, null, 0));
process.exit(0);
