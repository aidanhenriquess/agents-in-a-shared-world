// Scripted player "Steve" for the review-chat flag-off live smoke run (extended_commands false): the original routing.
// env: MC_PORT, STUB_URL, MIND_URL, CONTROL_TOKEN, PLAYER_LOG, SERVER_CONSOLE, REPO
import { createRequire } from 'module';
import fs from 'fs';
const E = process.env;
const require = createRequire(`${E.REPO}/package.json`);
const mineflayer = require('mineflayer');
const out = fs.createWriteStream(E.PLAYER_LOG, { flags: 'a' });
const log = (o) => out.write(JSON.stringify({ t: Date.now() / 1000, ...o }) + '\n');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const con = (c) => fs.appendFileSync(E.SERVER_CONSOLE, c + '\n');
const A = 'agent_01', B = 'agent_02';

async function stub(path, body = null) {
    const r = await fetch(E.STUB_URL + path, body ? { method: 'POST', body: JSON.stringify(body), headers: { 'content-type': 'application/json' } } : {});
    return r.json();
}
const step = (name, extra = {}) => { log({ ev: 'step', name, ...extra }); console.log('[player] step', name); };

const bot = mineflayer.createBot({ host: '127.0.0.1', port: +E.MC_PORT, username: 'Steve', auth: 'offline', version: '1.21.11' });
bot.on('chat', (username, message) => log({ ev: 'chat', from: username, text: message }));
bot.on('whisper', (username, message) => log({ ev: 'whisper_in', from: username, text: message }));
bot.on('messagestr', (text, position) => log({ ev: 'messagestr', position, text }));
bot.on('kicked', r => log({ ev: 'kicked', r: String(r) }));
bot.on('error', e => log({ ev: 'error', e: String(e?.message || e) }));

const say = (text, tag) => { bot.chat(text); log({ ev: 'send', channel: 'chat', tag, text }); };
const tell = (to, text, tag) => { bot.whisper(to, text); log({ ev: 'send', channel: 'whisper', to, tag, text }); };

await new Promise((resolve) => bot.once('spawn', resolve));
log({ ev: 'spawn' });
con('op Steve');
const t0 = Date.now();
while (!(bot.players[A] && bot.players[B]) && Date.now() - t0 < 180000) await sleep(500);
log({ ev: 'agents_in_game', ok: !!(bot.players[A] && bot.players[B]) });
await sleep(20000);

step('o1_public_chat');
say('hello everyone #o1', 'o1'); // dropped while another agent is connected (stock)
await sleep(10000);

step('o2_whisper');
tell(A, 'psst agent_01 #o2', 'o2'); // starts a model call (stock)
await sleep(12000);

step('o3_conversation');
await stub('/control', { agent: A, replies: ['!startConversation("agent_02", "hi from agent_01 #o3")'] });
{
    const tw = Date.now();
    while (Date.now() - tw < 30000) {
        const st = await stub('/control');
        if (!(st.directives[A] || []).length) break;
        await sleep(250);
    }
}
await stub('/control', { agent: B, replies: ['!endConversation("agent_01")'] });
await sleep(20000);

step('o4_typed_command');
tell(A, '!stats', 'o4'); // runs at once; '*Steve used stats*' and the result go to public chat (stock)
await sleep(8000);

step('o5_no_command_stop');
await stub('/control', { agent: B, replies: ['just looking around', 'still looking', 'nothing to do', 'standing here'] });
await sleep(20000);

step('done');
bot.quit();
await sleep(500);
out.end();
process.exit(0);
