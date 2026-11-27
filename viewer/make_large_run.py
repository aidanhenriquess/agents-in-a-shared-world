#!/usr/bin/env python3
"""Make a large synthetic run folder by scaling recorder/fixtures/sample_run (for viewer load-time tests only;
never commit the output).

The fixture's 87 s of play (t = 3..90 s) is repeated with shifted times for `minutes`, its two agents are cloned
into `agents` agents (pairs shifted on the map), the zombie fight / chest / gift / chat / death script is replayed by
every pair, and the volume of a real run is added: 4 Hz positions, 1 Hz vitals, `mobs` mobs and `items` ground items
at 1 Hz, a block break (+ drop, pickup, inv) per agent every 3 s, and per-agent logs with ~700-char replies,
command results, actions, 5 s state records and ~6 world_event lines per second.

    python3 viewer/make_large_run.py <out_dir> [--agents 8] [--minutes 120] [--mobs 150] [--items 40]
"""
import argparse
import base64
import json
import math
import shutil
import sys
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
FIXTURE = BENCH / 'recorder' / 'fixtures' / 'sample_run'
PERIOD = 87_000          # fixture play span: t = 3000 .. 90000 ms
HEADER = {'stream_start', 'setup_applied', 'join', 'stream_end'}
SAMPLED = {'pos', 'vitals', 'mobs', 'items'}
MOB_TYPES = ('zombie', 'skeleton', 'creeper', 'spider', 'cow', 'sheep', 'pig', 'chicken')
WORDS = ('I', 'will', 'gather', 'some', 'oak', 'logs', 'near', 'the', 'river', 'then', 'craft', 'planks', 'and',
         'a', 'table', 'so', 'we', 'can', 'build', 'shelter', 'before', 'night', 'falls', 'maybe', 'share', 'food')


def _name(k):
    return f'agent_{k + 1:02d}'


def _rename(body: str, pair: int) -> str:
    return (body.replace('"agent_01"', '"@A@"').replace('"agent_02"', '"@B@"')
            .replace('agent_01 ', '@A@ ').replace('agent_02 ', '@B@ ')
            .replace('@A@', _name(2 * pair)).replace('@B@', _name(2 * pair + 1)))


def _body(rec: dict) -> str:
    d = {k: v for k, v in rec.items() if k not in ('t', 'tick', 'seq', 'type')}
    return json.dumps(d, separators=(',', ':'))[1:-1]


SYL = ('ka', 'lo', 'mi', 'ne', 'ru', 'ta', 'shi', 'po', 'den', 'gar', 'vel', 'tor', 'in', 'es', 'ul', 'bra', 'qu',
       'zo', 'fe', 'wy', 'ox', 'ach', 'ent', 'il')


def _text(seed: int, n: int) -> str:
    """Deterministic pseudo-random words (an LCG over syllables), so gzip ratios are close to real text."""
    out, x, size = [], (seed * 2654435761 + 12345) & 0xFFFFFFFF, 0
    while size < n:
        if x % 5 == 0:
            w = WORDS[(x >> 8) % len(WORDS)]
        else:
            w = ''.join(SYL[(x >> (4 + 5 * j)) % len(SYL)] for j in range(1 + (x >> 3) % 3))
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        out.append(w)
        size += len(w) + 1
    return ' '.join(out)


