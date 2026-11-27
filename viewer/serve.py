#!/usr/bin/env python3
"""Local replay and live viewer for recorded Minecraft multi-agent runs (recorder/INTERFACES.md section 9).

    python3 viewer/serve.py --root <campaign_out | run_dir> [--port 8765]
    open http://127.0.0.1:8765

Binds 127.0.0.1 only. Standard library only; the UI is static HTML/CSS/JS in viewer/static/ (no CDN, works offline).

API (all JSON; gzip when the client accepts it; times are epoch ms on the host clock):
    /api/runs                              runs under --root: world, condition, seed, status, agents, duration
    /api/run/<id>/meta                     run_meta.json + index summary (builds/refreshes viewer_cache/ if stale)
    /api/run/<id>/tracks                   1 Hz positions per player, columnar, delta-coded
    /api/run/<id>/window?from=&to=         4 Hz positions, mobs, items, vitals for from <= t < to (max 15 min)
    /api/run/<id>/events                   all discrete events (server stream + agent logs), sorted by t
    /api/run/<id>/decision?a=&t=           full reply / pre_text of one decision (the event list has previews)
    /api/run/<id>/tiles[?at=<t>]           latest tile (rgb) per chunk + version list, or the map as it was at t
    /api/run/<id>/tile?dim=&cx=&cz=        heights, top-block indices and palette of one chunk (hover readout)
    /api/run/<id>/live?cursor=<json>[&norm=1][&lines=0]
                                           new complete lines since the byte-offset cursor {relpath: offset}
"""
from __future__ import annotations

import argparse
import gzip
import json
import mimetypes
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recindex  # noqa: E402

STATIC = Path(__file__).resolve().parent / 'static'
MAX_WINDOW_MS = 15 * 60_000
ROUTE = re.compile(r'^/api/run/([^/]+)/(meta|tracks|window|events|decision|tiles|tile|live)$')


class HttpError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


class App:
    """Run registry + loaded indexes (one build at a time per run)."""

    def __init__(self, root, cache_root=None, log=print):
        self.root = Path(root).resolve()
        self.cache_root = cache_root
        self.log = log
        self.runs = {}
        self.indexes = {}
        self.locks = {}
        self.lock = threading.Lock()
        self.refresh_runs()

    def refresh_runs(self):
        runs = recindex.find_runs(self.root)
        with self.lock:
            self.runs = runs
        return runs

    def run_dir(self, rid) -> Path:
        p = self.runs.get(rid)
        if p is None:
            p = self.refresh_runs().get(rid)
        if p is None:
            raise HttpError(404, f'unknown run {rid!r}')
        return p

    def index(self, rid, check=False) -> recindex.RunIndex:
        """The loaded index; with check=True (on /meta) rebuild it if any source changed since it was built."""
        return self.open(rid, check)[0]

    def open(self, rid, check=True):
        """(index, rebuilt_by_this_call)."""
        run_dir = self.run_dir(rid)
        with self.lock:
            lk = self.locks.setdefault(rid, threading.Lock())
            idx = self.indexes.get(rid)
        if idx is not None and not check:
            return idx, False
        with lk:
            idx = self.indexes.get(rid)
            if idx is not None and not check:
                return idx, False
            if idx is not None and recindex.signature(run_dir) == idx.manifest.get('signature'):
                return idx, False
            idx = recindex.open_index(run_dir, cache_root=self.cache_root, log=self.log)
            with self.lock:
                self.indexes[rid] = idx
            return idx, idx.rebuilt


def _int(qs, name, default=None):
    v = qs.get(name, [None])[0]
    if v is None or v == '':
        if default is None:
            raise HttpError(400, f'missing ?{name}=')
        return default
    try:
        return int(float(v))
    except ValueError:
        raise HttpError(400, f'bad ?{name}={v!r}')


