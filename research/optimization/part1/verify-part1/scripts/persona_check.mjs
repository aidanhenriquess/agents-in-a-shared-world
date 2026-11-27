// Independent Q5/Q7 check: flag-on conversing template of each bench profile vs the accepted drafts.
import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const REPO = '<BENCH>/mindcraft-ce';
const BENCH = '<BENCH>';
const u = p => pathToFileURL(path.join(REPO, p)).href;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ extended_commands: true });
const pc = await import(u('src/models/ext/prompt_content.js'));
const draft = JSON.parse(fs.readFileSync(path.join(BENCH, 'research/optimization/question_evidence/prompt-framing/conversing_neutral.json'), 'utf8'));
const out = {};
for (const m of ['qwen36', 'andy42']) {
  const prof = JSON.parse(fs.readFileSync(path.join(BENCH, `profiles/${m}/agent_01.json`), 'utf8'));
  let conv = prof.conversing;
  if (conv === undefined) { const def = JSON.parse(fs.readFileSync(path.join(REPO, 'profiles/defaults/_default.json'), 'utf8')); conv = def.conversing; out[m + '_source'] = '_default.json'; }
  else out[m + '_source'] = 'profile';
  const { text, replaced } = pc.neutralConversing(conv);
  out[m] = { replaced, eq_static_first: text === draft.draft_static_first, eq_default: text === draft.draft_default_order,
    eq_fact_static: text === draft.draft_static_first_with_fact_line, eq_fact_default: text === draft.draft_default_order_with_fact_line };
}
// Q7 examples vs draft
const built = pc.balancedConversationExamples();
const dr = JSON.parse(fs.readFileSync(path.join(BENCH, 'research/optimization/question_evidence/prompt-framing/conversation_examples_balanced.json'), 'utf8'));
const dex = dr.conversation_examples || dr.examples || dr;
let diffs = [], nonSys = 0;
for (let i = 0; i < Math.max(built.length, dex.length); i++) {
  const a = built[i] || [], b = dex[i] || [];
  for (let j = 0; j < Math.max(a.length, b.length); j++) {
    if (JSON.stringify(a[j]) !== JSON.stringify(b[j])) { diffs.push({ i, j, role: a[j]?.role, built: a[j]?.content, draft: b[j]?.content }); if (a[j]?.role !== 'system') nonSys++; }
  }
}
out.examples = { built: built.length, draft: Array.isArray(dex) ? dex.length : 'n/a', diff_turns: diffs.length, non_system_diffs: nonSys };
out.example_diffs = diffs;
console.log(JSON.stringify(out, null, 1));
