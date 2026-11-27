#!/usr/bin/env python3
"""Tests for the replay / live viewer (stdlib unittest).

    python3 viewer/test_viewer.py            # all tests, including the ~100 MB synthetic run (about 20-30 s)
    MCREC_SKIP_LARGE=1 python3 viewer/test_viewer.py

Work folders go to viewer/.test_tmp/ (git-ignored) and are removed afterwards (set MCREC_KEEP_TMP=1 to keep them).
The fixture in recorder/fixtures/sample_run/ is only read, never written: every test works on a copy.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import recindex  # noqa: E402
import serve  # noqa: E402
from make_large_run import make_large_run  # noqa: E402

FIXTURE = HERE.parent / 'recorder' / 'fixtures' / 'sample_run'
TMP_ROOT = HERE / '.test_tmp'
SOURCES = ['recorder/events.jsonl', 'recorder/map_tiles.jsonl', 'mindcraft/agent_01.jsonl', 'mindcraft/agent_02.jsonl']
OPEN_LIMIT_S = float(os.environ.get('MCREC_OPEN_LIMIT_S', '10'))
PAYLOAD_LIMIT = 15 * 1024 * 1024


def tmpdir(tag):
    TMP_ROOT.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=tag + '_', dir=TMP_ROOT))


def cleanup(path):
    """Remove a work folder; only ever inside viewer/.test_tmp/."""
    path = Path(path).resolve()
    if os.environ.get('MCREC_KEEP_TMP') or TMP_ROOT.resolve() not in path.parents:
        return
    shutil.rmtree(path, ignore_errors=True)


def copy_fixture(dst: Path):
    shutil.copytree(FIXTURE, dst, ignore=shutil.ignore_patterns('viewer_cache'))
    return dst


class Server:
    def __init__(self, root, cache_root=None):
        self.srv = serve.make_server(root, port=0, cache_root=cache_root, log=lambda *a: None)
        self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def get(self, path, gz=False):
        """(parsed JSON or bytes, transferred bytes, decoded bytes)"""
        req = urllib.request.Request(self.base + path, headers={'Accept-Encoding': 'gzip'} if gz else {})
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
            raw = gzip.decompress(body) if r.headers.get('Content-Encoding') == 'gzip' else body
            ctype = r.headers.get('Content-Type', '')
        data = json.loads(raw) if ctype.startswith('application/json') else raw
        return data, len(body), len(raw)

    def json(self, path):
        return self.get(path)[0]

    def status(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def by_kind(events, k):
    return [e for e in events if e['k'] == k]


def fmt_diff(d):
    return ', '.join(f'{k}:{"+" if v > 0 else ""}{v}' for k, v in d.items())


# ------------------------------------------------------------------------------------------------------------------
class FixtureTests(unittest.TestCase):
    """Index + every API endpoint on a copy of the sample run, inside a campaign layout (worlds/*/)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tmpdir('fixture')
        cls.rdir = copy_fixture(cls.tmp / 'campaign' / 'worlds' / 'w0001__base')
        cls.srv = Server(cls.tmp / 'campaign')
        cls.rid = 'w0001__base'
        cls.meta = cls.srv.json(f'/api/run/{cls.rid}/meta')
        cls.events = cls.srv.json(f'/api/run/{cls.rid}/events')

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()
        cleanup(cls.tmp)

    def test_index_builds(self):
        cache = self.rdir / 'viewer_cache'
        for name in ('manifest.json', 'events.json.gz', 'tracks.json.gz', 'tiles.json.gz', 'tiles_hist.json.gz',
                     'tiles_detail.json.gz', 'decisions.json.gz'):
            self.assertTrue((cache / name).is_file(), name)
        man = json.loads((cache / 'manifest.json').read_text())
        self.assertEqual(man['version'], recindex.INDEX_VERSION)
        self.assertEqual(set(man['signature']), set(SOURCES))
        self.assertEqual(len(man['summary']['chunks']), 2)
        for k in man['summary']['chunks']:
            self.assertTrue((cache / f'win_{k}.jsonl.gz').is_file())
        # second open is a cache hit
        idx = recindex.open_index(self.rdir)
        self.assertFalse(idx.rebuilt)

    def test_runs(self):
        runs = self.srv.json('/api/runs')['runs']
        self.assertEqual(len(runs), 1)
        r = runs[0]
        self.assertEqual((r['id'], r['world'], r['condition'], r['status']), (self.rid, 'w0001', 'base', 'ok'))
        self.assertEqual(r['seed'], '-4172093487123456789')        # string: exact 64-bit value
        self.assertEqual(r['agents'], ['agent_01', 'agent_02'])
        self.assertAlmostEqual(r['duration_s'], 87.0)
        self.assertFalse(r['live'])

    def test_meta(self):
        m = self.meta
        self.assertEqual(m['meta']['run_name'], 'w0001__base')
        s = m['summary']
        self.assertEqual(s['agents'], ['agent_01', 'agent_02'])
        self.assertEqual(s['observers'], ['Observer'])
        self.assertEqual(s['per_agent']['agent_01']['decisions'], 15)
        self.assertEqual(s['per_agent']['agent_02']['decisions'], 15)
        self.assertEqual(s['per_agent']['agent_02']['deaths'], 1)
        self.assertEqual(s['per_agent']['agent_02']['world_events'], 1)
        self.assertEqual(s['gifts'], 1)
        self.assertEqual(s['border'], {'size': 512, 'center': [0, 0]})
        self.assertEqual(m['stop']['n'], 15)
        self.assertEqual(s['t_start'], 1795800000000)
        self.assertEqual(s['cursor'], {f: (self.rdir / f).stat().st_size for f in SOURCES})

    def test_tracks(self):
        tr = self.srv.json(f'/api/run/{self.rid}/tracks')
        self.assertEqual(sorted(tr['players']), ['agent_01', 'agent_02'])
        with open(self.rdir / 'recorder' / 'events.jsonl') as fh:
            raw = [json.loads(l) for l in fh]
        for name, p in tr['players'].items():
            secs, last = [], None
            for r in raw:
                if r['type'] == 'pos' and name in r['players'] and r['t'] // 1000 != last:
                    last = r['t'] // 1000
                    secs.append((r['t'] // 1000 * 1000, r['players'][name]))
            self.assertEqual(p['n'], len(secs))
            t = x = z = 0
            for i, (ts, v) in enumerate(secs):          # undo the delta coding
                t += p['t'][i]
                x += p['x'][i]
                z += p['z'][i]
                self.assertEqual(tr['t0'] + t * tr['unit_t'], ts)
                self.assertAlmostEqual(x * tr['unit_xyz'], v[1], delta=0.051)
                self.assertAlmostEqual(z * tr['unit_xyz'], v[3], delta=0.051)
        self.assertEqual(tr['players']['agent_01']['n'], 88)        # 3..90 s
        self.assertEqual(tr['players']['agent_02']['n'], 85)        # minus 61..63 s while dead

    def test_window(self):
        t0 = 1795800000000
        w = self.srv.json(f'/api/run/{self.rid}/window?from={t0 + 10000}&to={t0 + 20000}')
        self.assertEqual({k: len(v['t']) for k, v in w['pos'].items()}, {'agent_01': 40, 'agent_02': 40})
        self.assertEqual(len(w['vitals']), 10)
        self.assertEqual(w['mobs'], [])
        w = self.srv.json(f'/api/run/{self.rid}/window?from={t0 + 45000}&to={t0 + 65000}')   # spans two minute files
        self.assertEqual(len(w['mobs']), 16)
        self.assertEqual(w['mobs'][0][1][0][1], 'zombie')
        self.assertEqual(len(w['pos']['agent_02']['t']), 80 - 12)                         # dead 61..64 s
        self.assertTrue(all(a < b for a, b in zip(w['pos']['agent_01']['t'], w['pos']['agent_01']['t'][1:])))

    def test_events(self):
        ev = self.events
        self.assertEqual([e['t'] for e in ev], sorted(e['t'] for e in ev))
        gifts = [e for e in ev if e['k'] == 'pickup' and e.get('gift')]
        self.assertEqual(len(gifts), 1)
        g = gifts[0]
        self.assertEqual((g['from'], g['a'], g['item']), ('agent_01', 'agent_02', 'cobblestone:3'))
        self.assertEqual(g['p0'], [38.0, 71.2, 0.5])                                     # where it was thrown
        self.assertEqual(len(g['p1']), 3)                                                # receiver at pickup
        cont = by_kind(ev, 'container')
        self.assertEqual(len(cont), 2)
        self.assertEqual([fmt_diff(c['diff']) for c in cont], ['bread:+5', 'bread:-2'])
        self.assertEqual([c['a'] for c in cont], ['agent_01', 'agent_02'])
        self.assertEqual(cont[0]['t0'], 1795800022000)
        wh = by_kind(ev, 'whisper')
        self.assertEqual(len(wh), 1)
        self.assertEqual((wh[0]['a'], wh[0]['to'], wh[0]['text']), ('agent_02', ['agent_01'], "I'm west of spawn."))
        self.assertEqual(len(by_kind(ev, 'death')), 1)
        self.assertEqual(by_kind(ev, 'death')[0]['killer'], 'zombie#901')
        chat = by_kind(ev, 'chat')
        self.assertEqual(len(chat), 2)
        self.assertEqual([bool(c.get('obs')) for c in chat], [False, True])
        dec = by_kind(ev, 'decision')
        self.assertEqual({a: sum(1 for d in dec if d['a'] == a) for a in ('agent_01', 'agent_02')},
                         {'agent_01': 15, 'agent_02': 15})
        d = next(d for d in dec if d.get('pre'))
        self.assertEqual((d['cmd'], d['args'], d['pre'], d['reply']),
                         ('!sendMessage', ['agent_01', "I'm west of spawn."], 'Replying. ',
                          '!sendMessage("agent_01", "I\'m west of spawn.")'))
        counts = {k: len(by_kind(ev, k)) for k in ('message_sent', 'chat_in', 'state', 'llm', 'agent_death',
                                                    'agent_respawn', 'command', 'craft', 'block_place',
                                                    'block_break', 'drop', 'pickup', 'damage', 'respawn',
                                                    'command_result')}
        self.assertEqual(counts, {'message_sent': 2, 'chat_in': 2, 'state': 36, 'llm': 30, 'agent_death': 1,
                                  'agent_respawn': 1, 'command': 1, 'craft': 1, 'block_place': 1,
                                  'block_break': 1, 'drop': 1, 'pickup': 2, 'damage': 6, 'respawn': 1,
                                  'command_result': 1})
        self.assertEqual(by_kind(ev, 'chat_in')[0]['text'], 'Anyone near spawn?')
        self.assertTrue(all(isinstance(e['t'], int) for e in ev))
        # agent state inventories are delta-coded: present on the first record and when changed
        st = [e for e in by_kind(ev, 'state') if e['a'] == 'agent_01']
        self.assertEqual(st[0]['inv'], {'oak_log': 1})
        self.assertNotIn('inv', st[1])

    def test_tiles(self):
        tl = self.srv.json(f'/api/run/{self.rid}/tiles')
        self.assertEqual(len(tl['tiles']), 21)
        self.assertEqual(len(tl['versions']), 22)
        t20 = next(t for t in tl['tiles'] if (t['cx'], t['cz']) == (2, 0))
        self.assertEqual((t20['v'], t20['why']), (2, 'dirty'))
        import base64
        self.assertEqual(len(base64.b64decode(t20['rgb'])), 768)
        self.assertNotIn('h', t20)                                          # per-chunk detail is lazy
        det = self.srv.json(f'/api/run/{self.rid}/tile?dim=o&cx=2&cz=0')
        self.assertEqual((det['v'], len(base64.b64decode(det['h'])), len(base64.b64decode(det['top']))), (2, 512, 256))
        self.assertEqual(det['pal'], ['grass_block', 'water'])
        h = base64.b64decode(det['h'])
        self.assertEqual(int.from_bytes(h[0:2], 'little') - 64, 68 + (32 * 0) % 4)          # column x=32, z=0
        self.assertEqual(self.srv.status(f'/api/run/{self.rid}/tile?dim=o&cx=99&cz=0'), 404)
        early = self.srv.json(f'/api/run/{self.rid}/tiles?at=1795800010000')
        self.assertEqual(next(t for t in early['tiles'] if (t['cx'], t['cz']) == (2, 0))['v'], 1)
        self.assertEqual(len(self.srv.json(f'/api/run/{self.rid}/tiles?at=1795800000000')['tiles']), 0)

    def test_live_on_finished_run(self):
        cur = json.dumps(self.meta['summary']['cursor'])
        r = self.srv.json(f'/api/run/{self.rid}/live?cursor={urllib.request.quote(cur)}')
        self.assertFalse(r['more'])
        self.assertTrue(all(f['n'] == 0 for f in r['files'].values()))
        r = self.srv.json(f'/api/run/{self.rid}/live?cursor=%7B%7D&norm=1&lines=0')   # from the start
        self.assertEqual(len(r['norm']['events']), len(self.events))
        self.assertNotIn('lines', r['files']['recorder/events.jsonl'])

    def test_decision_endpoint(self):
        self.assertEqual(self.srv.status(f'/api/run/{self.rid}/decision?a=agent_01&t=1795800004000'), 404)

    def test_errors(self):
        self.assertEqual(self.srv.status('/api/run/nope/meta'), 404)
        self.assertEqual(self.srv.status(f'/api/run/{self.rid}/window?from=5'), 400)
        self.assertEqual(self.srv.status(f'/api/run/{self.rid}/live?cursor=%5B1%5D'), 400)
        self.assertEqual(self.srv.status('/static/..%2Fserve.py'), 404)
        self.assertEqual(self.srv.status('/static/../recindex.py'), 404)
        self.assertEqual(self.srv.status('/api/nothing'), 404)

    def test_static_ui(self):
        html = self.srv.get('/')[0].decode()
        self.assertIn('<canvas id="map"', html)
        for ref in ('/static/app.js', '/static/style.css', '/static/favicon.svg'):
            self.assertIn(ref, html)
            self.assertEqual(self.srv.status(ref), 200)
        js = self.srv.get('/static/app.js')[0].decode()
        self.assertIn("'use strict'", js)
        self.assertNotIn('http://', js.replace('http://127.0.0.1', ''))   # no CDN / remote fetches
        self.assertNotIn('https://', js + html)
        node = shutil.which('node')
        if not node:
            self.skipTest('node not installed: JS syntax check skipped')
        p = subprocess.run([node, '--check', str(HERE / 'static' / 'app.js')], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)


# ------------------------------------------------------------------------------------------------------------------
class RebuildTests(unittest.TestCase):
    def test_rebuild_when_sources_change(self):
        tmp = tmpdir('rebuild')
        try:
            run = copy_fixture(tmp / 'w0001__base')
            srv = Server(run)                              # --root pointing at one run folder
            try:
                rid = 'w0001__base'
                self.assertTrue(srv.json(f'/api/run/{rid}/meta')['index']['rebuilt'])
                self.assertFalse(srv.json(f'/api/run/{rid}/meta')['index']['rebuilt'])
                with open(run / 'mindcraft' / 'agent_01.jsonl', 'a') as fh:
                    fh.write(json.dumps({'t_wall': 1795800091.0, 'agent': 'agent_01', 'pid': 1, 'seq': 99,
                                         'event': 'decision', 'command': '!stop', 'args': [], 'empty': False,
                                         'reply': '!stop', 'pre_text': ''}) + '\n')
                m = srv.json(f'/api/run/{rid}/meta')
                self.assertTrue(m['index']['rebuilt'])
                self.assertEqual(m['summary']['per_agent']['agent_01']['decisions'], 16)
                # a restarted server reuses the cache on disk
                srv2 = Server(run)
                try:
                    self.assertFalse(srv2.json(f'/api/run/{rid}/meta')['index']['rebuilt'])
                finally:
                    srv2.close()
            finally:
                srv.close()
        finally:
            cleanup(tmp)


# ------------------------------------------------------------------------------------------------------------------
class GzipTests(unittest.TestCase):
    """A finished run whose logs were gzipped gives the same index as the plain one."""

    def test_gzip_inputs(self):
        tmp = tmpdir('gzip')
        try:
            plain = copy_fixture(tmp / 'plain')
            gz = tmp / 'gz'
            (gz / 'recorder').mkdir(parents=True)
            (gz / 'mindcraft').mkdir()
            shutil.copy(FIXTURE / 'run_meta.json', gz / 'run_meta.json')
            for f in SOURCES:
                (gz / (f + '.gz')).write_bytes(gzip.compress((FIXTURE / f).read_bytes()))
            src = recindex.source_files(gz)
            self.assertTrue(src['events'].name.endswith('.gz'))
            self.assertEqual(sorted(src['agents']), ['agent_01', 'agent_02'])
            a, b = recindex.open_index(plain), recindex.open_index(gz)
            for name in ('events', 'tracks', 'tiles'):
                self.assertEqual(json.loads(gzip.decompress(a.blob(name))), json.loads(gzip.decompress(b.blob(name))),
                                 name)
            sa, sb = dict(a.summary), dict(b.summary)
            self.assertEqual(sb['cursor'], {})                    # gz files are final: nothing to tail
            for s in (sa, sb):
                s.pop('cursor')
                s.pop('build')
            self.assertEqual(sa, sb)
            self.assertEqual(a.window(1795800000000, 1795800090000), b.window(1795800000000, 1795800090000))
            self.assertEqual(recindex.live_read(gz, {})['files'], {})
            # a truncated gzip (e.g. being written) is read up to the damage, without an exception
            data = (gz / 'recorder' / 'events.jsonl.gz').read_bytes()
            trunc = tmp / 'trunc'
            (trunc / 'recorder').mkdir(parents=True)
            (trunc / 'recorder' / 'events.jsonl.gz').write_bytes(data[:len(data) // 2])
            rd = recindex.LineReader(trunc / 'recorder' / 'events.jsonl.gz')
            n = sum(1 for _ in rd)
            self.assertTrue(rd.truncated)
            self.assertGreater(n, 0)
        finally:
            cleanup(tmp)


    def test_key_order_does_not_matter(self):
        """Sampled records in the plugin's key order take a no-parse fast path; any other order is parsed. Both must
        give the same index."""
        tmp = tmpdir('keyorder')
        try:
            plain = copy_fixture(tmp / 'plain')
            other = copy_fixture(tmp / 'other')
            with open(FIXTURE / 'recorder' / 'events.jsonl') as fh:
                recs = [json.loads(l) for l in fh]
            with open(other / 'recorder' / 'events.jsonl', 'w') as fh:
                for r in recs:
                    fh.write(json.dumps(r, sort_keys=True) + '\n')       # "players" first: no fast path
            a, b = recindex.open_index(plain), recindex.open_index(other)
            self.assertEqual(a.summary['raw_counts'], b.summary['raw_counts'])
            for name in ('events', 'tracks'):
                self.assertEqual(json.loads(gzip.decompress(a.blob(name))), json.loads(gzip.decompress(b.blob(name))))
            self.assertEqual(a.window(1795800000000, 1795800090000), b.window(1795800000000, 1795800090000))
        finally:
            cleanup(tmp)


# ------------------------------------------------------------------------------------------------------------------
class LiveTests(unittest.TestCase):
    """Start with half of every file, append the rest in odd-sized byte chunks (cutting lines in half), and check that
    the stateless cursor returns exactly the new complete lines, never a partial one."""

    def setUp(self):
        self.tmp = tmpdir('live')
        self.rdir = self.tmp / 'campaign' / 'worlds' / 'w0002__live'
        (self.rdir / 'recorder').mkdir(parents=True)
        (self.rdir / 'mindcraft').mkdir()
        meta = json.loads((FIXTURE / 'run_meta.json').read_text())
        for k in ('t_stop_begin', 't_measure_end', 'status'):
            meta.pop(k)
        (self.rdir / 'run_meta.json').write_text(json.dumps(meta))
        self.rest = {}
        for f in SOURCES:
            lines = (FIXTURE / f).read_bytes().splitlines(keepends=True)
            h = len(lines) // 2
            (self.rdir / f).write_bytes(b''.join(lines[:h]))
            self.rest[f] = b''.join(lines[h:])
        self.srv = Server(self.tmp / 'campaign')
        self.rid = 'w0002__live'

    def tearDown(self):
        self.srv.close()
        cleanup(self.tmp)

    def poll(self, cursor, **kw):
        q = '&'.join(f'{k}={v}' for k, v in kw.items())
        return self.srv.json(f'/api/run/{self.rid}/live?cursor={urllib.request.quote(json.dumps(cursor))}&{q}')

    def test_tail_exact_lines(self):
        runs = self.srv.json('/api/runs')['runs']
        self.assertTrue(runs[0]['live'])
        meta = self.srv.json(f'/api/run/{self.rid}/meta')
        cursor = dict(meta['summary']['cursor'])
        start = dict(cursor)
        self.assertEqual(cursor, {f: (self.rdir / f).stat().st_size for f in SOURCES})
        expect = {f: [l.decode() for l in data.splitlines()] for f, data in self.rest.items()}
        a3 = [json.dumps({'t_wall': 1795800050.0 + i, 'agent': 'agent_03', 'pid': 3, 'seq': i, 'event': 'decision',
                          'command': '!idle', 'args': [], 'empty': False, 'reply': 'x' * (i * 37 % 300),
                          'pre_text': ''}) for i in range(40)]
        expect['mindcraft/agent_03.jsonl'] = a3
        pending = {f: data for f, data in self.rest.items()}
        pending['mindcraft/agent_03.jsonl'] = ''.join(l + '\n' for l in a3).encode()
        got = {f: [] for f in expect}
        sizes = [1, 7, 333, 50, 1500, 2, 919, 64, 4096]
        step = polls = 0
        new_file_seen = False
        while any(pending.values()) or polls == 0:
            for f in list(pending):
                if f == 'mindcraft/agent_03.jsonl' and step < 5:
                    continue                       # the new agent file appears mid-run
                n = sizes[(step + len(f)) % len(sizes)]
                chunk, pending[f] = pending[f][:n], pending[f][n:]
                if chunk:
                    with open(self.rdir / f, 'ab') as fh:
                        fh.write(chunk)
            step += 1
            r = self.poll(cursor)
            polls += 1
            again = self.poll(cursor)
            self.assertEqual({k: v for k, v in r.items() if k != 'now'}, {k: v for k, v in again.items() if k != 'now'},
                             'the cursor is stateless')
            for f, info in r['files'].items():
                for line in info['lines']:
                    json.loads(line)                                        # complete JSON, never a fragment
                got[f].extend(info['lines'])
                self.assertEqual(got[f], expect[f][:len(got[f])], f'{f}: lines out of order or partial')
                consumed = sum(len(l.encode()) + 1 for l in got[f])
                self.assertEqual(r['cursor'][f], start.get(f, 0) + consumed)
                if f == 'mindcraft/agent_03.jsonl' and info['lines']:
                    new_file_seen = True
            cursor = r['cursor']
        r = self.poll(cursor)
        for f, info in r['files'].items():
            got[f].extend(info['lines'])
        self.assertEqual(got, expect)
        self.assertTrue(new_file_seen)
        self.assertGreater(polls, 20)
        # the same span, normalised in one poll from the initial cursor
        r = self.poll(start, norm=1, lines=0)
        norm = r['norm']
        self.assertNotIn('lines', r['files']['recorder/events.jsonl'])
        self.assertEqual(len([e for e in norm['events'] if e['k'] == 'death']), 1)
        self.assertEqual(len([e for e in norm['events'] if e.get('a') == 'agent_03']), 40)
        n_pos = sum(1 for l in expect['recorder/events.jsonl'] if '"type":"pos"' in l)
        self.assertEqual(len(norm['win']['pos']['agent_01']['t']), n_pos)
        # once the whole file is there the index is rebuilt on the next /meta and agrees with the live view
        m = self.srv.json(f'/api/run/{self.rid}/meta')
        self.assertTrue(m['index']['rebuilt'])
        self.assertEqual(m['summary']['per_agent']['agent_03']['decisions'], 40)

    def test_two_megabyte_cap(self):
        self.srv.json(f'/api/run/{self.rid}/meta')
        cursor = dict(self.srv.json(f'/api/run/{self.rid}/meta')['summary']['cursor'])
        f = 'recorder/events.jsonl'
        line = json.dumps({'t': 1795800100000, 'tick': 1, 'seq': 1, 'type': 'pos',
                           'players': {'agent_01': ['o', 1.0, 70.0, 2.0, 0.0, 0.0, 64]}, 'pad': 'p' * 400})
        n = (3 * 1024 * 1024) // (len(line) + 1) + 1
        with open(self.rdir / f, 'ab') as fh:
            fh.write(self.rest[f])
            fh.write((line + '\n').encode() * n)
        total, polls, more = 0, 0, True
        while more:
            r = self.poll(cursor, lines=1)
            info = r['files'][f]
            nbytes = sum(len(l.encode()) + 1 for l in info['lines'])
            self.assertLessEqual(nbytes, recindex.LIVE_MAX_BYTES)
            total += len(info['lines'])
            cursor = r['cursor']
            more = r['more']
            polls += 1
            self.assertLess(polls, 10)
        self.assertGreaterEqual(polls, 2)
        self.assertEqual(total, len(self.rest[f].splitlines()) + n)
        self.assertEqual(cursor[f], (self.rdir / f).stat().st_size)


# ------------------------------------------------------------------------------------------------------------------
@unittest.skipIf(os.environ.get('MCREC_SKIP_LARGE'), 'MCREC_SKIP_LARGE set')
class LargeRunTests(unittest.TestCase):
    """~100 MB events.jsonl (8 agents, 2 h, 4 Hz positions, 150 mobs and 40 items at 1 Hz) + ~90 MB agent logs."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tmpdir('large')
        cls.rdir = cls.tmp / 'campaign' / 'worlds' / 'w0099__big'
        t = time.time()
        cls.sizes = make_large_run(cls.rdir, agents=8, minutes=120, quiet=True)
        cls.gen_s = time.time() - t

    @classmethod
    def tearDownClass(cls):
        cleanup(cls.tmp)

    def test_open_time_and_payload(self):
        ev_mb = self.sizes['recorder/events.jsonl'] / 1e6
        self.assertGreater(ev_mb, 90)
        srv = Server(self.tmp / 'campaign')
        try:
            rid = 'w0099__big'
            t = time.time()
            meta, m_tx, m_raw = srv.get(f'/api/run/{rid}/meta', gz=True)
            cold = time.time() - t
            self.assertTrue(meta['index']['rebuilt'])
            s = meta['summary']
            t = time.time()
            got = {'meta': (m_tx, m_raw)}
            for name in ('tracks', 'events', 'tiles'):
                _, tx, raw = srv.get(f'/api/run/{rid}/{name}', gz=True)
                got[name] = (tx, raw)
            mid = (s['t_start'] + s['t_end']) // 2
            w, tx, raw = srv.get(f'/api/run/{rid}/window?from={mid}&to={mid + 120000}', gz=True)
            got['window_2min'] = (tx, raw)
            fetch = time.time() - t
            tx_total = sum(v[0] for v in got.values())
            raw_total = sum(v[1] for v in got.values())
            self.assertEqual(len(w['pos']), 8)
            self.assertEqual(len(w['pos']['agent_01']['t']), 480)
            self.assertEqual(len(w['mobs']), 120)
            # a cut decision preview has its full text behind /decision
            ev = srv.json(f'/api/run/{rid}/events')
            cut = next(e for e in ev if e['k'] == 'decision' and e.get('rt'))
            full = srv.json(f'/api/run/{rid}/decision?a={cut["a"]}&t={cut["t"]}')
            self.assertTrue(full['reply'].endswith(cut['reply'].rstrip('…')[-20:]) or len(full['reply']) > 300)
            # warm open after a server restart: cache hit
            srv2 = Server(self.tmp / 'campaign')
            try:
                t = time.time()
                self.assertFalse(srv2.json(f'/api/run/{rid}/meta')['index']['rebuilt'])
                warm = time.time() - t
            finally:
                srv2.close()
            src_mb = s['build']['source_bytes'] / 1e6
            report = (f'\n  large run: events.jsonl {ev_mb:.1f} MB, all sources {src_mb:.1f} MB '
                      f'({s["build"]["lines"]:,} lines, generated in {self.gen_s:.1f} s)\n'
                      f'  cold open (index build + /meta): {cold:.2f} s; warm open after restart: {warm:.3f} s\n'
                      f'  initial payload: {tx_total / 1e6:.2f} MB transferred (gzip), {raw_total / 1e6:.2f} MB decoded '
                      f'in {fetch:.2f} s\n    ' +
                      ', '.join(f'{k} {v[0] / 1e6:.2f}/{v[1] / 1e6:.2f} MB' for k, v in got.items()) +
                      f'\n  cache on disk: {sum(p.stat().st_size for p in (self.rdir / "viewer_cache").iterdir()) / 1e6:.1f} MB')
            print(report, file=sys.stderr)
            self.assertLess(cold, OPEN_LIMIT_S, report)
            self.assertLess(warm, 1.0, report)
            self.assertLessEqual(tx_total, PAYLOAD_LIMIT, report)
        finally:
            srv.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
