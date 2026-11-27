// usage: node provider_matrix.mjs <treeRoot> <outJson>
// Every provider module in <tree>/src/models: its prefix, and what createModel(selectAPI(...)) gives for it with dummy
// keys (class, own property names, method names, or the error). Then, for each one, whether its client object is ready.
// No request is sent: fetch is blocked and nothing is called on the clients.
import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
const [root, outFile] = process.argv.slice(2);
globalThis.fetch = async (u) => { throw new Error('network blocked: ' + u); };
for (const k of ['ANDY_API_KEY','ANTHROPIC_API_KEY','AZURE_OPENAI_API_KEY','CEREBRAS_API_KEY','DEEPSEEK_API_KEY','GEMINI_API_KEY','GROQCLOUD_API_KEY',
  'HUGGINGFACE_API_KEY','HYPERBOLIC_API_KEY','MERCURY_API_KEY','NOVITA_API_KEY','OLLAMA_API_KEY','OPENAI_API_KEY','OPENAI_ORG_ID','OPENROUTER_API_KEY',
  'QWEN_API_KEY','REPLICATE_API_KEY','XAI_API_KEY','MISTRAL_API_KEY']) process.env[k] = 'dummy-' + k.toLowerCase();
const u = p => pathToFileURL(path.join(root, p)).href;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...(await import(u('settings.js'))).default, extended_commands: process.env.EXT === 'true' });
const { selectAPI, createModel } = await import(u('src/models/_model_map.js'));
const files = fs.readdirSync(path.join(root, 'src/models')).filter(f => f.endsWith('.js') && f !== '_model_map.js' && f !== 'prompter.js').sort();
const out = {};
for (const f of files) {
  const mod = await import(u('src/models/' + f));
  for (const [exp, cls] of Object.entries(mod)) {
    if (typeof cls !== 'function' || !Object.prototype.hasOwnProperty.call(cls, 'prefix')) continue;
    const rec = { file: f, export: exp };
    for (const [label, prof] of [['named', { api: cls.prefix, model: 'test-model', url: 'http://127.0.0.1:9/v1' }], ['default', { api: cls.prefix }]]) {
      try {
        const m = createModel(selectAPI({ ...prof }));
        rec[label] = { ok: true, class: m.constructor.name, own: Object.keys(m).sort(),
          methods: Object.getOwnPropertyNames(Object.getPrototypeOf(m)).sort(), model_name: m.model_name ?? null };
      } catch (e) { rec[label] = { ok: false, error: String(e?.message ?? e).slice(0, 200) }; }
    }
    out[cls.prefix] = rec;
  }
}
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(Object.keys(out).length, 'providers', Object.entries(out).map(([k, v]) => `${k}:${v.named.ok ? 'ok' : 'ERR'}/${v.default.ok ? 'ok' : 'ERR'}`).join(' '));
setTimeout(() => process.exit(0), 300);
