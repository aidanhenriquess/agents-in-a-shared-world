// Scripted "human" player (plain mineflayer bot, not registered with the MindServer, so agents treat it as a player).
// Sends public chat on a fixed schedule (alternating: mention one agent / general) and logs every public chat it sees.
// env: MC_PORT, HUMAN, HUMAN_LOG, H_START_S, H_INTERVAL_S, AGENTS, H_WHISPER (0|1)
import { createRequire } from 'module';
import fs from 'fs';
const require = createRequire('<BENCH>/mindcraft-ce/package.json');
const mineflayer = require('mineflayer');
const E = process.env;
const NAME = E.HUMAN || 'Steve';
const LOG = E.HUMAN_LOG || './human_log.jsonl';
const START = +(E.H_START_S || 45) * 1000;
const INTERVAL = +(E.H_INTERVAL_S || 20) * 1000;
const N = +(E.AGENTS || 8);
const agents = Array.from({ length: N }, (_, i) => `agent_${String(i + 1).padStart(2, '0')}`);
const out = fs.createWriteStream(LOG, { flags: 'a' });
const log = (o) => out.write(JSON.stringify({ t: Date.now() / 1000, ...o }) + '\n');

const bot = mineflayer.createBot({ host: '127.0.0.1', port: +(E.MC_PORT || 25632), username: NAME, auth: 'offline', version: '1.21.11' });
bot.on('chat', (username, message) => { if (username !== NAME) log({ ev: 'chat', from: username, text: message }); });
bot.on('whisper', (username, message) => log({ ev: 'whisper_in', from: username, text: message }));
bot.on('kicked', r => log({ ev: 'kicked', r: String(r) }));
bot.on('error', e => log({ ev: 'error', e: String(e?.message || e) }));
let n = 0;
bot.once('spawn', () => {
    log({ ev: 'spawn' });
    setTimeout(() => {
        const tick = () => {
            n++;
            const id = `h-${n}`;
            let text, target = null;
            if (n % 2 === 1) { target = agents[((n - 1) / 2) % N]; text = `${target}, want to trade wood? #${id}`; }
            else text = `anyone have spare iron? #${id}`;
            bot.chat(text);
            log({ ev: 'send', id, target, text });
        };
        tick();
        setInterval(tick, INTERVAL);
    }, START);
});
process.on('SIGTERM', () => { try { bot.quit(); } catch { } setTimeout(() => process.exit(0), 300); });