def _tile(cx, cz, v=1, why='load'):
    rgb, h, top = bytearray(), bytearray(), bytearray()
    for z in range(16):
        for x in range(16):
            wx, wz = cx * 16 + x, cz * 16 + z
            water = (math.sin(wx / 23.0) + math.cos(wz / 31.0)) > 1.3
            shade = int(20 * math.sin(wx / 9.0) * math.cos(wz / 11.0))
            rgb += bytes((40, 80, 200) if water else (90 + shade, 140 + shade, 60))
            h += ((63 if water else 70 + shade // 5) + 64).to_bytes(2, 'little')
            top.append(1 if water else 0)
    return {'dim': 'o', 'cx': cx, 'cz': cz, 'v': v, 'why': why, 'rgb': base64.b64encode(bytes(rgb)).decode(),
            'h': base64.b64encode(bytes(h)).decode(), 'top': base64.b64encode(bytes(top)).decode(),
            'pal': ['grass_block', 'water']}


def make_large_run(out_dir, agents=8, minutes=120, mobs=150, items=40, decision_every=2, fixture=FIXTURE, quiet=False):
    """decision_every=2 keeps every 2nd fixture decision (one per 12 s, ~620 per agent in 2 h, about what a
    500-decision stop rule allows); 1 keeps the fixture's rate (one per 6 s, ~1245 per agent: a stress case)."""
    t_start = time.time()
    out = Path(out_dir)
    (out / 'recorder').mkdir(parents=True, exist_ok=True)
    (out / 'mindcraft').mkdir(parents=True, exist_ok=True)
    agents = max(2, agents - agents % 2)
    pairs = agents // 2
    with open(fixture / 'recorder' / 'events.jsonl') as fh:
        fx = [json.loads(l) for l in fh]
    T0 = fx[0]['t']
    reps = math.ceil(minutes * 60_000 / PERIOD)
    t_end = T0 + 3000 + reps * PERIOD
    names = [_name(k) for k in range(agents)]

    # ---- discrete server events (fixture script per pair per rep, plus block activity) ----
    disc = []          # (t, order, type, body)
    order = 0
    for r in range(reps):
        shift = r * PERIOD
        for rec in fx:
            typ = rec['type']
            rel = rec['t'] - T0
            if typ in HEADER or typ in SAMPLED or rel < 3000 or rel >= 90000:
                continue
            body = _body(rec)
            for p in range(pairs):
                b = _rename(body, p)
                if p or r:
                    b = b.replace('"item_eid":777', f'"item_eid":{777 + 1000 * (r * pairs + p)}') \
                         .replace('000000000777"', f'{r:06d}{p:06d}"')
                order += 1
                disc.append((rec['t'] + shift, order, typ, b))
    eid = 10_000_000
    for k, nm in enumerate(names):
        for t in range(T0 + 3000 + 137 * k, t_end, 3000):
            eid += 1
            x, z = (k // 2) * 24 + 30 + (t // 3000) % 20, (k % 2) * 40 - 20
            pl = f'"player":{{"name":"{nm}","uuid":"00000000-0000-0000-0000-0000000000{k:02d}"}}'
            disc.append((t, 0, 'block_break', f'{pl},"dim":"o","block":[{x},64,{z}],"mat":"oak_log","tool":null'))
            disc.append((t, 1, 'block_drop', f'{pl},"dim":"o","block":[{x},64,{z}],"items":[[{eid},"u{eid}","oak_log:1"]]'))
            disc.append((t + 400, 0, 'pickup', f'{pl},"item_eid":{eid},"item_uuid":"u{eid}","item":"oak_log:1",'
                                                f'"remaining":0,"thrower":null,"gift":false,"src":"block",'
                                                f'"src_player":"{nm}","age_ms":400'))
            disc.append((t + 450, 0, 'inv', f'{pl},"slots":[[36,"oak_log:{(t // 3000) % 64 + 1}"]]'))
    disc.sort(key=lambda d: (d[0], d[1]))

    # ---- write events.jsonl ----
    seq = 0
    ev_path = out / 'recorder' / 'events.jsonl'
    with open(ev_path, 'w', buffering=1 << 20) as fh:
        def emit(t, typ, body):
            nonlocal seq
            seq += 1
            fh.write(f'{{"t":{t},"tick":{(t - T0) // 50},"seq":{seq},"type":"{typ}",{body}}}\n')
        for rec in fx:
            if rec['type'] in ('stream_start', 'setup_applied'):
                if rec['type'] == 'setup_applied':
                    rec = json.loads(json.dumps(rec))
                    rec['spawn']['slots'] = [{'player': nm, 'pos': [30.5 * (1 if k % 2 == 0 else -1) + (k // 2) * 24,
                                                                    70.0, 0.5]} for k, nm in enumerate(names)]
                emit(rec['t'], rec['type'], _body(rec))
        for k, nm in enumerate(names):
            emit(T0 + 2000, 'join', f'"player":{{"name":"{nm}","uuid":"u-{nm}"}},"observer":false,'
                                    f'"gamemode":"survival","dim":"o","pos":[0.5,70.0,0.5],"new_player":true')
        emit(T0 + 5000, 'join', '"player":{"name":"Observer","uuid":"u-obs"},"observer":true,"gamemode":"spectator",'
                                '"dim":"o","pos":[0.5,90.0,0.5],"new_player":true')
        di = 0
        for t in range(T0 + 3000, t_end, 250):
            while di < len(disc) and disc[di][0] <= t:
                emit(disc[di][0], disc[di][2], disc[di][3])
                di += 1
            ts = (t - T0) / 1000.0
            ps = []
            for k, nm in enumerate(names):
                if k % 2 == 1 and 61000 <= (t - T0 - 3000) % PERIOD + 3000 < 64000:
                    continue
                a = math.radians(ts * 3 + k * 40)
                x = (k // 2) * 24 + (30.5 if k % 2 == 0 else -30.5) + 8 * math.cos(a) + (ts % 87) * 0.25
                z = (k % 2) * 6 + 8 * math.sin(a)
                ps.append(f'"{nm}":["o",{x:.2f},70.0,{z:.2f},{(ts * 7) % 360 - 180:.1f},0.0,64]')
            emit(t, 'pos', '"players":{' + ','.join(ps) + '}')
            if t % 1000 == 0:
                vs = ','.join(f'"{nm}":[{20.0 - (k + int(ts)) % 7:.1f},{20 - k % 3},5.0,300,{k},0]'
                              for k, nm in enumerate(names))
                emit(t, 'vitals', '"players":{' + vs + '}')
                ms = []
                for m in range(mobs):
                    a = math.radians(ts * 2 + m * 37)
                    ms.append(f'[{900 + m},"{MOB_TYPES[m % len(MOB_TYPES)]}","o",{(m % 8) * 24 + 20 * math.cos(a):.2f},'
                              f'70.0,{20 * math.sin(a):.2f},{20.0 - m % 5:.1f},'
                              f'{json.dumps(names[m % agents]) if m % 9 == 0 else "null"}]')
                emit(t, 'mobs', '"mobs":[' + ','.join(ms) + ']')
                its = ','.join(f'[{50000 + i},"{("cobblestone", "dirt", "oak_log", "wheat_seeds")[i % 4]}:{1 + i % 5}",'
                               f'"o",{(i % 8) * 24 + 5 * math.cos(i):.2f},69.1,{5 * math.sin(i):.2f}]' for i in range(items))
                emit(t, 'items', '"items":[' + its + ']')
        emit(t_end, 'mark', '"label":"stop","data":{"reason":"decisions_reached"}')
        emit(t_end + 500, 'stream_end', f'"written":{seq + 1},"dropped":0,"errors":0')

    # ---- tiles: 40 x 40 chunks around spawn (radius 320 blocks), plus some dirty versions ----
    with open(out / 'recorder' / 'map_tiles.jsonl', 'w') as fh:
        s = 0
        for cx in range(-20, 20):
            for cz in range(-20, 20):
                s += 1
                fh.write(json.dumps({'t': T0 + 4000, 'tick': 80, 'seq': s, 'type': 'tile', **_tile(cx, cz)},
                                    separators=(',', ':')) + '\n')
        for i in range(200):
            s += 1
            fh.write(json.dumps({'t': T0 + 60_000 * (i + 1), 'tick': 1200 * (i + 1), 'seq': s, 'type': 'tile',
                                 **_tile(i % 12, i % 5 - 2, v=2 + i // 60, why='dirty')}, separators=(',', ':')) + '\n')

    # ---- agent logs ----
    for k, nm in enumerate(names):
        with open(fixture / 'mindcraft' / ('agent_01.jsonl' if k % 2 == 0 else 'agent_02.jsonl')) as fh:
            src = [json.loads(l) for l in fh]
        other = _name(k + 1 if k % 2 == 0 else k - 1)
        seq = 0
        with open(out / 'mindcraft' / f'{nm}.jsonl', 'w', buffering=1 << 20) as fh:
            def w(rec):
                nonlocal seq
                rec['seq'] = seq
                seq += 1
                fh.write(json.dumps(rec, separators=(',', ':')) + '\n')
            w({'t_wall': (T0 + 2000) / 1000, 'agent': nm, 'pid': 4100 + k, 'seq': 0, 'event': 'agent_start',
               'load_mem': False, 'count_id': k})
            ndec = 0
            skip_llm = False
            for r in range(reps):
                shift = r * PERIOD
                recs = []
                for rec in src:
                    rel = rec['t_wall'] * 1000 - T0
                    if rec['event'] == 'agent_start' or rel < 3000 or rel >= 90000:
                        continue
                    rec = json.loads(_rename(json.dumps(rec, separators=(',', ':')), k // 2))
                    rec['agent'] = nm
                    rec['t_wall'] = round(rec['t_wall'] + shift / 1000, 3)
                    if rec['event'] == 'llm_call' and skip_llm:
                        skip_llm = False
                        continue
                    if rec['event'] == 'decision':
                        ndec += 1
                        if ndec % decision_every and rec.get('command') != '!sendMessage':
                            skip_llm = True
                            continue
                        pre = _text(ndec + k, 120 + (ndec * 37) % 500)
                        rec['pre_text'] = pre + ' '
                        rec['reply'] = rec['pre_text'] + rec['reply'] + ' ' + _text(ndec * 3 + k, (ndec * 53) % 400)
                        recs.append(rec)
                        recs.append({'t_wall': round(rec['t_wall'] + 0.01, 3), 'agent': nm, 'event': 'action_start',
                                     'label': 'action:' + str(rec.get('command', '!x'))[1:], 'source': 'command'})
                        recs.append({'t_wall': round(rec['t_wall'] + 4.0, 3), 'agent': nm, 'event': 'action_end',
                                     'label': 'action:' + str(rec.get('command', '!x'))[1:], 'source': 'command',
                                     'success': True, 'interrupted': False, 'timedout': False, 'duration_s': 4.0,
                                     'output': 'Action output:\n' + _text(ndec, 200)})
                        recs.append({'t_wall': round(rec['t_wall'] + 4.01, 3), 'agent': nm,
                                     'event': 'command_result', 'command': rec.get('command'),
                                     'result': 'Action output:\n' + _text(ndec, 200)})
                        continue
                    recs.append(rec)
                base = T0 + 3000 + shift
                for i in range(0, PERIOD, 167):        # ~6 perceived events per second
                    recs.append({'t_wall': round((base + i) / 1000, 3), 'agent': nm, 'event': 'world_event',
                                 'kind': 'entitySpawn' if i % 3 else 'playerCollect', 'id': 1000 + i % 977,
                                 'type': MOB_TYPES[i % len(MOB_TYPES)], 'x': round(i % 61 - 30.5, 1), 'y': 70.0,
                                 'z': round(i % 47 - 23.5, 1), 'collector': other if i % 5 == 0 else None})
                recs.sort(key=lambda x: x['t_wall'])
                for rec in recs:
                    rec.setdefault('pid', 4100 + k)
                    w(rec)

    meta = json.loads((fixture / 'run_meta.json').read_text())
    meta.update({'run_name': out.name, 'k': agents, 't_measure_end': t_end / 1000, 't_stop_begin': t_end / 1000})
    meta['stop']['n'] = 500
    meta['stop']['decisions_at_stop'] = {nm: 500 for nm in names}
    meta['stop']['t_decision_n'] = {nm: t_end / 1000 for nm in names}
    (out / 'run_meta.json').write_text(json.dumps(meta, indent=1) + '\n')
    shutil.copy(fixture / 'recorder' / 'recorder_status.json', out / 'recorder' / 'recorder_status.json')
    sizes = {p.relative_to(out).as_posix(): p.stat().st_size for p in out.rglob('*.jsonl')}
    if not quiet:
        tot = sum(sizes.values())
        print(f'wrote {out} in {time.time() - t_start:.1f} s: events {sizes["recorder/events.jsonl"] / 1e6:.1f} MB, '
              f'tiles {sizes["recorder/map_tiles.jsonl"] / 1e6:.1f} MB, agent logs '
              f'{sum(v for k, v in sizes.items() if k.startswith("mindcraft")) / 1e6:.1f} MB, total {tot / 1e6:.1f} MB')
    return sizes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('out_dir')
    ap.add_argument('--agents', type=int, default=8)
    ap.add_argument('--minutes', type=float, default=120)
    ap.add_argument('--mobs', type=int, default=150)
    ap.add_argument('--items', type=int, default=40)
    ap.add_argument('--decision-every', type=int, default=2, help='1 = fixture rate (stress), 2 = ~620/agent in 2 h')
    a = ap.parse_args(argv)
    make_large_run(a.out_dir, a.agents, a.minutes, a.mobs, a.items, a.decision_every)


if __name__ == '__main__':
    sys.exit(main())
