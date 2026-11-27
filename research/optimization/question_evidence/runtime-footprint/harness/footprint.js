// Footprint-study instrumentation (scratch copy only).
// FOOTPRINT_DIR            where <agent>.mem.jsonl and CPU profiles go
// FOOTPRINT_SAMPLE_S       memory/packet sample period (default 10)
// FOOTPRINT_CPUPROF_AT_S   start a V8 CPU profile this many seconds after spawn (unset = no profile)
// FOOTPRINT_CPUPROF_S      profile length in seconds (default 120)
import { appendFileSync, mkdirSync, writeFileSync } from 'fs';
import path from 'path';
import inspector from 'inspector';
import { monitorEventLoopDelay } from 'perf_hooks';

export function startFootprint(agent, name) {
    const dir = process.env.FOOTPRINT_DIR;
    if (!dir) return;
    mkdirSync(dir, { recursive: true });
    const period = Number(process.env.FOOTPRINT_SAMPLE_S || 10) * 1000;
    const t0 = Date.now();
    const h = monitorEventLoopDelay({ resolution: 20 });
    h.enable();
    const pk = { n: 0, bytes: 0, byName: {} };
    let attached = false;
    const attach = () => {
        if (attached || !agent.bot?._client) return;
        attached = true;
        agent.bot._client.on('packet', (data, meta, buffer) => {
            pk.n++;
            pk.bytes += buffer?.length || 0;
            pk.byName[meta.name] = (pk.byName[meta.name] || 0) + 1;
        });
    };
    let lastCpu = process.cpuUsage();
    setInterval(() => {
        attach();
        const m = process.memoryUsage();
        const cpu = process.cpuUsage();
        const bot = agent.bot;
        let columns = null, entities = null, pos = null;
        try { columns = Object.keys(bot.world.async.columns).length; } catch { /* not spawned */ }
        try { entities = Object.keys(bot.entities).length; } catch { /* */ }
        try { pos = bot.entity.position.floored().toArray(); } catch { /* */ }
        const rec = {
            t: (Date.now() - t0) / 1000, rss: m.rss, heapUsed: m.heapUsed, heapTotal: m.heapTotal, external: m.external,
            arrayBuffers: m.arrayBuffers, cpu_user_us: cpu.user, cpu_sys_us: cpu.system,
            cpu_delta_ms: ((cpu.user - lastCpu.user) + (cpu.system - lastCpu.system)) / 1000,
            el_delay_p50_ms: h.percentile(50) / 1e6, el_delay_p99_ms: h.percentile(99) / 1e6, el_delay_max_ms: h.max / 1e6,
            columns, entities, pos, packets: pk.n, packet_bytes: pk.bytes, top_packets: Object.entries(pk.byName).sort((a, b) => b[1] - a[1]).slice(0, 8),
        };
        lastCpu = cpu;
        h.reset();
        pk.n = 0; pk.bytes = 0; pk.byName = {};
        try { appendFileSync(path.join(dir, `${name}.mem.jsonl`), JSON.stringify(rec) + '\n'); } catch { /* */ }
    }, period).unref();

    const at = process.env.FOOTPRINT_CPUPROF_AT_S;
    if (at !== undefined && at !== '') {
        const len = Number(process.env.FOOTPRINT_CPUPROF_S || 120) * 1000;
        setTimeout(() => {
            const s = new inspector.Session();
            s.connect();
            s.post('Profiler.enable', () => {
                s.post('Profiler.setSamplingInterval', { interval: 1000 }, () => {
                    s.post('Profiler.start', () => {
                        setTimeout(() => {
                            s.post('Profiler.stop', (err, { profile } = {}) => {
                                if (!err && profile) writeFileSync(path.join(dir, `${name}.cpuprofile`), JSON.stringify(profile));
                                s.disconnect();
                            });
                        }, len).unref();
                    });
                });
            });
        }, Number(at) * 1000).unref();
    }
}
