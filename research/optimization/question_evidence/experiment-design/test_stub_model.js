// TEST-ONLY scripted model (no network). Drives one agent through: !newAction with a probe script (what can
// agent-written code reach under the sandbox?), then !newAction with a synchronous infinite loop (watchdog test),
// then plain query commands. Phase is kept in bots/<name>/stub_state.json so it survives the watchdog restart.
import fs from 'fs';
import path from 'path';

const PROBE_PORT = Number(process.env.STUB_PROBE_PORT || 18653);
const PROBE_CODE = `
log(bot, 'probe: typeof process=' + typeof process + ' typeof require=' + typeof require);
const S = bot._client.socket.constructor;
const tryC = (host, port) => new Promise((res) => { const s = new S(); s.on('error', (e) => res(host + ':' + port + ' -> error ' + e.code)); s.on('connect', () => { s.destroy(); res(host + ':' + port + ' -> CONNECTED'); }); s.connect(port, host); });
log(bot, 'probe: ' + await tryC('127.0.0.1', ${PROBE_PORT}));
log(bot, 'probe: ' + await tryC('192.0.2.1', 443));
log(bot, 'probe: chat via raw packet writer is a ' + typeof bot._client.write);
await skills.wait(bot, 200);
`;
const LOOP_CODE = `
log(bot, 'loop: starting a synchronous loop');
await skills.wait(bot, 100);
let n = 0;
while (n >= 0) { n++; }
`;

export class Stub {
    static prefix = 'stub';
    constructor(model_name, url, params) {
        this.model_name = model_name || 'stub';
        this.stateFile = null;
    }
    _state(name) {
        this.stateFile = this.stateFile || path.join('bots', name || 'unknown', 'stub_state.json');
        try { return JSON.parse(fs.readFileSync(this.stateFile, 'utf8')); } catch { return { phase: 'probe' }; }
    }
    _save(st) { try { fs.writeFileSync(this.stateFile, JSON.stringify(st)); } catch (e) { console.warn('stub state', e.message); } }
    async sendRequest(turns, systemMessage) {
        const sys = String(systemMessage);
        const name = (sys.match(/Your name is (\S+?)\./) || sys.match(/named (\S+?) /) || sys.match(/mineflayer bot (\S+?) /) || [])[1];
        const st = this._state(name);
        const all = turns.map(t => String(t.content)).join('\n');
        if (sys.includes('writing javascript codeblocks') || all.includes('Code generation started')) {
            const code = st.phase === 'loop' ? LOOP_CODE : PROBE_CODE;
            if (st.phase === 'probe') { st.phase = 'loop'; this._save(st); }
            else if (st.phase === 'loop') { st.phase = 'done'; this._save(st); }
            return 'Here is the code:\n```js' + code + '```';
        }
        if (sys.includes('Update your memory by summarizing')) return 'Ran sandbox probes.';
        if (sys.includes("Decide whether to 'respond")) return 'respond';
        if (st.phase === 'probe') return 'Testing. !newAction("Probe what the code can reach.")';
        if (st.phase === 'loop') return 'Next test. !newAction("Run a long loop.")';
        return 'Checking state. !stats';
    }
    async sendVisionRequest() { return 'no vision'; }
    async embed() { throw new Error('stub has no embeddings'); }
}