class Handler(BaseHTTPRequestHandler):
    server_version = 'mcrec-viewer/1'
    app: App = None          # set on the subclass made by make_server
    quiet = True

    def log_message(self, fmt, *args):
        if not self.quiet:
            sys.stderr.write('%s %s\n' % (self.address_string(), fmt % args))

    # ---- responses ----
    def _send(self, code, body=None, ctype='application/json', gz=None, cache='no-store'):
        """body: raw bytes; gz: gzipped bytes of the same content. Either may be given."""
        accept_gz = 'gzip' in (self.headers.get('Accept-Encoding') or '')
        enc = None
        if accept_gz:
            if gz is None and body is not None and len(body) > 1024:
                gz = gzip.compress(body, compresslevel=5)
            if gz is not None:
                payload, enc = gz, 'gzip'
            else:
                payload = body
        else:
            payload = body if body is not None else gzip.decompress(gz)
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', cache)
        if enc:
            self.send_header('Content-Encoding', enc)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def _json(self, obj, code=200):
        self._send(code, recindex.dumps(obj), 'application/json; charset=utf-8')

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            u = urlparse(self.path)
            path = unquote(u.path)
            qs = parse_qs(u.query)
            if path.startswith('/api/'):
                self._api(path, qs)
            else:
                self._static(path)
        except HttpError as e:
            self._json({'error': e.msg}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001 - report to the browser, keep serving
            traceback.print_exc()
            try:
                self._json({'error': f'{type(e).__name__}: {e}'}, 500)
            except OSError:
                pass

    def _static(self, path):
        if path in ('/', '/index.html'):
            name = 'index.html'
        elif path.startswith('/static/'):
            name = path[len('/static/'):]
        elif path == '/favicon.ico':
            name = 'favicon.svg'
        else:
            raise HttpError(404, 'not found')
        p = (STATIC / name).resolve()
        if STATIC.resolve() not in p.parents or not p.is_file():
            raise HttpError(404, 'not found')
        ctype = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/javascript', 'image/svg+xml'):
            ctype += '; charset=utf-8'
        self._send(200, p.read_bytes(), ctype, cache='no-cache')

    def _api(self, path, qs):
        app = self.app
        if path == '/api/runs':
            runs = app.refresh_runs()
            out = []
            for rid, d in runs.items():
                try:
                    info = recindex.run_info(rid, d)
                    info['indexed'] = rid in app.indexes or recindex.index_is_fresh(d, app.cache_root)
                    out.append(info)
                except OSError as e:
                    out.append({'id': rid, 'name': d.name, 'error': str(e)})
            return self._json({'root': str(app.root), 'runs': out})
        m = ROUTE.match(path)
        if not m:
            raise HttpError(404, 'unknown endpoint')
        rid, what = m.group(1), m.group(2)
        if what == 'live':
            return self._live(rid, qs)
        if what == 'meta':
            t = time.time()
            idx, rebuilt = app.open(rid, check=True)
            run_dir = app.run_dir(rid)
            meta = recindex.read_json(run_dir / 'run_meta.json')
            info = recindex.run_info(rid, run_dir)
            return self._json({'run': info, 'meta': meta, 'summary': idx.summary,
                               'recorder_status': recindex.read_json(run_dir / 'recorder' / 'recorder_status.json'),
                               'stop': _stop(meta), 'index': {'rebuilt': rebuilt, 'cache_dir': str(idx.cache_dir),
                                                             'seconds': round(time.time() - t, 3)}})
        idx = app.index(rid)
        if what in ('tracks', 'events'):
            return self._send(200, None, 'application/json; charset=utf-8', gz=idx.blob(what))
        if what == 'tiles':
            if 'at' in qs:
                return self._json(idx.tiles_at(_int(qs, 'at')))
            return self._send(200, None, 'application/json; charset=utf-8', gz=idx.blob('tiles'))
        if what == 'tile':
            d = idx.tile_detail((qs.get('dim') or ['o'])[0], _int(qs, 'cx'), _int(qs, 'cz'))
            if d is None:
                raise HttpError(404, 'no tile for that chunk')
            return self._json(d)
        if what == 'window':
            frm, to = _int(qs, 'from'), _int(qs, 'to')
            if to <= frm:
                raise HttpError(400, 'need from < to')
            to = min(to, frm + MAX_WINDOW_MS)
            return self._json(idx.window(frm, to))
        if what == 'decision':
            a = (qs.get('a') or [None])[0]
            d = idx.decision(a, _int(qs, 't'))
            if d is None:
                raise HttpError(404, 'no cut decision at that time (the event list already has the full text)')
            return self._json(d)
        raise HttpError(404, 'unknown endpoint')

    def _live(self, rid, qs):
        run_dir = self.app.run_dir(rid)
        raw = (qs.get('cursor') or ['{}'])[0] or '{}'
        try:
            cursor = json.loads(raw)
            if not isinstance(cursor, dict):
                raise ValueError
        except ValueError:
            raise HttpError(400, 'cursor must be a JSON object {relpath: byte_offset}')
        norm = (qs.get('norm') or ['0'])[0] == '1'
        lines = (qs.get('lines') or ['1'])[0] != '0'
        idx = self.app.indexes.get(rid)
        observers = idx.summary.get('observers', []) if idx else []
        self._json(recindex.live_read(run_dir, cursor, norm=norm, include_lines=lines, observers=observers))


def _stop(meta):
    stop = (meta or {}).get('stop') or {}
    return {'rule': stop.get('rule'), 'n': stop.get('n'), 'count': stop.get('count') or 'non_empty',
            'reason': stop.get('reason'), 'decisions_at_stop': stop.get('decisions_at_stop'),
            't_decision_n': stop.get('t_decision_n')}


def make_server(root, port=8765, cache_root=None, quiet=True, log=print):
    app = App(root, cache_root=cache_root, log=log)
    handler = type('BoundHandler', (Handler,), {'app': app, 'quiet': quiet})
    srv = ThreadingHTTPServer(('127.0.0.1', port), handler)
    srv.daemon_threads = True
    srv.app = app
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description='Replay / live viewer for recorded runs (binds 127.0.0.1 only).')
    ap.add_argument('--root', required=True, help='a campaign folder (with worlds/*/) or one run folder')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--cache-root', default=None,
                    help='keep indexes here instead of <run>/viewer_cache/ (e.g. for read-only archives)')
    ap.add_argument('--prebuild', action='store_true', help='build every run index before serving')
    ap.add_argument('-v', '--verbose', action='store_true', help='log every request')
    a = ap.parse_args(argv)
    if not Path(a.root).is_dir():
        ap.error(f'--root {a.root} is not a folder')
    srv = make_server(a.root, a.port, a.cache_root, quiet=not a.verbose)
    runs = srv.app.runs
    print(f'{len(runs)} run(s) under {srv.app.root}')
    for rid in runs:
        print(f'  {rid}')
    if a.prebuild:
        for rid in runs:
            srv.app.index(rid, check=True)
    print(f'serving on http://127.0.0.1:{srv.server_address[1]}  (Ctrl-C to stop)')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
