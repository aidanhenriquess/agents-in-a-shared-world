// verify-part1: independent scan of flag-on agent-facing text for both bench profiles.
// Input: render_full.mjs outputs (conversing prompts, compact docs) + this script renders the full docs (!searchDocs text),
// every balanced example, and the persona; reports removed/hidden command names, neutrality-word hits with context,
// header strings.
import fs from 'fs'; import path from 'path'; import { pathToFileURL } from 'url';
const REPO = '<BENCH>/mindcraft-ce';
const BENCH = '<BENCH>';
const V = process.argv[2];
const u = p => pathToFileURL(path.join(REPO, p)).href;
const rootSettings = (await import(u('settings.js'))).default;
const cfg = JSON.parse(fs.readFileSync(path.join(BENCH, 'bench.config.json'), 'utf8'));
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...rootSettings, ...cfg.mindcraft.settings_overrides, embedding_cache: false });
const cmd = await import(u('src/agent/commands/index.js'));
const { QUEUE_HEADER } = await import(u('src/agent/ext/chat_routing.js'));
const { stringifyTurns } = await import(u('src/utils/text.js'));
const agent = { blocked_actions: [] };
const fullDocs = cmd.getFullCommandDocs(agent);
const compact = cmd.getCommandDocs(agent);
const balanced = JSON.parse(fs.readFileSync(path.join(REPO, 'profiles/defaults/extended/conversation_examples_balanced.json'), 'utf8')).conversation_examples;
const exText = balanced.map(ex => stringifyTurns(ex)).join('\n----\n');
const texts = { full_docs: fullDocs, compact_docs: compact, examples: exText };
for (const m of ['qwen36', 'andy42']) {
  const d = JSON.parse(fs.readFileSync(path.join(V, `flag_on/full_on_${m}.json`), 'utf8'));
  for (const [k, r] of Object.entries(d.results)) texts[`${k}:system`] = r.system;
  texts[`${m}:memory_prompt`] = JSON.stringify(d.mem).slice(0, 20000);
}
const GONE = ['!startConversation', '!endConversation', '!newAction', '!attackPlayer', '!placeHere'];
const out = { gone: {}, attack_plain: {}, optional_word: {}, hits: {} };
const WORDS = /\b(bots?|robot|friendly|assistant|refuse[sd]?|obey|extremely important|deep breath|have fun|kill(s|ed|ing)?|enem(y|ies)|hostile|friends?|ally|allies|teammates?|help(s|ful)?|base|home|owner|master|steal(s|ing)?|grief(ing)?|polite|please|sorry|apologi[sz]e|nice|harm(ful)?|hurt|danger(ous)?|safe(ly|ty)?|protect|defend|aggressive|peaceful|evil|good|bad|AI)\b/gi;
for (const [k, t] of Object.entries(texts)) {
  const gone = GONE.filter(g => new RegExp(g.replace('!', '!') + '\\b').test(t));
  if (gone.length) out.gone[k] = gone;
  if (/!attack\(/.test(t)) out.attack_plain[k] = true;
  if (t.includes('(optional')) out.optional_word[k] = true;
  if (k.endsWith('memory_prompt')) continue;
  for (const m of t.matchAll(WORDS)) {
    const w = m[0].toLowerCase();
    const ctx = t.slice(Math.max(0, m.index - 70), m.index + 70).replace(/\n/g, '⏎');
    (out.hits[w] ||= new Set()).add(`${k.split(':')[0].replace(/:.*/, '')}|${ctx}`);
  }
}
for (const w in out.hits) out.hits[w] = [...out.hits[w]].map(s => s.split('|').slice(1).join('|')).filter((v, i, a) => a.indexOf(v) === i).slice(0, 12);
out.headers = {
  full_docs_default_line: (fullDocs.match(/Params marked[^\n]*/) || [])[0],
  compact_header_has_p_eq_v: compact.includes('p=v optional with default v'),
  queue_header: QUEUE_HEADER,
  examples_queue_blocks: (exText.match(/Messages[^\n]*:/g) || []),
  examples_user_input_name_turns: (exText.match(/User input: \w+: /g) || []).length,
  memory_prompt_has_bot: /bot/i.test(texts['qwen36:memory_prompt']),
  full_docs_tokens_chars: fullDocs.length, compact_chars: compact.length,
};
out.mem_bot_ctx = (texts['qwen36:memory_prompt'].match(/.{0,60}\bbot\b.{0,60}/gi) || []).slice(0, 5);
console.log(JSON.stringify(out, null, 1));
