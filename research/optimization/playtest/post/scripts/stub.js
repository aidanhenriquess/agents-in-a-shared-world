// Playtest stub model provider (scratch copy only, never in REPO).
// Each chat request is written to $STUB_DIR/req_<id>.json; the reply is read from $STUB_DIR/resp_<id>.txt.
// A request aborted by the prompter (newer message arrived) is marked with $STUB_DIR/req_<id>.aborted.
import fs from 'fs';
import path from 'path';
import { benchLog, currentPurpose } from '../bench/bench_log.js';

const DIR = process.env.STUB_DIR || './stub_io';

function nextId() {
    fs.mkdirSync(DIR, { recursive: true });
    const f = path.join(DIR, 'counter');
    let n = 0;
    try { n = parseInt(fs.readFileSync(f, 'utf8'), 10) || 0; } catch { /* first */ }
    n += 1;
    fs.writeFileSync(f, String(n));
    return n;
}

export class Stub {
    static prefix = 'stub';
    constructor(model_name, url, params) {
        this.model_name = model_name;
        this.params = params;
    }

    async sendRequest(turns, systemMessage, stop_seq = '***', opts = {}) {
        const id = nextId();
        const purpose = currentPurpose();
        const t0 = Date.now();
        const req = path.join(DIR, `req_${id}.json`);
        const resp = path.join(DIR, `resp_${id}.txt`);
        fs.writeFileSync(req, JSON.stringify({ id, t: t0 / 1000, purpose, systemMessage, turns }, null, 1));
        fs.writeFileSync(path.join(DIR, 'pending'), String(id));
        while (true) {
            if (opts.signal?.aborted) {
                fs.writeFileSync(path.join(DIR, `req_${id}.aborted`), String(Date.now() / 1000));
                benchLog('llm_call', { purpose, model: 'stub', ok: false, aborted: true, latency_s: (Date.now() - t0) / 1000, n_messages: turns.length + 1 });
                return '';
            }
            if (fs.existsSync(resp)) {
                await new Promise(r => setTimeout(r, 50));
                const text = fs.readFileSync(resp, 'utf8');
                benchLog('llm_call', { purpose, model: 'stub', ok: true, latency_s: (Date.now() - t0) / 1000, n_messages: turns.length + 1,
                    prompt_chars: systemMessage.length + turns.reduce((n, t) => n + String(t.content).length, 0), response_chars: text.length });
                return text;
            }
            await new Promise(r => setTimeout(r, 150));
        }
    }

    async sendVisionRequest(messages, systemMessage) {
        return this.sendRequest(messages, systemMessage);
    }

    async embed(text) {
        throw new Error('stub provider has no embeddings');
    }
}
