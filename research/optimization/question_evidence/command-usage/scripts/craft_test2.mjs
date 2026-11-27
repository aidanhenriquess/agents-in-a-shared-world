// Repeated single crafts with spacing: how often does the requested item arrive, and is anything else produced/lost?
import fs from 'fs';
import { setSettings } from './src/agent/settings.js';
import base from './settings.js';
const PORT = 25747, CONSOLE = process.argv[2];
setSettings({ ...base, minecraft_version: '1.21.11', host: '127.0.0.1', port: PORT, auth: 'offline', extended_commands: false });
const mc = await import('./src/utils/mcdata.js');
const skills = await import('./src/agent/library/skills.js');
const world = await import('./src/agent/library/world.js');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const con = c => fs.appendFileSync(CONSOLE, c + '\n');
const bot = mc.initBot('CraftBot2');
bot.output = ''; bot.interrupt_code = false;
bot.modes = { isOn: () => false, pause() {}, unpause() {}, exists: () => false };
await new Promise((res, rej) => { bot.once('spawn', res); setTimeout(() => rej(new Error('spawn timeout')), 60000); });
await sleep(2000);
const inv = () => world.getInventoryCounts(bot);
const tally = {};
const cases = [['stick', { oak_planks: 2 }], ['oak_planks', { oak_log: 1 }], ['crafting_table', { oak_planks: 4 }], ['wooden_pickaxe', { oak_planks: 3, stick: 2, crafting_table: 1 }]];
for (let i = 0; i < 6; i++) {
  for (const [item, give] of cases) {
    con('clear CraftBot2'); await sleep(1500);
    for (const [g, n] of Object.entries(give)) { con(`give CraftBot2 ${g} ${n}`); await sleep(300); }
    await sleep(2500);
    const before = JSON.stringify(inv());
    bot.output = '';
    await skills.craftRecipe(bot, item, 1);
    await sleep(3000);
    const after = inv();
    const okItem = (after[item] || 0) > 0;
    const extra = Object.keys(after).filter(k => k !== item && !(k in give));
    const key = `${item}: ${okItem ? 'got item' : 'NO item'}${extra.length ? ' + unexpected ' + extra.join(',') : ''}`;
    tally[key] = (tally[key] || 0) + 1;
    console.log(i, item, 'before', before, 'after', JSON.stringify(after), '|', bot.output.trim().replace(/\n/g, ' | '));
  }
}
console.log(JSON.stringify(tally, null, 1));
fs.writeFileSync(process.argv[3], JSON.stringify(tally, null, 1));
bot.quit(); await sleep(500); process.exit(0);
