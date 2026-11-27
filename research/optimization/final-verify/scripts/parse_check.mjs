import path from 'path'; import fs from 'fs'; import { pathToFileURL } from 'url';
globalThis.fetch = async () => { throw new Error('network blocked'); };
const root = process.argv[2];
const u = p => pathToFileURL(path.join(root, p)).href;
const cfg = JSON.parse(fs.readFileSync('<BENCH>/bench.config.json', 'utf8'));
const rs = (await import(u('settings.js'))).default;
const { setSettings } = await import(u('src/agent/settings.js'));
setSettings({ ...rs, ...cfg.mindcraft.settings_overrides, extended_commands: true, host: '127.0.0.1', port: 1 });
const mcd = await import(u('src/utils/mcdata.js')); console.error = () => {}; const ob = mcd.initBot('parse_check'); ob.on('error', () => {}); ob.emit('login');
const cmd = await import(u('src/agent/commands/index.js'));
const agent = { blocked_actions: rs.blocked_actions || [] };
const docs = cmd.getCommandDocs(agent);
// every signature line in the compact docs: "!name(...)" or "!name" at line start
const sigs = docs.split('\n').filter(l => /^!\w+/.test(l)).map(l => l.match(/^(!\w+)(\([^)]*\))?/));
const sample = (p) => { const t = p.trim(); const opt = t.includes('='); const name = t.replace(/=.*$/, '').replace(/:bool$/, '');
  if (t.endsWith(':bool') || /:bool=/.test(t)) return { v: 'true', opt };
  if (name.startsWith('"')) return { v: '"' + 'oak_log' + '"', opt };
  return { v: '1', opt }; };
let ok = 0, bad = [];
for (const [, name, argstr] of sigs) {
  const params = argstr ? argstr.slice(1, -1).split(/,\s*/).filter(Boolean) : [];
  const vals = params.map(sample);
  const full = `${name}${vals.length ? '(' + vals.map(v => v.v).join(', ') + ')' : ''}`;
  const req = vals.filter(v => !v.opt);
  const short = req.length < vals.length ? `${name}${req.length ? '(' + req.map(v => v.v).join(', ') + ')' : ''}` : null;
  for (const call of [full, short].filter(Boolean)) {
    const r = cmd.parseCommandMessage(call);
    if (typeof r === 'string') bad.push([call, r]); else ok++;
  }
}
console.log('signature lines', sigs.length, 'calls parsed OK', ok, 'failed', bad.length);
for (const b of bad) console.log('  FAIL', b[0], '->', b[1].slice(0, 160));
process.exit(0);
