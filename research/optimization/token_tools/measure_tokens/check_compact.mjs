// checks render_abc.mjs's compact transform against the real flag-on queries.js output (prompt-diet's state_cmp runs)
import fs from 'fs';
const src = fs.readFileSync(new URL('./render_abc.mjs', import.meta.url), 'utf8');
const grab = (name) => new Function('return ' + src.slice(src.indexOf('function ' + name)).split('\n}\n')[0].replace(/^function \w+/, 'function') + '\n}')();
const cs = grab('compactStats'), cb = grab('compactBlocks');
const D = '<SCRATCH>/opt/prompt-diet/';
const last = f => JSON.parse(fs.readFileSync(D + f, 'utf8').trim().split('\n').pop());
const off = last('st_repo_off.json'), on = last('st_repo_on.json');
console.log('stats equal:', cs(off['!stats']) === on['!stats'], '| nearbyBlocks equal:', cb(off['!nearbyBlocks']) === on['!nearbyBlocks']);
