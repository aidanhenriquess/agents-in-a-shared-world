#!/usr/bin/env python3
"""recindex: read one recorded run folder (recorder/INTERFACES.md sections 1, 4, 5, 6, 8) and cache what the
viewer needs in <run>/viewer_cache/.

Standard library only. The same normaliser is used for the cached index and for live tailing, so replay and live
show the same records.

Cache layout (all JSON, gzipped, written atomically; files are only ever overwritten, never deleted):
    manifest.json          index version, source signature {relpath: [size, mtime_ns]}, summary
    tracks.json.gz         1 Hz positions per player, columnar and delta-coded
    events.json.gz         every discrete event (server stream + agent logs), compact, sorted by t
    tiles.json.gz          latest tile per (dim, cx, cz) (rgb only) + the list of all versions (no pixels)
    tiles_detail.json.gz   heights / top materials of the latest tiles, for /tile?dim=&cx=&cz= (hover readout)
    tiles_hist.json.gz     every tile version's rgb, for /tiles?at=<t>
    decisions.json.gz      full reply / pre_text of decisions whose preview was cut, for /decision?a=&t=
    win_<minute>.jsonl.gz  the raw pos / mobs / items / vitals lines of one 60 s window (parsed on request)

The index is rebuilt when the size or mtime of any source file changes (or INDEX_VERSION changes).

    python3 viewer/recindex.py <run_dir> [--force]      # build (or check) one run's cache and print the summary
"""
from __future__ import annotations

import bisect
import gzip
import hashlib
import json
import math
import os
import re
import sys
import threading
import time
import zlib
from collections import OrderedDict
from operator import itemgetter
from pathlib import Path

INDEX_VERSION = 4
WIN_MS = 60_000                 # one window file per minute of host time
TRACK_MS = 1_000                # overview track resolution
LIVE_MAX_BYTES = 2 * 1024 * 1024
READ_CHUNK = 8 * 1024 * 1024
RESULT_CAP = 400                # command_result / action_end text kept in the event list
TEXT_CAP = 4000                 # agent replies are already capped at 4000 by the agent
PREVIEW_CAP = 300               # decision pre_text / reply previews in the cached event list (full text: /decision)
STALE_TAIL_S = 30               # an unterminated last line is accepted only if the file is older than this
VIEWER_DIR = Path(__file__).resolve().parent

# mindcraft/<agent name>.jsonl: agent_01 ... or drawn names (Emily, ...; common/agent_names.py, 2026-11-27); not the
# Mindcraft main process's mindcraft_main.jsonl
AGENT_FILE_RE = re.compile(r'^(?!mindcraft_main\.)([A-Za-z0-9_-]{1,40})\.jsonl(\.gz)?$')
WORLD_EVENT_RE = re.compile(rb'"event"\s*:\s*"world_event"')
POS_COLS = ('t', 'd', 'x', 'y', 'z', 'yaw', 'f')
# Fast path for the bulk of events.jsonl: a sampled record written with the plugin's key order is filed by its
# prefix, without parsing. The match is anchored at the start of the object, so t and type are the top-level ones;
# any other layout takes the normal json.loads path.
SAMPLED_RE = re.compile(rb'\{"t":(\d+),"tick":-?\d+,"seq":\d+,"type":"(pos|mobs|items|vitals)"')

# Server record types that only feed the window files (never the event list).
SAMPLED = {'pos', 'mobs', 'items', 'vitals'}
# Server record types that are counted but not listed (too many, or covered elsewhere).
COUNT_ONLY = {'inv', 'inv_full', 'block_drop', 'item_merge', 'item_despawn', 'mob_seen', 'mob_gone',
              'container_open'}


# ---------------------------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------------------------
def read_json(path):
    try:
        with open(path, 'rb') as fh:
            return json.loads(fh.read())
    except (OSError, ValueError):
        return None


