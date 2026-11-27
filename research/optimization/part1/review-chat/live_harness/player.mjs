// Scripted player "Steve" for the review-chat live check (copied from build-chat, steps 3b-3d added) (plain mineflayer bot, not registered with the MindServer).
// Drives the scenario, controls the stub model server and logs everything it sees in chat.
// env: MC_PORT, STUB_URL, MIND_URL, CONTROL_TOKEN, PLAYER_LOG, SERVER_CONSOLE, REPO
import { createRequire } from 'module';
import fs from 'fs';
const E = process.env;
const require = createRequire(`${E.REPO}/package.json`);
const mineflayer = require('mineflayer');
const { io } = require('socket.io-client');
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
con('op Steve'); // the burst below would trip the vanilla chat spam kick otherwise
const t0 = Date.now();
while (!(bot.players[A] && bot.players[B]) && Date.now() - t0 < 180000) await sleep(500);
log({ ev: 'agents_in_game', ok: !!(bot.players[A] && bot.players[B]) });
await sleep(20000); // both agents spawned, past the spawn line, self-prompting

step('1_public_chat');
say('hello everyone #h1', 'h1');
await sleep(12000);

step('2_whisper');
tell(A, 'psst agent_01 #h2', 'h2');
await sleep(12000);

step('3_agent_to_agent');
await stub('/control', { agent: A, replies: ['!sendMessage("all", "hello from agent_01 #a1")'] });
await stub('/control', { agent: B, replies: ['!sendMessage("agent_01", "whisper from agent_02 #b1")'] });
await sleep(15000);

step('3b_whisper_command');
tell(A, '!inventory #h5', 'h5'); // a whispered !command is a message like any other (not run)
await sleep(10000);

step('3c_long_message');
say('#h7 ' + 'y'.repeat(230), 'h7'); // shown cut to 160 characters plus '...'
await sleep(10000);

step('3d_long_action');
await stub('/control', { agent: B, replies: ['!stay(20)'] });
{ // wait until agent_02's next call has taken the directive, then until the action is running
    const tw = Date.now();
    while (Date.now() - tw < 30000) {
        const st = await stub('/control');
        if (!(st.directives[B] || []).length) break;
        await sleep(250);
    }
    await sleep(3500);
}
say('during long action #h6', 'h6'); // the 20 s action is not stopped; shown in the first call after it ends
await sleep(26000);

step('4_typed_command');
say('!stop #h3', 'h3');
await sleep(12000);

step('5_burst');
await stub('/control?hold=1');
await sleep(1500);
for (let i = 1; i <= 20; i++) {
    const tag = `k${String(i).padStart(2, '0')}`;
    say(`burst ${String(i).padStart(2, '0')} #${tag}`, tag);
    await sleep(60);
}
await sleep(2000);
await stub('/control?hold=0');
await sleep(15000);

step('6_operator_ui');
const sock = io(E.MIND_URL, { auth: { controlToken: E.CONTROL_TOKEN } });
await new Promise((resolve) => { sock.once('connect', resolve); setTimeout(resolve, 5000); });
log({ ev: 'ui_connected', connected: sock.connected });
sock.emit('send-message', A, { from: 'ADMIN', message: '!stats' });
log({ ev: 'send', channel: 'ui', to: A, text: '!stats' });
await sleep(8000);

step('7_read_message_log');
await stub('/control', { agent: A, replies: ['!readMessageLog(100)'] });
await stub('/control', { agent: B, replies: ['!readMessageLog(100)'] });
await sleep(12000);

step('8_no_command_stop');
await stub('/control', { agent: B, replies: ['just looking around', 'still looking', 'nothing to do', 'standing here'] }); // the first may end a turn that already used a command
await sleep(20000);

step('8b_stfu');
await stub('/control', { agent: B, replies: ['!stfu'] }); // silenced until a message arrives (queued; starts no call)
await sleep(30000);

step('9_restart');
await stub('/control', { agent: A, replies: ['!restart'] });
const tr = Date.now();
await sleep(3000);
while (bot.players[A] && Date.now() - tr < 20000) await sleep(250);
log({ ev: 'agent_left', ok: !bot.players[A] });
while (!bot.players[A] && Date.now() - tr < 90000) await sleep(500);
log({ ev: 'agent_back', ok: !!bot.players[A] });
await sleep(20000);

step('10_after_restart');
say('after restart #h4', 'h4');
await sleep(15000);

step('done');
sock.close();
bot.quit();
await sleep(500);
out.end();
process.exit(0);
