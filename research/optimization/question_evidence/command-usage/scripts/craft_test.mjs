// Live test: does skills.craftRecipe give the requested item on Paper 1.21.11 + mineflayer 4.39.0?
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
const bot = mc.initBot('CraftBot');
bot.output = ''; bot.interrupt_code = false;
bot.modes = { isOn: () => false, pause() {}, unpause() {}, exists: () => false };
await new Promise((res, rej) => { bot.once('spawn', res); bot.once('kicked', r => rej(new Error('kicked ' + JSON.stringify(r)))); setTimeout(() => rej(new Error('spawn timeout')), 60000); });
await sleep(2000);
const inv = () => JSON.stringify(world.getInventoryCounts(bot));
const out = () => { const o = bot.output; bot.output = ''; return o.trim().replace(/\n/g, ' | '); };
con('clear CraftBot'); await sleep(800);
console.log('start inv', inv());
const results = [];
async function step(label, fn, waitMs = 0) {
  await fn(); if (waitMs) await sleep(waitMs);
  const r = { step: label, output: out(), inventory_now: inv() };
  await sleep(1500); r.inventory_after_1_5s = inv(); results.push(r); console.log(JSON.stringify(r));
}
for (let trial = 0; trial < 3; trial++) {
  con('clear CraftBot'); await sleep(800);
  con('give CraftBot oak_log 4'); await sleep(1000);
  await step(`t${trial} craft oak_planks 4`, () => skills.craftRecipe(bot, 'oak_planks', 4));
  await step(`t${trial} craft stick 1`, () => skills.craftRecipe(bot, 'stick', 1));
  await step(`t${trial} craft crafting_table 1`, () => skills.craftRecipe(bot, 'crafting_table', 1));
  await step(`t${trial} craft wooden_pickaxe 1`, () => skills.craftRecipe(bot, 'wooden_pickaxe', 1));
  const sticks = world.getInventoryCounts(bot)['stick'] || 0, planks = world.getInventoryCounts(bot)['oak_planks'] || 0;
  results.push({ step: `t${trial} recipesFor(wooden_pickaxe, true)`, n: bot.recipesFor(mc.getItemId('wooden_pickaxe'), null, 1, true).length, sticks, planks });
  console.log(JSON.stringify(results.at(-1)));
}
fs.writeFileSync(process.argv[3], JSON.stringify(results, null, 1));
bot.quit(); await sleep(500); process.exit(0);