def _finite(o):
    """Replace NaN/inf (which JSON.parse rejects) by None, recursively."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, list):
        return [_finite(v) for v in o]
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    return o


def dumps(obj) -> bytes:
    try:
        s = json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    except ValueError:
        s = json.dumps(_finite(obj), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return s.encode('utf-8')


def _atomic_write(path: Path, data: bytes):
    tmp = path.with_name(f'{path.name}.tmp{os.getpid()}.{threading.get_ident()}')
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, path)


def write_gz_json(path: Path, obj, level=6):
    raw = dumps(obj)
    gz = gzip.compress(raw, compresslevel=level, mtime=0)
    _atomic_write(path, gz)
    return len(raw), len(gz)


def read_gz_json(path: Path):
    with open(path, 'rb') as fh:
        return json.loads(gzip.decompress(fh.read()))


def _cap(s, n):
    if s is None:
        return None
    if not isinstance(s, str):
        s = str(s)
    return s if len(s) <= n else s[:n] + '…'


def _nm(v):
    """A player value ({name,uuid}) or entity value ({eid,type}) as a short display string."""
    if v is None:
        return None
    if isinstance(v, dict):
        n = v.get('name')
        if n is not None:
            return str(n)
        typ = v.get('type')
        if typ is not None:
            eid = v.get('eid')
            return f'{typ}#{eid}' if eid is not None else str(typ)
        return _cap(json.dumps(v), 60)
    return str(v)


def _is_player(v):
    return isinstance(v, dict) and 'name' in v


def _scalars(r, skip=('t', 'tick', 'seq', 'type', 'event', 't_wall', 'agent', 'pid')):
    out = {}
    for k, v in r.items():
        if k in skip:
            continue
        if v is None or isinstance(v, (bool, int, float)):
            out[k] = v
        elif isinstance(v, str):
            out[k] = _cap(v, 300)
    return out


# ---------------------------------------------------------------------------------------------------------------
# run discovery
# ---------------------------------------------------------------------------------------------------------------
def is_run_dir(p: Path) -> bool:
    return p.is_dir() and ((p / 'run_meta.json').is_file() or (p / 'recorder').is_dir()
                           or (p / 'mindcraft').is_dir())


def safe_id(name: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]', '_', name) or 'run'


def find_runs(root) -> dict:
    """{run_id: Path}. `root` is one run folder, or a campaign folder with worlds/*/ (or run folders directly)."""
    root = Path(root).resolve()
    if is_run_dir(root) and not (root / 'worlds').is_dir():
        return {safe_id(root.name): root}
    seen, cands = set(), []
    for base in (root / 'worlds', root):
        if not base.is_dir():
            continue
        for p in sorted(base.iterdir()):
            if p.name.startswith(('.', '_')) or p.name in ('viewer_cache', 'worlds'):
                continue
            rp = p.resolve()
            if rp not in seen and is_run_dir(p):
                seen.add(rp)
                cands.append(p)
    out = {}
    for p in cands:
        rid, n = safe_id(p.name), 2
        while rid in out:
            rid, n = f'{safe_id(p.name)}~{n}', n + 1
        out[rid] = p
    return out


def _pick(plain: Path):
    """Prefer the growing/complete plain file; fall back to the gzipped one written after the run."""
    if plain.is_file():
        return plain
    gz = plain.with_name(plain.name + '.gz')
    return gz if gz.is_file() else None


def source_files(run_dir) -> dict:
    run_dir = Path(run_dir)
    rec = run_dir / 'recorder'
    out = {'events': _pick(rec / 'events.jsonl'), 'tiles': _pick(rec / 'map_tiles.jsonl'), 'agents': {}}
    md = run_dir / 'mindcraft'
    if md.is_dir():
        found = {}
        for p in md.iterdir():
            m = AGENT_FILE_RE.match(p.name)
            if m and p.is_file():
                found.setdefault(m.group(1), []).append(p)
        for name in sorted(found):
            ps = found[name]
            plain = [p for p in ps if p.name.endswith('.jsonl')]
            out['agents'][name] = plain[0] if plain else ps[0]
    return out


def _all_sources(run_dir, src):
    files = [src['events'], src['tiles'], *src['agents'].values()]
    return [p for p in files if p is not None]


def signature(run_dir, src=None) -> dict:
    run_dir = Path(run_dir)
    src = src or source_files(run_dir)
    sig = {}
    for p in _all_sources(run_dir, src):
        try:
            st = p.stat()
        except OSError:
            continue
        sig[p.relative_to(run_dir).as_posix()] = [st.st_size, st.st_mtime_ns]
    return sig


def tail_files(run_dir) -> dict:
    """Plain (growing) files that live mode tails: {relpath: Path}."""
    run_dir = Path(run_dir)
    out = {}
    for rel in ('recorder/events.jsonl', 'recorder/map_tiles.jsonl'):
        p = run_dir / rel
        if p.is_file():
            out[rel] = p
    md = run_dir / 'mindcraft'
    if md.is_dir():
        for p in sorted(md.iterdir()):
            m = AGENT_FILE_RE.match(p.name)
            if m and not m.group(2) and p.is_file():
                out['mindcraft/' + p.name] = p
    return out


# ---------------------------------------------------------------------------------------------------------------
# line reading
# ---------------------------------------------------------------------------------------------------------------
def _gz_blocks(path, chunk=1 << 20, state=None):
    """Decompressed blocks of a gzip file (multi-member too). A truncated stream (still being written, or cut)
    yields everything up to the damage; state['truncated'] is then set."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    with open(path, 'rb') as fh:
        while True:
            comp = fh.read(chunk)
            if not comp:
                break
            try:
                out = d.decompress(comp)
                if out:
                    yield out
                while d.eof and d.unused_data:          # next gzip member
                    rest = d.unused_data
                    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
                    out = d.decompress(rest)
                    if out:
                        yield out
            except zlib.error:
                if state is not None:
                    state['truncated'] = True
                return
    if state is not None and not d.eof:
        state['truncated'] = True


class LineReader:
    """Iterate the complete lines of a .jsonl or .jsonl.gz file (bytes, without the newline).

    Plain files are read from `start` up to `limit` bytes (the size seen when the build started), and only
    newline-terminated lines are returned, unless `accept_tail` (then a final unterminated line that parses as JSON
    is returned too). `.end` is the byte offset after the last returned line, i.e. the live cursor. A gzip file is
    final: its last line is returned even without a newline, and a truncated stream ends quietly (`.truncated`)."""

    def __init__(self, path: Path, start=0, limit=None, accept_tail=False):
        self.path, self.start, self.limit, self.accept_tail = Path(path), start, limit, accept_tail
        self.gz = self.path.name.endswith('.gz')
        self.end = None if self.gz else start
        self.truncated = False
        self.bytes = 0

    def _plain_blocks(self):
        with open(self.path, 'rb') as fh:
            if self.start:
                fh.seek(self.start)
            remaining = None if self.limit is None else max(0, self.limit - self.start)
            while True:
                n = READ_CHUNK if remaining is None else min(READ_CHUNK, remaining)
                if n <= 0:
                    return
                data = fh.read(n)
                if not data:
                    return
                if remaining is not None:
                    remaining -= len(data)
                yield data

    def __iter__(self):
        gz = self.gz
        state = {}
        blocks = _gz_blocks(self.path, state=state) if gz else self._plain_blocks()
        try:
            pos = self.start
            buf = b''
            for data in blocks:
                self.bytes += len(data)
                buf = buf + data if buf else data
                cut = buf.rfind(b'\n')
                if cut < 0:
                    continue
                body, buf = buf[:cut], buf[cut + 1:]
                pos += cut + 1
                if not gz:
                    self.end = pos
                for ln in body.split(b'\n'):
                    if ln and not ln.isspace():
                        yield ln
            if buf.strip() and (gz or self.accept_tail):
                try:
                    json.loads(buf)
                except ValueError:
                    return
                if not gz:
                    self.end = pos + len(buf)
                yield buf
        finally:
            self.truncated = bool(state.get('truncated'))
            blocks.close()


# ---------------------------------------------------------------------------------------------------------------
# window accumulator (4 Hz positions, mobs, items, vitals) shared by the index and live mode
# ---------------------------------------------------------------------------------------------------------------
class WinAcc:
    __slots__ = ('pos', 'mobs', 'items', 'vitals')

    def __init__(self):
        self.pos = {}       # name -> 7 parallel lists (POS_COLS)
        self.mobs = []      # [t, [[eid,type,dim,x,y,z,hp,target], ...]]
        self.items = []     # [t, [[eid,"mat:count",dim,x,y,z], ...]]
        self.vitals = []    # [t, {name: [health,food,saturation,air,xp_level,armor]}]

    def add_pos(self, t, players):
        pos = self.pos
        for name, v in players.items():
            try:
                d, x, y, z = v[0], v[1], v[2], v[3]
            except (TypeError, IndexError, KeyError):
                continue
            c = pos.get(name)
            if c is None:
                c = pos[name] = ([], [], [], [], [], [], [])
            c[0].append(t)
            c[1].append(d)
            c[2].append(x)
            c[3].append(y)
            c[4].append(z)
            c[5].append(v[4] if len(v) > 4 else None)
            c[6].append(v[6] if len(v) > 6 else 0)

    def add_rec(self, r):
        typ, t = r.get('type'), r.get('t')
        if not isinstance(t, (int, float)):
            return
        t = int(t)
        if typ == 'pos':
            self.add_pos(t, r.get('players') or {})
        elif typ == 'mobs':
            self.mobs.append([t, r.get('mobs') or []])
        elif typ == 'items':
            self.items.append([t, r.get('items') or []])
        elif typ == 'vitals':
            self.vitals.append([t, r.get('players') or {}])

    def to_obj(self):
        return {'pos': {n: dict(zip(POS_COLS, c)) for n, c in self.pos.items()},
                'mobs': self.mobs, 'items': self.items, 'vitals': self.vitals}

    def sort(self):
        for n, c in list(self.pos.items()):
            ts = c[0]
            if all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1)):
                continue
            order = sorted(range(len(ts)), key=ts.__getitem__)
            self.pos[n] = tuple([col[i] for i in order] for col in c)
        for lst in (self.mobs, self.items, self.vitals):
            lst.sort(key=itemgetter(0))


def slice_window(obj, frm, to):
    """Slice a window object (dict form) to frm <= t < to."""
    out = {'pos': {}, 'mobs': [], 'items': [], 'vitals': []}
    for n, c in (obj.get('pos') or {}).items():
        ts = c['t']
        i0, i1 = bisect.bisect_left(ts, frm), bisect.bisect_left(ts, to)
        if i1 > i0:
            out['pos'][n] = {k: c[k][i0:i1] for k in POS_COLS}
    for key in ('mobs', 'items', 'vitals'):
        lst = obj.get(key) or []
        ts = [r[0] for r in lst]
        i0, i1 = bisect.bisect_left(ts, frm), bisect.bisect_left(ts, to)
        out[key] = lst[i0:i1]
    return out


def merge_windows(parts):
    out = {'pos': {}, 'mobs': [], 'items': [], 'vitals': []}
    for p in parts:
        for n, c in p['pos'].items():
            d = out['pos'].get(n)
            if d is None:
                out['pos'][n] = {k: list(c[k]) for k in POS_COLS}
            else:
                for k in POS_COLS:
                    d[k].extend(c[k])
        for key in ('mobs', 'items', 'vitals'):
            out[key].extend(p[key])
    return out


# ---------------------------------------------------------------------------------------------------------------
# normaliser: raw records -> compact viewer records
# ---------------------------------------------------------------------------------------------------------------
class Normalizer:
    """Turns raw server/agent records into compact events (dicts with t (ms), k (kind), a (agent/player)) and
    sampled data. Stateful (last position per player, dropped items, last inventory) for gift arrows; live mode
    uses a fresh one per poll, so the browser fills in gift endpoints it cannot get here."""

    def __init__(self, observers=(), delta_inv=False, previews=False):
        self.previews = previews        # index: cut decision text to PREVIEW_CAP and keep the full text aside
        self.full = {}                  # agent -> [[t, reply, pre_text], ...] for cut decisions
        self.last_pos = {}
        self.pending_pos = None         # newest pos record not yet parsed (raw bytes or dict), see refresh_pos
        self.drops = {}
        self.observers = set(observers)
        self.delta_inv = delta_inv
        self.last_inv = {}
        self.last_action_end = {}
        self.setup = None
        self.stream_start = None
        self.stream_end = None
        self.counts = {}
        self.bad = 0

    # ---- server stream (section 4) ----
    def server(self, r, sink):
        typ = r.get('type')
        t = r.get('t')
        if not isinstance(t, (int, float)) or typ is None:
            self.bad += 1
            return
        t = int(t)
        cnt = self.counts
        cnt[typ] = cnt.get(typ, 0) + 1
        if typ in SAMPLED:
            sink.sampled(t, typ, None, r, self)
            return
        if typ in COUNT_ONLY:
            return
        h = _SERVER.get(typ)
        ev = h(self, r, t) if h else self._generic(r, t, typ)
        if ev is not None:
            sink.event({k: v for k, v in ev.items() if v is not None})

    def refresh_pos(self):
        """Bring last_pos up to date with the newest pos record (parsed lazily: only gifts need it)."""
        p = self.pending_pos
        if p is None:
            return
        self.pending_pos = None
        try:
            rec = json.loads(p) if isinstance(p, (bytes, str)) else p
        except ValueError:
            return
        for name, v in (rec.get('players') or {}).items():
            self.last_pos[name] = v

    def _generic(self, r, t, typ):
        ev = {'t': t, 'k': typ}
        if 'player' in r:
            ev['a'] = _nm(r['player'])
        ev.update({k: v for k, v in _scalars(r).items() if k != 'player'})
        return ev

    def _obs(self, name):
        return name in self.observers

    # ---- agent log (section 6) ----
    def agent(self, r, sink, default_agent=None):
        tw = r.get('t_wall')
        ev_name = r.get('event')
        if not isinstance(tw, (int, float)) or ev_name is None:
            self.bad += 1
            return
        t = int(round(tw * 1000))
        a = r.get('agent') or default_agent
        key = 'agent:' + str(ev_name)
        self.counts[key] = self.counts.get(key, 0) + 1
        if ev_name == 'world_event':
            return
        h = _AGENT.get(ev_name)
        if h is None:
            ev = {'t': t, 'k': ev_name, 'a': a}
            ev.update(_scalars(r))
        else:
            ev = h(self, r, t, a)
        if ev is not None:
            ev = {k: v for k, v in ev.items() if v is not None}
            if ev_name == 'action_end':
                self.last_action_end[a] = ev
            elif ev_name == 'command_result':
                ae = self.last_action_end.pop(a, None)
                if ae is not None and 'out' in ae and ae['out'] == ev.get('res'):
                    del ae['out']           # same text as the command_result that follows it
            sink.event(ev)

    def tile(self, r, sink):
        if r.get('type') not in (None, 'tile') or r.get('rgb') is None:
            return
        self.counts['tile'] = self.counts.get('tile', 0) + 1
        sink.tile({'t': r.get('t'), 'dim': r.get('dim', 'o'), 'cx': r.get('cx'), 'cz': r.get('cz'),
                   'v': r.get('v', 0), 'why': r.get('why'), 'rgb': r.get('rgb'), 'h': r.get('h'),
                   'top': r.get('top'), 'pal': r.get('pal')})


def _pos3(v):
    """[dim,x,y,z,...] (pos sample) -> [x,y,z]."""
    try:
        return [v[1], v[2], v[3]]
    except (TypeError, IndexError):
        return None


def _s_stream_start(n, r, t):
    n.stream_start = {k: r.get(k) for k in ('schema', 'plugin_version', 'run_id', 'seed', 'expect_seed',
                                             'paper_version', 'config_sha256')}
    n.stream_start['t'] = t
    return {'t': t, 'k': 'stream_start', 'run_id': r.get('run_id'), 'schema': r.get('schema')}


def _s_setup(n, r, t):
    n.setup = {k: v for k, v in r.items() if k not in ('tick', 'seq', 'type')}
    b = r.get('border') or {}
    return {'t': t, 'k': 'setup', 'border': b.get('size'), 'center': b.get('center'),
            'difficulty': r.get('difficulty'), 'errors': r.get('errors')}


def _s_stream_end(n, r, t):
    n.stream_end = {'t': t, 'written': r.get('written'), 'dropped': r.get('dropped'), 'errors': r.get('errors')}
    return {'t': t, 'k': 'stream_end', 'written': r.get('written'), 'dropped': r.get('dropped'),
            'errors': r.get('errors')}


def _s_join(n, r, t):
    a = _nm(r.get('player'))
    if r.get('observer'):
        n.observers.add(a)
    ev = {'t': t, 'k': 'join', 'a': a, 'gm': r.get('gamemode'), 'd': r.get('dim'), 'p': r.get('pos')}
    if r.get('observer'):
        ev['obs'] = True
    return ev


def _s_quit(n, r, t):
    a = _nm(r.get('player'))
    ev = {'t': t, 'k': 'quit', 'a': a, 'reason': r.get('reason')}
    if r.get('observer') or n._obs(a):
        ev['obs'] = True
    return ev


def _s_respawn(n, r, t):
    return {'t': t, 'k': 'respawn', 'a': _nm(r.get('player')), 'd': r.get('dim'), 'p': r.get('pos'),
            'cause': r.get('cause')}


def _s_dim_change(n, r, t):
    return {'t': t, 'k': 'dim_change', 'a': _nm(r.get('player')), 'from': r.get('from'), 'to': r.get('to')}


def _s_block_place(n, r, t):
    return {'t': t, 'k': 'block_place', 'a': _nm(r.get('player')), 'd': r.get('dim'), 'b': r.get('block'),
            'mat': r.get('mat'), 'rep': r.get('replaced')}


def _s_block_break(n, r, t):
    return {'t': t, 'k': 'block_break', 'a': _nm(r.get('player')), 'd': r.get('dim'), 'b': r.get('block'),
            'mat': r.get('mat'), 'tool': r.get('tool')}


def _s_explode(n, r, t):
    actor = r.get('actor')
    return {'t': t, 'k': 'explode', 'a': _nm(actor) if _is_player(actor) else None, 'by': _nm(actor),
            'cause': r.get('cause'), 'd': r.get('dim'), 'p': r.get('pos'), 'n': r.get('blocks_count')}


def _s_bucket(n, r, t):
    return {'t': t, 'k': 'bucket', 'a': _nm(r.get('player')), 'act': r.get('action'), 'd': r.get('dim'),
            'b': r.get('block'), 'fluid': r.get('fluid')}


def _s_bed(n, r, t):
    return {'t': t, 'k': 'bed', 'a': _nm(r.get('player')), 'act': r.get('action'), 'ok': r.get('ok'),
            'd': r.get('dim'), 'b': r.get('block')}


def _s_sign(n, r, t):
    return {'t': t, 'k': 'sign', 'a': _nm(r.get('player')), 'd': r.get('dim'), 'b': r.get('block'),
            'lines': r.get('lines')}


def _s_consume(n, r, t):
    return {'t': t, 'k': r.get('type'), 'a': _nm(r.get('player')), 'item': r.get('item')}


def _s_container_close(n, r, t):
    blocks = r.get('blocks') or []
    dur = r.get('dur_ms')
    ev = {'t': t, 'k': 'container', 'a': _nm(r.get('player')), 'inv': r.get('inv_id'), 'kind': r.get('kind'),
          'd': r.get('dim'), 'b': blocks[0] if blocks else None, 'dur': dur,
          't0': t - int(dur) if isinstance(dur, (int, float)) else t,
          'diff': r.get('diff') or {}, 'sdiff': r.get('self_diff') or {}, 'shared': bool(r.get('shared'))}
    if len(blocks) > 1:
        ev['blocks'] = blocks
    return ev


def _s_drop(n, r, t):
    a = _nm(r.get('player'))
    info = (r.get('pos'), r.get('dim'), a)
    if r.get('item_uuid'):
        n.drops[r['item_uuid']] = info
    if r.get('item_eid') is not None:
        n.drops[('e', r['item_eid'])] = info
    return {'t': t, 'k': 'drop', 'a': a, 'item': r.get('item'), 'd': r.get('dim'), 'p': r.get('pos'),
            'eid': r.get('item_eid'), 'uuid': r.get('item_uuid')}


def _s_pickup(n, r, t):
    a = _nm(r.get('player'))
    thrower = r.get('thrower')
    thrower = _nm(thrower) if isinstance(thrower, dict) else thrower
    gift = bool(r.get('gift'))
    ev = {'t': t, 'k': 'pickup', 'a': a, 'item': r.get('item'), 'src': r.get('src'), 'from': thrower}
    if r.get('remaining'):
        ev['rem'] = r.get('remaining')
    if gift:
        n.refresh_pos()
        ev['gift'] = True
        ev['uuid'] = r.get('item_uuid')
        ev['eid'] = r.get('item_eid')
        drop = n.drops.get(r.get('item_uuid')) or n.drops.get(('e', r.get('item_eid')))
        p0 = drop[0] if drop else None
        if p0 is None and thrower in n.last_pos:
            p0 = _pos3(n.last_pos[thrower])
        lp = n.last_pos.get(a)
        ev['p0'] = p0
        ev['p1'] = _pos3(lp) if lp else None
        ev['d'] = (lp[0] if lp else None) or (drop[1] if drop else None)
    return ev


def _s_damage(n, r, t):
    victim, attacker = r.get('victim'), r.get('attacker')
    prim = _nm(victim) if _is_player(victim) else (_nm(attacker) if _is_player(attacker) else None)
    return {'t': t, 'k': 'damage', 'a': prim, 'v': _nm(victim), 'vp': _is_player(victim), 'at': _nm(attacker),
            'proj': r.get('projectile'), 'cause': r.get('cause'), 'amt': r.get('amount'),
            'hp0': r.get('hp_before'), 'hp': r.get('hp_after_est'), 'd': r.get('dim'), 'p': r.get('pos')}


def _s_death(n, r, t):
    return {'t': t, 'k': 'death', 'a': _nm(r.get('player')), 'killer': _nm(r.get('killer')),
            'cause': r.get('cause'), 'msg': r.get('msg'), 'd': r.get('dim'), 'p': r.get('pos'),
            'drops': r.get('drops'), 'keep': r.get('keep_inventory')}


def _s_mob_death(n, r, t):
    killer = r.get('killer')
    return {'t': t, 'k': 'mob_death', 'a': _nm(killer) if killer is not None else None, 'ent': _nm(r.get('entity')),
            'cause': r.get('cause'), 'd': r.get('dim'), 'p': r.get('pos'), 'drops': r.get('drops')}


def _s_chat(n, r, t):
    a = _nm(r.get('player'))
    ev = {'t': t, 'k': 'chat', 'a': a, 'text': r.get('text')}
    if r.get('observer') or n._obs(a):
        ev['obs'] = True
    return ev


def _s_whisper(n, r, t):
    a = r.get('from')
    a = _nm(a) if isinstance(a, dict) else a
    to = r.get('to')
    if isinstance(to, (str, dict)):
        to = [to]
    to = [_nm(x) if isinstance(x, dict) else x for x in (to or [])]
    ev = {'t': t, 'k': 'whisper', 'a': a, 'to': to, 'text': r.get('text'), 'cmd': r.get('cmd'),
          'ok': r.get('delivered')}
    if n._obs(a) or any(n._obs(x) for x in to):
        ev['obs'] = True
    return ev


def _s_command(n, r, t):
    a = _nm(r.get('player'))
    ev = {'t': t, 'k': 'command', 'a': a, 'line': _cap(r.get('line'), 1000)}
    if n._obs(a):
        ev['obs'] = True
    return ev


def _s_craft(n, r, t):
    return {'t': t, 'k': 'craft', 'a': _nm(r.get('player')), 'item': r.get('item'), 'times': r.get('times'),
            'station': r.get('station'), 'recipe': r.get('recipe')}


def _s_smelt(n, r, t):
    return {'t': t, 'k': 'smelt', 'd': r.get('dim'), 'b': r.get('block'), 'src': r.get('source'),
            'res': r.get('result')}


def _s_furnace_take(n, r, t):
    return {'t': t, 'k': 'furnace_take', 'a': _nm(r.get('player')), 'd': r.get('dim'), 'b': r.get('block'),
            'item': r.get('item')}


def _s_mark(n, r, t):
    return {'t': t, 'k': 'mark', 'label': r.get('label'), 'data': r.get('data')}


def _s_world_state(n, r, t):
    return {'t': t, 'k': 'world_state', 'tod': r.get('time_of_day'), 'weather': r.get('weather'),
            'border': r.get('border_size'), 'online': r.get('online')}


def _s_stats(n, r, t):
    return {'t': t, 'k': 'stats', 'tps': r.get('tps'), 'mspt': r.get('mspt'), 'dropped': r.get('dropped'),
            'written': r.get('written'), 'qhwm': r.get('queue_hwm')}


_SERVER = {
    'stream_start': _s_stream_start, 'setup_applied': _s_setup, 'stream_end': _s_stream_end,
    'join': _s_join, 'quit': _s_quit, 'respawn': _s_respawn, 'dim_change': _s_dim_change,
    'block_place': _s_block_place, 'block_break': _s_block_break, 'explode': _s_explode, 'bucket': _s_bucket,
    'bed': _s_bed, 'sign': _s_sign, 'consume': _s_consume, 'tool_break': _s_consume,
    'container_close': _s_container_close, 'drop': _s_drop, 'pickup': _s_pickup, 'damage': _s_damage,
    'death': _s_death, 'mob_death': _s_mob_death, 'chat': _s_chat, 'whisper': _s_whisper, 'command': _s_command,
    'craft': _s_craft, 'smelt': _s_smelt, 'furnace_take': _s_furnace_take, 'mark': _s_mark,
    'world_state': _s_world_state, 'stats': _s_stats,
}


def _a_decision(n, r, t, a):
    """`pre` is pre_text; `reply` is the reply after the pre_text prefix (the whole reply if it does not start
    with pre_text, then `rw` is set). With previews on, both are cut to PREVIEW_CAP and `rt` is set."""
    reply, pre = r.get('reply'), r.get('pre_text')
    reply = _cap(reply, TEXT_CAP) if reply is not None else None
    pre = pre if isinstance(pre, str) and pre.strip() else None
    rest, whole = reply, True
    if pre and isinstance(reply, str) and reply.startswith(pre):
        rest, whole = reply[len(pre):].lstrip(), False   # agents log pre_text trimmed, so a space may lead the rest
    ev = {'t': t, 'k': 'decision', 'a': a, 'cmd': r.get('command'), 'args': r.get('args'),
          'src': r.get('source'), 'act': r.get('is_action')}
    if n.previews and ((pre and len(pre) > PREVIEW_CAP) or (isinstance(rest, str) and len(rest) > PREVIEW_CAP)):
        n.full.setdefault(a, []).append([t, reply, r.get('pre_text')])
        ev['rt'] = True
        pre = _cap(pre, PREVIEW_CAP)
        rest = _cap(rest, PREVIEW_CAP)
    ev['pre'] = pre
    ev['reply'] = rest
    if pre and whole:
        ev['rw'] = True
    if r.get('empty'):
        ev['empty'] = True
    if r.get('parse_error'):
        ev['pe'] = r.get('parse_error')
    if r.get('command_exists') is False:
        ev['nx'] = True
    return ev


def _a_message_sent(n, r, t, a):
    return {'t': t, 'k': 'message_sent', 'a': a, 'to': r.get('to'), 'ch': r.get('channel'), 'text': r.get('text'),
            'trunc': r.get('truncated')}


def _a_chat_in(n, r, t, a):
    return {'t': t, 'k': 'chat_in', 'a': a, 'from': r.get('from'), 'ch': r.get('channel'), 'text': r.get('text'),
            'fa': r.get('from_agent')}


def _a_state(n, r, t, a):
    ev = {'t': t, 'k': 'state', 'a': a, 'p': r.get('pos'), 'd': r.get('dim'), 'hp': r.get('health'),
          'food': r.get('food'), 'sat': r.get('sat'), 'act': r.get('action')}
    inv = r.get('inv')
    if not n.delta_inv or n.last_inv.get(a) != inv:
        ev['inv'] = inv
        n.last_inv[a] = inv
    return ev


def _a_death(n, r, t, a):
    return {'t': t, 'k': 'agent_death', 'a': a, 'p': r.get('pos'), 'd': r.get('dim'), 'msg': r.get('msg')}


def _a_respawn(n, r, t, a):
    return {'t': t, 'k': 'agent_respawn', 'a': a, 'p': r.get('pos'), 'd': r.get('dim')}


def _a_llm(n, r, t, a):
    ev = {'t': t, 'k': 'llm', 'a': a, 'lat': r.get('latency_s'), 'ok': r.get('ok'), 'pt': r.get('prompt_tokens'),
          'ct': r.get('completion_tokens'), 'purpose': r.get('purpose')}
    if r.get('cache_read_input_tokens') is not None:
        ev['cr'] = r.get('cache_read_input_tokens')
    if r.get('error'):
        ev['err'] = _cap(r.get('error'), 300)
    return ev


def _a_command_result(n, r, t, a):
    ev = {'t': t, 'k': 'command_result', 'a': a, 'cmd': r.get('command'), 'res': _cap(r.get('result'), RESULT_CAP)}
    if r.get('data') is not None:
        ev['data'] = r.get('data')
    return ev


def _a_action_start(n, r, t, a):
    return {'t': t, 'k': 'action_start', 'a': a, 'label': r.get('label'), 'src': r.get('source')}


def _a_action_end(n, r, t, a):
    return {'t': t, 'k': 'action_end', 'a': a, 'label': r.get('label'), 'ok': r.get('success'),
            'int': r.get('interrupted'), 'to': r.get('timedout'), 'dur': r.get('duration_s'),
            'out': _cap(r.get('output'), RESULT_CAP)}


_AGENT = {
    'decision': _a_decision, 'message_sent': _a_message_sent, 'chat_in': _a_chat_in, 'state': _a_state,
    'death': _a_death, 'respawn': _a_respawn, 'llm_call': _a_llm, 'command_result': _a_command_result,
    'action_start': _a_action_start, 'action_end': _a_action_end,
}


# ---------------------------------------------------------------------------------------------------------------
# sinks
# ---------------------------------------------------------------------------------------------------------------
class _IndexSink:
    """Collects events and tiles; files sampled records (raw lines) into one window file per minute, written as soon
    as the stream has moved two minutes past it; keeps a 1 Hz track per player."""

    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.events = []
        self.open = {}          # minute key -> [raw lines]
        self.flushed = {}       # minute key -> (raw bytes, gz bytes)
        self.late = {}
        self.tracks = {}        # name -> [buckets, x10, y10, z10, dims]
        self.track_bucket = None
        self.tiles = {}         # (dim,cx,cz) -> [tile dicts]
        self.t_min = None
        self.t_max = None

    def _flush(self, k):
        lines = self.open.pop(k)
        raw = b'\n'.join(lines) + b'\n'
        gz = gzip.compress(raw, compresslevel=1, mtime=0)
        _atomic_write(self.cache_dir / f'win_{k}.jsonl.gz', gz)
        self.flushed[k] = (len(raw), len(gz))

    def _seen(self, t):
        if self.t_min is None or t < self.t_min:
            self.t_min = t
        if self.t_max is None or t > self.t_max:
            self.t_max = t

    def sampled(self, t, typ, raw, rec, norm):
        """A pos / mobs / items / vitals record: raw line bytes (fast path) or the parsed dict."""
        if self.t_min is None or t < self.t_min:
            self.t_min = t
        if self.t_max is None or t > self.t_max:
            self.t_max = t
        if raw is None:
            raw = dumps(rec)
        k = t // WIN_MS
        lst = self.open.get(k)
        if lst is None:
            if k in self.flushed:
                lst = self.late.setdefault(k, [])
            else:
                lst = self.open[k] = []
                for old in [kk for kk in self.open if kk < k - 1]:
                    self._flush(old)
        lst.append(raw)
        if typ != 'pos':
            return
        b = t // TRACK_MS
        if b == self.track_bucket:              # positions are parsed once per second (tracks + last_pos)
            norm.pending_pos = rec if rec is not None else raw
            return
        self.track_bucket = b
        norm.pending_pos = None
        if rec is None:
            try:
                rec = json.loads(raw)
            except ValueError:
                return
        players = rec.get('players') or {}
        tracks, lp = self.tracks, norm.last_pos
        for name, v in players.items():
            lp[name] = v
            tr = tracks.get(name)
            if tr is None:
                tr = tracks[name] = ([], [], [], [], [])
            elif tr[0][-1] >= b:
                continue
            try:
                x, y, z = round(v[1] * 10), round(v[2] * 10), round(v[3] * 10)
            except (TypeError, IndexError):
                continue
            tr[0].append(b)
            tr[1].append(x)
            tr[2].append(y)
            tr[3].append(z)
            tr[4].append(v[0])

    def event(self, ev):
        self._seen(ev['t'])
        self.events.append(ev)

    def tile(self, tl):
        self.tiles.setdefault((tl['dim'], tl['cx'], tl['cz']), []).append(tl)

    def finish(self):
        for k in sorted(self.open):
            self._flush(k)
        for k, lines in self.late.items():       # records older than an already written minute: rewrite it
            path = self.cache_dir / f'win_{k}.jsonl.gz'
            with open(path, 'rb') as fh:
                old = gzip.decompress(fh.read()).rstrip(b'\n').split(b'\n')
            self.open[k] = old + lines
            self._flush(k)


class _LiveSink:
    def __init__(self):
        self.events = []
        self.win = WinAcc()
        self.tiles = []

    def sampled(self, t, typ, raw, rec, norm):
        if rec is None:
            rec = json.loads(raw)
        if typ == 'pos':
            for name, v in (rec.get('players') or {}).items():
                norm.last_pos[name] = v
        self.win.add_rec(rec)

    def event(self, ev):
        self.events.append(ev)

    def tile(self, tl):
        self.tiles.append(tl)

    def result(self):
        self.win.sort()
        self.events.sort(key=itemgetter('t'))
        return {'events': self.events, 'win': self.win.to_obj(), 'tiles': self.tiles}


# ---------------------------------------------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------------------------------------------
def _encode_tracks(tracks):
    if not tracks:
        return {'t0': None, 'unit_t': TRACK_MS, 'unit_xyz': 0.1, 'players': {}}
    b0 = min(tr[0][0] for tr in tracks.values() if tr[0])
    players = {}
    for name, (bs, xs, ys, zs, ds) in tracks.items():
        if not bs:
            continue
        def delta(seq, base=0):
            out, prev = [], base
            for v in seq:
                out.append(v - prev)
                prev = v
            return out
        dims, last = [], None
        for i, d in enumerate(ds):
            if d != last:
                dims.append([i, d])
                last = d
        players[name] = {'n': len(bs), 't': delta(bs, b0), 'x': delta(xs), 'y': delta(ys), 'z': delta(zs),
                         'dims': dims}
    return {'t0': b0 * TRACK_MS, 'unit_t': TRACK_MS, 'unit_xyz': 0.1, 'players': players}


def _pct(vals, q):
    if not vals:
        return None
    vals = sorted(vals)
    i = min(len(vals) - 1, max(0, int(round(q * (len(vals) - 1)))))
    return round(vals[i], 3)


def _summarise(events, norm, sink, src, run_dir, offsets, agent_files):
    counts = {}
    per = {}

    def pa(a):
        d = per.get(a)
        if d is None:
            d = per[a] = {'decisions': 0, 'non_empty': 0, 'llm_calls': 0, 'llm_lat': [], 'deaths': 0,
                          'messages': 0, 'world_events': 0, 'first_t': None, 'last_t': None}
        return d

    for e in events:
        k = e['k']
        counts[k] = counts.get(k, 0) + 1
        a = e.get('a')
        if k == 'decision':
            d = pa(a)
            d['decisions'] += 1
            if not e.get('empty'):
                d['non_empty'] += 1
        elif k == 'llm':
            d = pa(a)
            d['llm_calls'] += 1
            if isinstance(e.get('lat'), (int, float)):
                d['llm_lat'].append(e['lat'])
        elif k == 'death':
            pa(a)['deaths'] += 1
        elif k == 'message_sent':
            pa(a)['messages'] += 1
        if k in ('decision', 'llm', 'state', 'agent_start') and a is not None:
            d = pa(a)
            if d['first_t'] is None:
                d['first_t'] = e['t']
            d['last_t'] = e['t']
    gifts = sum(1 for e in events if e['k'] == 'pickup' and e.get('gift'))
    for a, d in per.items():
        lat = d.pop('llm_lat')
        d['llm_lat_mean'] = round(sum(lat) / len(lat), 3) if lat else None
        d['llm_lat_p50'] = _pct(lat, 0.5)
        d['llm_lat_p90'] = _pct(lat, 0.9)
    for a, n in agent_files.items():
        pa(a)['world_events'] = n
    observers = sorted(x for x in norm.observers if x)
    players = sorted(sink.tracks)
    agents = sorted(set(src['agents']) | set(players))
    setup = norm.setup or {}
    border = setup.get('border') or {}
    spawn = setup.get('spawn') or {}
    tile_bbox = {}
    for (dim, cx, cz) in sink.tiles:
        if not isinstance(cx, int) or not isinstance(cz, int):
            continue
        b = tile_bbox.get(dim)
        if b is None:
            tile_bbox[dim] = [cx, cz, cx, cz]
        else:
            b[0], b[1], b[2], b[3] = min(b[0], cx), min(b[1], cz), max(b[2], cx), max(b[3], cz)
    tile_bbox = {d: [b[0] * 16, b[1] * 16, (b[2] + 1) * 16, (b[3] + 1) * 16] for d, b in tile_bbox.items()}
    t_start, t_end = sink.t_min, sink.t_max
    return {
        't_start': t_start, 't_end': t_end,
        'duration_s': round((t_end - t_start) / 1000, 3) if t_start is not None else None,
        'agents': agents, 'players': players, 'observers': observers,
        'counts': dict(sorted(counts.items())), 'gifts': gifts,
        'raw_counts': dict(sorted(norm.counts.items())), 'bad_lines': norm.bad,
        'per_agent': per,
        'border': {'size': border.get('size'), 'center': border.get('center')} if border else None,
        'world_spawn': spawn.get('world_spawn'), 'slots': spawn.get('slots'),
        'setup': setup or None, 'stream_start': norm.stream_start, 'stream_end': norm.stream_end,
        'win_ms': WIN_MS, 'chunks': sorted(sink.flushed),
        'tiles': {'chunks': len(sink.tiles), 'versions': sum(len(v) for v in sink.tiles.values()),
                  'bbox': tile_bbox},
        'cursor': offsets,
    }


def build_index(run_dir, cache_dir: Path, sig=None, src=None, log=None) -> dict:
    run_dir = Path(run_dir)
    src = src or source_files(run_dir)
    sig = sig if sig is not None else signature(run_dir, src)
    cache_dir.mkdir(parents=True, exist_ok=True)
    t_build = time.time()
    norm = Normalizer(delta_inv=True, previews=True)
    meta = read_json(run_dir / 'run_meta.json') or {}
    for name in ((meta.get('recorder') or {}).get('config') or {}).get('observers', {}).get('names', []) or []:
        norm.observers.add(name)
    sink = _IndexSink(cache_dir)
    offsets = {}
    lines = 0
    now = time.time()

    def reader(p):
        rel = p.relative_to(run_dir).as_posix()
        size = sig.get(rel, [None])[0]
        stale = (now - p.stat().st_mtime) > STALE_TAIL_S
        return rel, LineReader(p, limit=size, accept_tail=stale)

    loads = json.loads
    # server stream first: it fills last positions for gift arrows; agent logs only add events
    if src['events'] is not None:
        rel, rd = reader(src['events'])
        server, fast, sampled, counts = norm.server, SAMPLED_RE.match, sink.sampled, norm.counts
        for ln in rd:
            lines += 1
            m = fast(ln)
            if m is not None:
                typ = m.group(2).decode()
                counts[typ] = counts.get(typ, 0) + 1
                sampled(int(m.group(1)), typ, ln, None, norm)
                continue
            try:
                r = loads(ln)
            except ValueError:
                norm.bad += 1
                continue
            server(r, sink)
        if rd.end is not None:
            offsets[rel] = rd.end
    if src['tiles'] is not None:
        rel, rd = reader(src['tiles'])
        for ln in rd:
            lines += 1
            try:
                norm.tile(loads(ln), sink)
            except ValueError:
                norm.bad += 1
        if rd.end is not None:
            offsets[rel] = rd.end
    world_events = {}
    we_re = WORLD_EVENT_RE
    for name, p in src['agents'].items():
        rel, rd = reader(p)
        n_we = 0
        agent = norm.agent
        for ln in rd:
            lines += 1
            if b'world_event' in ln and we_re.search(ln):     # fast path: perceived events are only counted
                n_we += 1
                continue
            try:
                r = loads(ln)
            except ValueError:
                norm.bad += 1
                continue
            agent(r, sink, name)
        world_events[name] = n_we
        norm.counts['agent:world_event'] = norm.counts.get('agent:world_event', 0) + n_we
        if rd.end is not None:
            offsets[rel] = rd.end
    sink.finish()
    events = sink.events
    events.sort(key=itemgetter('t'))           # stable: server order is kept for equal times
    t_parse = time.time() - t_build

    sizes = {}
    sizes['events'] = write_gz_json(cache_dir / 'events.json.gz', events, level=6)
    sizes['tracks'] = write_gz_json(cache_dir / 'tracks.json.gz', _encode_tracks(sink.tracks), level=6)
    latest, versions, hist, detail = [], [], {}, {}
    for key in sorted(sink.tiles, key=lambda k: (str(k[0]), k[1] if isinstance(k[1], int) else 0,
                                                 k[2] if isinstance(k[2], int) else 0)):
        vs = sink.tiles[key]
        vs.sort(key=lambda tl: (tl.get('v') or 0, tl.get('t') or 0))
        last = vs[-1]
        latest.append({k: last.get(k) for k in ('dim', 'cx', 'cz', 'v', 't', 'why', 'rgb')})
        detail['%s|%s|%s' % key] = {k: last.get(k) for k in ('dim', 'cx', 'cz', 'v', 't', 'h', 'top', 'pal')}
        for tl in vs:
            versions.append([tl.get('t'), tl['dim'], tl['cx'], tl['cz'], tl.get('v'), tl.get('why')])
        hist['%s|%s|%s' % key] = [[tl.get('t'), tl.get('v'), tl['rgb']] for tl in vs]
    versions.sort(key=lambda v: v[0] or 0)
    sizes['tiles'] = write_gz_json(cache_dir / 'tiles.json.gz', {'tiles': latest, 'versions': versions}, level=6)
    sizes['tiles_hist'] = write_gz_json(cache_dir / 'tiles_hist.json.gz', hist, level=1)
    sizes['tiles_detail'] = write_gz_json(cache_dir / 'tiles_detail.json.gz', detail, level=1)
    sizes['decisions'] = write_gz_json(cache_dir / 'decisions.json.gz', norm.full, level=1)
    sizes['windows'] = [sum(v[0] for v in sink.flushed.values()), sum(v[1] for v in sink.flushed.values())]

    summary = _summarise(events, norm, sink, src, run_dir, offsets, world_events)
    summary['build'] = {'seconds': round(time.time() - t_build, 3), 'parse_seconds': round(t_parse, 3),
                        'lines': lines, 'built_at': time.time(), 'sizes': sizes,
                        'source_bytes': sum(v[0] for v in sig.values())}
    manifest = {'version': INDEX_VERSION, 'run_dir': str(run_dir), 'signature': sig, 'summary': summary}
    _atomic_write(cache_dir / 'manifest.json', json.dumps(manifest, indent=1).encode())
    if log:
        log(f'indexed {run_dir.name}: {lines} lines, {summary["build"]["source_bytes"] / 1e6:.1f} MB '
            f'in {summary["build"]["seconds"]:.2f} s')
    return manifest


# ---------------------------------------------------------------------------------------------------------------
# loaded index
# ---------------------------------------------------------------------------------------------------------------
def default_cache_dir(run_dir: Path, cache_root=None) -> Path:
    run_dir = Path(run_dir).resolve()
    if cache_root:
        return Path(cache_root) / (safe_id(run_dir.name) + '_' + hashlib.sha1(str(run_dir).encode()).hexdigest()[:10])
    cd = run_dir / 'viewer_cache'
    try:
        cd.mkdir(exist_ok=True)
        if os.access(cd, os.W_OK):
            return cd
    except OSError:
        pass
    # read-only run folder: keep the cache next to the viewer
    return VIEWER_DIR / '.cache' / (safe_id(run_dir.name) + '_' + hashlib.sha1(str(run_dir).encode()).hexdigest()[:10])


class RunIndex:
    def __init__(self, run_dir: Path, cache_dir: Path, manifest: dict, rebuilt: bool):
        self.run_dir, self.cache_dir, self.manifest, self.rebuilt = run_dir, cache_dir, manifest, rebuilt
        self.summary = manifest['summary']
        self._blobs = {}
        self._wins = OrderedDict()
        self._hist = None
        self._detail = None
        self._full = None
        self._lock = threading.Lock()

    def decision(self, agent, t):
        """Full reply and pre_text of one decision (by agent and t in ms), or None."""
        if self._full is None:
            p = self.cache_dir / 'decisions.json.gz'
            self._full = read_gz_json(p) if p.is_file() else {}
        for row in self._full.get(agent) or []:
            if row[0] == t:
                return {'a': agent, 't': t, 'reply': row[1], 'pre_text': row[2]}
        return None

    def blob(self, name) -> bytes:
        """Gzipped JSON bytes of events / tracks / tiles."""
        b = self._blobs.get(name)
        if b is None:
            with open(self.cache_dir / f'{name}.json.gz', 'rb') as fh:
                b = self._blobs[name] = fh.read()
        return b

    def _win(self, k):
        with self._lock:
            w = self._wins.get(k)
            if w is not None:
                self._wins.move_to_end(k)
                return w
        acc = WinAcc()
        with open(self.cache_dir / f'win_{k}.jsonl.gz', 'rb') as fh:
            for ln in gzip.decompress(fh.read()).split(b'\n'):
                if ln:
                    try:
                        acc.add_rec(json.loads(ln))
                    except ValueError:
                        continue
        acc.sort()
        w = acc.to_obj()
        with self._lock:
            self._wins[k] = w
            while len(self._wins) > 32:
                self._wins.popitem(last=False)
        return w

    def window(self, frm: int, to: int) -> dict:
        chunks = set(self.summary.get('chunks') or [])
        parts = []
        for k in range(frm // WIN_MS, (to - 1) // WIN_MS + 1):
            if k in chunks:
                parts.append(slice_window(self._win(k), frm, to))
        out = merge_windows(parts)
        out['from'], out['to'] = frm, to
        return out

    def tile_detail(self, dim, cx, cz):
        """Heights (`h`), top-block indices (`top`) and palette of the latest version of one chunk, or None."""
        if self._detail is None:
            p = self.cache_dir / 'tiles_detail.json.gz'
            self._detail = read_gz_json(p) if p.is_file() else {}
        return self._detail.get(f'{dim}|{cx}|{cz}')

    def tiles_at(self, at: int) -> dict:
        if self._hist is None:
            self._hist = read_gz_json(self.cache_dir / 'tiles_hist.json.gz')
        tiles = []
        for key, vs in self._hist.items():
            best = None
            for t, v, rgb in vs:
                if (t or 0) <= at and (best is None or (v or 0) >= (best[1] or 0)):
                    best = (t, v, rgb)
            if best:
                dim, cx, cz = key.split('|')
                tiles.append({'dim': dim, 'cx': int(cx), 'cz': int(cz), 't': best[0], 'v': best[1], 'rgb': best[2]})
        return {'at': at, 'tiles': tiles}


def open_index(run_dir, cache_root=None, force=False, log=None) -> RunIndex:
    """Load the cached index, rebuilding it if any source file's size/mtime changed."""
    run_dir = Path(run_dir).resolve()
    cd = default_cache_dir(run_dir, cache_root)
    src = source_files(run_dir)
    sig = signature(run_dir, src)
    man = read_json(cd / 'manifest.json')
    if (not force and man and man.get('version') == INDEX_VERSION and man.get('signature') == sig
            and (cd / 'events.json.gz').is_file()):
        return RunIndex(run_dir, cd, man, rebuilt=False)
    man = build_index(run_dir, cd, sig=sig, src=src, log=log)
    return RunIndex(run_dir, cd, man, rebuilt=True)


def index_is_fresh(run_dir, cache_root=None) -> bool:
    run_dir = Path(run_dir).resolve()
    man = read_json(default_cache_dir(run_dir, cache_root) / 'manifest.json')
    return bool(man and man.get('version') == INDEX_VERSION and man.get('signature') == signature(run_dir))


# ---------------------------------------------------------------------------------------------------------------
# run listing
# ---------------------------------------------------------------------------------------------------------------
def _first_t(path: Path):
    try:
        fh = gzip.open(path, 'rb') if path.name.endswith('.gz') else open(path, 'rb')
        with fh:
            for _ in range(5):
                ln = fh.readline()
                if not ln:
                    return None
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                t = r.get('t') if 't' in r else (r.get('t_wall') or 0) * 1000
                if isinstance(t, (int, float)):
                    return t
    except (OSError, EOFError):
        return None
    return None


def run_info(rid, run_dir: Path) -> dict:
    meta = read_json(run_dir / 'run_meta.json') or {}
    src = source_files(run_dir)
    world = meta.get('world') or {}
    camp = meta.get('campaign') or {}
    wid, _, cond = run_dir.name.partition('__')
    files = _all_sources(run_dir, src)
    mtimes = [p.stat().st_mtime for p in files if p.exists()]
    newest = max(mtimes) if mtimes else None
    tail = tail_files(run_dir)
    live = bool(tail) and newest is not None and (time.time() - newest) < 90 and not meta.get('t_stop_begin')
    dur = None
    if isinstance(meta.get('t_measure_start'), (int, float)) and isinstance(meta.get('t_measure_end'), (int, float)):
        dur = meta['t_measure_end'] - meta['t_measure_start']
    elif src['events'] is not None and newest is not None:
        t0 = _first_t(src['events'])
        if t0:
            dur = max(0.0, newest - t0 / 1000)
    status = meta.get('status') or ('live' if live else 'unknown')
    return {
        'id': rid, 'name': run_dir.name, 'path': str(run_dir),
        'world': world.get('world_id') or wid, 'condition': camp.get('condition') or (cond or None),
        'seed': str(world['seed']) if world.get('seed') is not None else None,   # 64-bit: a JS number would round it
        'status': status, 'live': live,
        'agents': sorted(src['agents']) or None, 'k': meta.get('k'), 'model': meta.get('model'),
        'duration_s': round(dur, 1) if dur is not None else None,
        'has_events': src['events'] is not None, 'gz': bool(src['events'] and src['events'].name.endswith('.gz')),
        'mtime': newest,
    }


# ---------------------------------------------------------------------------------------------------------------
# live tailing
# ---------------------------------------------------------------------------------------------------------------
def read_new_lines(path: Path, off: int, max_bytes=LIVE_MAX_BYTES):
    """Complete lines appended after byte `off` (at most ~max_bytes, but always at least one line if a complete one
    exists). Returns (lines, new_offset, size, reset)."""
    size = path.stat().st_size
    reset = False
    if off > size:          # file was truncated or replaced: start again
        off, reset = 0, True
    if off >= size:
        return [], off, size, reset
    with open(path, 'rb') as fh:
        fh.seek(off)
        data = fh.read(min(max_bytes, size - off))
        cut = data.rfind(b'\n')
        while cut < 0 and off + len(data) < size:     # a single line longer than max_bytes
            more = fh.read(min(max_bytes, size - off - len(data)))
            if not more:
                break
            i = more.find(b'\n')
            cut = len(data) + i if i >= 0 else -1
            data += more
    if cut < 0:
        return [], off, size, reset
    lines = [ln for ln in data[:cut].split(b'\n') if ln and not ln.isspace()]
    return lines, off + cut + 1, size, reset


def live_read(run_dir, cursor: dict, max_bytes=LIVE_MAX_BYTES, norm=False, include_lines=True, observers=()):
    run_dir = Path(run_dir)
    files = tail_files(run_dir)
    out_files, new_cursor = {}, {}
    nz = Normalizer(observers=observers) if norm else None
    sink = _LiveSink() if norm else None
    more = False
    for rel, p in files.items():
        try:
            off = int(cursor.get(rel, 0) or 0)
        except (TypeError, ValueError):
            off = 0
        try:
            lines, new_off, size, reset = read_new_lines(p, max(0, off), max_bytes)
        except OSError:
            continue
        new_cursor[rel] = new_off
        info = {'from': 0 if reset else off, 'to': new_off, 'size': size, 'n': len(lines),
                'more': new_off < size and bool(lines)}
        if reset:
            info['reset'] = True
        more = more or info['more']
        if include_lines:
            info['lines'] = [ln.decode('utf-8', 'replace') for ln in lines]
        if nz is not None and lines:
            if rel == 'recorder/events.jsonl':
                fn = lambda r: nz.server(r, sink)
            elif rel == 'recorder/map_tiles.jsonl':
                fn = lambda r: nz.tile(r, sink)
            else:
                default = rel.split('/')[-1].split('.')[0]
                fn = lambda r, d=default: nz.agent(r, sink, d)
            for ln in lines:
                try:
                    fn(json.loads(ln))
                except ValueError:
                    pass
        out_files[rel] = info
    for rel in cursor:
        if rel not in files:
            out_files[rel] = {'gone': True}
    res = {'cursor': new_cursor, 'files': out_files, 'more': more, 'now': int(time.time() * 1000)}
    if sink is not None:
        res['norm'] = sink.result()
    return res


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('run_dir')
    ap.add_argument('--force', action='store_true', help='rebuild even if the cache is fresh')
    ap.add_argument('--cache-root', default=None)
    a = ap.parse_args(argv)
    t = time.time()
    idx = open_index(a.run_dir, cache_root=a.cache_root, force=a.force, log=print)
    s = dict(idx.summary)
    s.pop('setup', None)
    print(json.dumps(s, indent=1, default=str)[:4000])
    print(f'{"rebuilt" if idx.rebuilt else "cache hit"} in {time.time() - t:.2f} s -> {idx.cache_dir}')


if __name__ == '__main__':
    sys.exit(main())
