// Footprint-study stub model (runtime-footprint scratch copy only; never for REPO).
// Returns a cheap, realistic command after a fixed delay so the agent side runs without any LLM.
// Env:
//   STUB_DELAY_MS   delay before each chat reply (default 5000). A very large value = agent waits on the "LLM" forever.
//   STUB_MIX        'stageb' (default): command mix weighted like the Stage B decision log; 'stats': always !stats
import { benchLog, currentPurpose } from '../bench/bench_log.js';

const MIX = [
    // weights roughly follow results/raw/stageB decision counts (craftRecipe .37, collectBlocks .33, inventory .10, ...)
    [18, ['!craftRecipe("oak_planks", 1)', '!craftRecipe("stick", 1)', '!craftRecipe("crafting_table", 1)', '!craftRecipe("wooden_pickaxe", 1)']],
    [17, ['!collectBlocks("oak_log", 3)', '!collectBlocks("dirt", 4)', '!collectBlocks("stone", 3)', '!collectBlocks("birch_log", 3)']],
    [5, ['!inventory']],
    [3, ['!moveAway(16)']],
    [3, ['!nearbyBlocks']],
    [1, ['!placeHere("dirt")']],
    [1, ['!searchForBlock("oak_log", 64)']],
    [1, ['!goToSurface']],
];
const TOTAL = MIX.reduce((n, [w]) => n + w, 0);

function rng(seedStr) {
    let h = 2166136261;
    for (const c of seedStr) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); }
    return () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 1e9) / 1e9; };
}

function sleep(ms, signal) {
    return new Promise((resolve) => {
        const t = setTimeout(resolve, ms);
        if (signal) signal.addEventListener('abort', () => { clearTimeout(t); resolve(); }, { once: true });
    });
}

export class Stub {
    static prefix = 'stub';
    constructor(model_name, url, params) {
        this.model_name = model_name || 'stub';
        this.params = params || {};
        this.delay = Number(process.env.STUB_DELAY_MS ?? this.params.delay_ms ?? 5000);
        this.mix = process.env.STUB_MIX || 'stageb';
        this.rand = rng((process.argv[2] || 'x') + ':' + this.model_name);
        this.embedCalls = 0;
    }

    pick() {
        if (this.mix === 'stats') return '!stats';
        let r = this.rand() * TOTAL;
        for (const [w, cmds] of MIX) {
            if ((r -= w) < 0) return cmds[Math.floor(this.rand() * cmds.length)];
        }
        return '!inventory';
    }

    async sendRequest(turns, systemMessage, stop_seq = '***', opts = {}) {
        const t0 = Date.now();
        const purpose = currentPurpose();
        const promptChars = (systemMessage?.length || 0) + turns.reduce((n, m) => n + (typeof m.content === 'string' ? m.content.length : 0), 0);
        await sleep(purpose === 'conversation' ? this.delay : Math.min(this.delay, 2000), opts.signal);
        if (opts.signal?.aborted) {
            benchLog('llm_call', { purpose, model: 'stub', ok: false, aborted: true, latency_s: (Date.now() - t0) / 1000, prompt_chars: promptChars, n_messages: turns.length + 1 });
            return '';
        }
        let res;
        if (purpose === 'memory_summary') res = 'Played the game: gathered blocks and crafted items.';
        else if (purpose === 'bot_responder') res = 'respond';
        else res = 'Okay. ' + this.pick();
        benchLog('llm_call', { purpose, model: 'stub', ok: true, latency_s: (Date.now() - t0) / 1000, prompt_chars: promptChars, n_messages: turns.length + 1, response_chars: res.length });
        return res;
    }

    async sendVisionRequest(messages, systemMessage) {
        return this.sendRequest(messages, systemMessage);
    }

    async embed(text) {
        // deterministic 768-d vector from character trigrams: cheap, but similar texts stay similar
        this.embedCalls++;
        benchLog('embed_call', { n: this.embedCalls, chars: String(text).length });
        const v = new Array(768).fill(0);
        const s = String(text).toLowerCase().slice(0, 8191);
        for (let i = 0; i + 3 <= s.length; i++) {
            let h = 0;
            for (let j = 0; j < 3; j++) h = (h * 31 + s.charCodeAt(i + j)) >>> 0;
            v[h % 768] += 1;
        }
        return v;
    }
}
