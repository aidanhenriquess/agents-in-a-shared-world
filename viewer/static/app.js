/* McRec viewer: replay and live view of recorded runs. Plain JS, no dependencies, works offline.
 * Data comes from viewer/serve.py (see its docstring for the API). All times are epoch ms on the host clock. */
'use strict';
(() => {
  // ------------------------------------------------------------------------------------------------ helpers
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const enc = encodeURIComponent;
  /** first index i with arr[i] > x */
  function upper(arr, x) { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >>> 1; if (arr[m] <= x) lo = m + 1; else hi = m; } return lo; }
  /** first index i with arr[i] >= x */
  function lower(arr, x) { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >>> 1; if (arr[m] < x) lo = m + 1; else hi = m; } return lo; }
  /** first index i with rows[i][0] > x (rows are [t, ...]) */
  function upperRows(rows, x) { let lo = 0, hi = rows.length; while (lo < hi) { const m = (lo + hi) >>> 1; if (rows[m][0] <= x) lo = m + 1; else hi = m; } return lo; }
  function fmtDur(ms) {
    const neg = ms < 0; const s = Math.floor(Math.abs(ms) / 1000);
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, ss = s % 60;
    return (neg ? '−' : '') + (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(ss).padStart(2, '0');
  }
  const rel = (t) => fmtDur(t - S.t0);
  const wall = (t) => new Date(t).toLocaleTimeString([], { hour12: false });
  const num = (v, d = 1) => (v == null || Number.isNaN(+v) ? '–' : (+v).toFixed(d));
  const xyz = (p) => (Array.isArray(p) && p.length >= 3 ? `<span class="muted mono">${Math.round(p[0])} ${Math.round(p[1])} ${Math.round(p[2])}</span>` : '');
  const short = (s, n) => { s = String(s ?? ''); return s.length > n ? s.slice(0, n) + '…' : s; };
  const store = {
    get(k, d) { try { const v = localStorage.getItem('mcrec.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('mcrec.' + k, JSON.stringify(v)); } catch (e) { /* storage blocked */ } },
  };
  async function api(path) {
    const r = await fetch(path, { cache: 'no-store' });
    if (!r.ok) {
      let msg = r.status + ' ' + r.statusText;
      try { msg = (await r.json()).error || msg; } catch (e) { /* not JSON */ }
      throw new Error(msg);
    }
    return r.json();
  }
  function toast(msg, ms = 5000) {
    const el = $('#toast'); el.textContent = msg; el.hidden = false;
    clearTimeout(toast.timer); toast.timer = setTimeout(() => { el.hidden = true; }, ms);
  }
  function itemsDiff(d) {
    const parts = Object.entries(d || {}).map(([k, v]) => `${k}:${v > 0 ? '+' : ''}${v}`);
    return parts.length ? parts.join(', ') : 'no change';
  }
  function fmtArgs(args) {
    if (!Array.isArray(args)) return '';
    return '(' + args.map((a) => (typeof a === 'string' ? JSON.stringify(a) : String(a))).join(', ') + ')';
  }

  // ------------------------------------------------------------------------------------------------ constants
  // [id, label, colour, kinds]; 'gift' = pickup with gift:true
  const GROUPS = [
    ['decision', 'Decisions', '#4f8ff7', ['decision']],
    ['chat', 'Public chat', '#2f9bd6', ['chat']],
    ['whisper', 'Whispers', '#a371f7', ['whisper']],
    ['message', 'Agent messages', '#5b9bd5', ['message_sent', 'chat_in']],
    ['gift', 'Gifts', '#e3a008', []],
    ['item', 'Drops & pickups', '#c98a2b', ['drop', 'pickup']],
    ['container', 'Containers', '#9a6a33', ['container']],
    ['block', 'Blocks', '#3fa45b', ['block_place', 'block_break', 'explode', 'bucket', 'bed']],
    ['craft', 'Crafting', '#1ba9b5', ['craft', 'smelt', 'furnace_take', 'consume', 'tool_break']],
    ['sign', 'Signs', '#8a8f98', ['sign']],
    ['damage', 'Damage', '#e5534b', ['damage', 'mob_death']],
    ['death', 'Deaths', '#d6336c', ['death', 'respawn', 'agent_death', 'agent_respawn']],
    ['command', 'Commands', '#768390', ['command']],
    ['action', 'Actions & results', '#57ab5a', ['action_start', 'action_end', 'command_result']],
    ['state', 'Agent state', '#8b949e', ['state']],
    ['llm', 'LLM calls', '#8b949e', ['llm']],
    ['session', 'Session & marks', '#8b949e', ['join', 'quit', 'dim_change', 'mark', 'agent_start', 'clean_kill', 'stream_start',
      'stream_end', 'setup', 'world_state', 'stats', 'mode_activation', 'response_discarded', 'self_prompt_start']],
    ['other', 'Other', '#8b949e', []],
  ];
  const G = {}; const K2G = {};
  for (const [id, label, color, kinds] of GROUPS) { G[id] = { id, label, color }; for (const k of kinds) K2G[k] = id; }
  const groupOf = (e) => (e.k === 'pickup' && e.gift ? 'gift' : (K2G[e.k] || 'other'));
  const DEFAULT_OFF = ['state', 'llm', 'session', 'action'];
  const MAP_KINDS = new Set(['block_place', 'block_break', 'container', 'drop', 'pickup', 'damage', 'death', 'respawn',
    'mob_death', 'explode', 'sign', 'bucket', 'bed']);
  const PALETTE = ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2', '#59a14f', '#edc948', '#b07aa1', '#ff9da7', '#9c755f',
    '#17becf', '#bcbd22', '#7f7f7f'];
  const HOSTILE = new Set(['zombie', 'skeleton', 'creeper', 'spider', 'cave_spider', 'enderman', 'witch', 'drowned', 'husk',
    'stray', 'slime', 'phantom', 'pillager', 'vindicator', 'zombie_villager', 'blaze', 'ghast', 'magma_cube', 'piglin_brute',
    'hoglin', 'wither_skeleton', 'silverfish', 'guardian', 'evoker', 'ravager', 'bogged', 'breeze', 'creaking']);
  const LAYERS = [['tiles', 'Map tiles', true], ['mapAtT', 'Map as of slider time', false], ['grid', 'Chunk grid', true],
    ['trails', 'Trails', true], ['markers', 'Event markers', true], ['gifts', 'Gift arrows', true], ['mobs', 'Mobs', true],
    ['items', 'Items on ground', false], ['border', 'World border', true], ['labels', 'Names', true]];
  const REG = 8;                       // chunks per tile-region canvas side (128 px)
  const SPEEDS = [1, 4, 16, 64];

  // ------------------------------------------------------------------------------------------------ state
  const S = {
    runs: [], id: null, run: null, meta: null, summary: null, stop: {}, token: 0,
    t0: 0, t1: 1, T: 0, playing: false, speed: store.get('speed', 4), lastFrame: 0, raf: 0, dirty: true,
    live: false, liveToken: 0, liveTimer: 0, cursor: {}, followNow: true,
    events: [], evT: new Float64Array(0), byGroup: {}, byGroupT: {}, ag: {}, chat: [], chatT: [], mapEv: [], mapT: [],
    drops: new Map(), borderEv: [],
    agents: [], color: {}, tracks: {}, chunks: new Map(), chunkSet: new Set(),
    tiles: new Map(), regions: new Map(), tileVersions: [], atRegions: null, atT: null,
    dim: 'o', view: { x: 0, z: 0, s: 2 }, followAgent: '',
    groupsOn: new Set(GROUPS.map((g) => g[0]).filter((g) => !DEFAULT_OFF.includes(g))),
    agentsOn: new Set(), showObs: false,
    layers: Object.fromEntries(LAYERS.map(([id, , on]) => [id, store.get('layer.' + id, on)])),
    trailOn: {}, trailSpan: 120000, markerSpan: 600000,
    hits: [], hover: null, highlight: null, css: {},
  };

  // ------------------------------------------------------------------------------------------------ theme
  const THEMES = ['auto', 'light', 'dark'];
  function applyTheme(th) {
    if (th === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', th);
    $('#themeBtn').textContent = th[0].toUpperCase() + th.slice(1);
    readCss(); requestDraw(); drawTicks();
  }
  function readCss() {
    const cs = getComputedStyle(document.documentElement);
    for (const k of ['bg', 'panel', 'panel2', 'text', 'muted', 'border', 'accent', 'map-bg', 'grid', 'label-bg', 'label-fg', 'bad']) {
      S.css[k] = cs.getPropertyValue('--' + k).trim();
    }
  }
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { readCss(); requestDraw(); drawTicks(); });

  // ------------------------------------------------------------------------------------------------ runs
  async function loadRuns() {
    const r = await api('/api/runs');
    S.runs = r.runs || [];
    const sel = $('#runSel');
    sel.innerHTML = S.runs.map((x) => {
      const bits = [x.name, x.condition, x.agents ? x.agents.length + ' agents' : null,
        x.duration_s != null ? fmtDur(x.duration_s * 1000) : null, x.live ? 'LIVE' : x.status];
      return `<option value="${esc(x.id)}">${esc(bits.filter(Boolean).join(' · '))}</option>`;
    }).join('') || '<option value="">no runs found</option>';
    return S.runs;
  }

  function hashParams() {
    const h = new URLSearchParams(location.hash.slice(1));
    return { run: h.get('run'), t: h.get('t') != null ? +h.get('t') : null };
  }
  function writeHash() {
    if (!S.id) return;
    const h = `#run=${enc(S.id)}&t=${Math.round((S.T - S.t0) / 1000)}`;
    if (location.hash !== h) history.replaceState(null, '', h);
  }

  async function openRun(id, tRel) {
    const token = ++S.token;
    stopLive(); setPlaying(false);
    S.id = id; $('#runSel').value = id;
    const info = S.runs.find((x) => x.id === id);
    showLoading(info && !info.indexed ? `Indexing ${esc(info.name)}… the first open builds viewer_cache/ (about 5 s per 100 MB)` : 'Loading…');
    try {
      const meta = await api(`/api/run/${enc(id)}/meta`);
      if (token !== S.token) return;
      showLoading('Loading tracks, events and map…');
      const [tracks, events, tiles] = await Promise.all([
        api(`/api/run/${enc(id)}/tracks`), api(`/api/run/${enc(id)}/events`), api(`/api/run/${enc(id)}/tiles`)]);
      if (token !== S.token) return;
      resetRun(meta, tracks, events, tiles);
      const live = meta.run && meta.run.live;
      setT(tRel != null ? S.t0 + tRel * 1000 : (live ? S.t1 : S.t0));
      fitView();
      if (live) startLive();
    } catch (e) {
      toast('Could not open run: ' + e.message, 10000);
      console.error(e);
    } finally {
      if (token === S.token) hideLoading();
    }
  }
  function showLoading(html) { $('#loadingText').innerHTML = html; $('#loading').hidden = false; }
  function hideLoading() { $('#loading').hidden = true; }

  function resetRun(meta, tracks, events, tiles) {
    S.meta = meta.meta || {}; S.summary = meta.summary || {}; S.run = meta.run || {}; S.stop = meta.stop || {};
    S.cursor = Object.assign({}, S.summary.cursor || {});
    S.t0 = S.summary.t_start ?? (events[0] ? events[0].t : Date.now());
    S.t1 = Math.max(S.summary.t_end ?? S.t0 + 1000, S.t0 + 1000);
    S.tracks = decodeTracks(tracks);
    S.chunks = new Map(); S.chunkSet = new Set(S.summary.chunks || []);
    S.events = events; indexEvents();
    S.tiles = new Map(); S.regions = new Map(); S.atRegions = null; S.atT = null;
    for (const tl of tiles.tiles || []) putTile(tl, S.tiles, S.regions);
    S.tileVersions = tiles.versions || [];
    S.agents = []; S.agentsOn = new Set(); S.trailOn = {}; S.followAgent = ''; S.highlight = null; S.evKey = null;
    const names = new Set([...(S.summary.agents || []), ...Object.keys(S.tracks)]);
    for (const o of S.summary.observers || []) names.delete(o);
    setAgents([...names].sort());
    const dims = Object.keys((S.summary.tiles && S.summary.tiles.bbox) || {});
    S.dim = dims.includes('o') || !dims.length ? 'o' : dims[0]; $('#dimSel').value = S.dim;
    renderRunInfo(); buildFilters(); buildChat(); buildLanes(); buildJump(); drawTicks();
    $('#slider').max = String(S.t1 - S.t0);
  }

  function setAgents(list) {
    const prev = new Set(S.agents);
    S.agents = list;
    list.forEach((a, i) => {
      S.color[a] = PALETTE[i % PALETTE.length];
      if (!prev.has(a)) { S.agentsOn.add(a); if (S.trailOn[a] == null) S.trailOn[a] = true; }
    });
    const fs = $('#followSel'); const cur = S.followAgent;
    fs.innerHTML = '<option value="">Follow: none</option>' + list.map((a) => `<option value="${esc(a)}">Follow ${esc(a)}</option>`).join('');
    fs.value = cur;
  }

  function renderRunInfo() {
    const m = S.meta || {}, w = m.world || {}, run = S.run || {};
    const chips = [
      ['world', w.world_id || run.world], ['cond', run.condition], ['seed', run.seed],   // string: 64-bit seeds lose precision as JS numbers
      ['status', run.live ? 'live' : (m.status || run.status)], ['agents', S.agents.length],
      ['model', m.model], ['dur', fmtDur(S.t1 - S.t0)],
      ['stop', S.stop.n ? `${S.stop.n}${S.stop.rule === 'decisions_per_agent' ? ' decisions/agent' : ' (' + (S.stop.rule || 'n') + ')'}` : null],
    ];
    $('#runInfo').innerHTML = chips.filter((c) => c[1] != null && c[1] !== '')
      .map(([k, v]) => `<span class="chip"><span class="muted">${k}</span> <b>${esc(v)}</b></span>`).join('');
  }

  // ------------------------------------------------------------------------------------------------ data: tracks
  function decodeTracks(tr) {
    const out = {};
    if (!tr || !tr.players) return out;
    for (const [name, p] of Object.entries(tr.players)) {
      const n = p.t.length;
      const t = new Array(n), x = new Array(n), y = new Array(n), z = new Array(n), d = new Array(n);
      let a = 0, bx = 0, by = 0, bz = 0, di = 0, dim = 'o';
      const dims = p.dims || [];
      for (let i = 0; i < n; i++) {
        a += p.t[i]; bx += p.x[i]; by += p.y[i]; bz += p.z[i];
        while (di < dims.length && dims[di][0] <= i) { dim = dims[di][1]; di++; }
        t[i] = tr.t0 + a * tr.unit_t; x[i] = bx * tr.unit_xyz; y[i] = by * tr.unit_xyz; z[i] = bz * tr.unit_xyz; d[i] = dim;
      }
      out[name] = { t, x, y, z, d };
    }
    return out;
  }
  function appendTrack(name, cols) {
    let tr = S.tracks[name];
    if (!tr) tr = S.tracks[name] = { t: [], x: [], y: [], z: [], d: [] };
    for (let i = 0; i < cols.t.length; i++) {
      const t = cols.t[i]; const last = tr.t.length ? tr.t[tr.t.length - 1] : -Infinity;
      if (Math.floor(t / 1000) <= Math.floor(last / 1000)) continue;
      tr.t.push(Math.floor(t / 1000) * 1000); tr.x.push(cols.x[i]); tr.y.push(cols.y[i]); tr.z.push(cols.z[i]); tr.d.push(cols.d[i]);
    }
  }

  // ------------------------------------------------------------------------------------------------ data: events
  function agentData(a) {
    let d = S.ag[a];
    if (!d) d = S.ag[a] = { dec: [], st: [], inv: [], llm: [], act: [], res: [], decT: [], stT: [], invT: [], llmT: [], actT: [], resT: [], cum: [] };
    return d;
  }
  function mapXZ(e) {
    if (e.k === 'pickup') { if (!e.gift) return null; const p = e.p1 || e.p0; return p ? [p[0], p[2]] : null; }
    if (e.p && e.p.length >= 3) return [e.p[0], e.p[2]];
    if (e.b && e.b.length >= 3) return [e.b[0] + 0.5, e.b[2] + 0.5];
    return null;
  }
  function indexEvents() {
    const ev = S.events;
    S.evT = new Float64Array(ev.length);
    S.byGroup = {}; S.byGroupT = {};
    for (const g of GROUPS) S.byGroup[g[0]] = [];
    S.ag = {}; S.chat = []; S.mapEv = []; S.borderEv = []; S.drops = new Map();
    for (let i = 0; i < ev.length; i++) {
      const e = ev[i];
      e.i = i; S.evT[i] = e.t;
      if (!e.g) e.g = groupOf(e);
      S.byGroup[e.g].push(e);
      const k = e.k;
      if (k === 'chat' || k === 'whisper' || k === 'message_sent') S.chat.push(e);
      if (k === 'drop' && e.uuid) S.drops.set(e.uuid, e);
      if (k === 'pickup' && e.gift && (!e.p0 || !e.p1)) fillGift(e);
      if (MAP_KINDS.has(k) && e.mx === undefined) { const p = mapXZ(e); e.mx = p ? p[0] : null; e.mz = p ? p[1] : null; }
      if (MAP_KINDS.has(k) && e.mx != null) S.mapEv.push(e);
      if (k === 'world_state' && e.border != null) S.borderEv.push(e);
      if (e.a != null) {
        if (k === 'decision') { const d = agentData(e.a); d.dec.push(e); }
        else if (k === 'state') { const d = agentData(e.a); d.st.push(e); if (e.inv) d.inv.push(e); }
        else if (k === 'llm') agentData(e.a).llm.push(e);
        else if (k === 'action_start' || k === 'action_end') agentData(e.a).act.push(e);
        else if (k === 'command_result') agentData(e.a).res.push(e);
      }
    }
    for (const g of GROUPS) S.byGroupT[g[0]] = S.byGroup[g[0]].map((e) => e.t);
    S.chatT = S.chat.map((e) => e.t);
    S.mapT = S.mapEv.map((e) => e.t);
    const countAll = S.stop.count === 'all';
    for (const d of Object.values(S.ag)) {
      d.decT = d.dec.map((e) => e.t); d.stT = d.st.map((e) => e.t); d.invT = d.inv.map((e) => e.t);
      d.llmT = d.llm.map((e) => e.t); d.actT = d.act.map((e) => e.t); d.resT = d.res.map((e) => e.t);
      let c = 0; d.cum = d.dec.map((e) => (c += countAll || !e.empty ? 1 : 0));
    }
  }
  function fillGift(e) {
    if (!e.p0) {
      const dr = e.uuid && S.drops.get(e.uuid);
      if (dr && dr.p) e.p0 = dr.p; else if (e.from) { const q = posAt(e.from, e.t); if (q) e.p0 = [q.x, q.y, q.z]; }
    }
    if (!e.p1) { const q = posAt(e.a, e.t); if (q) { e.p1 = [q.x, q.y, q.z]; e.d = e.d || q.d; } }
    if (e.p0 || e.p1) { const p = mapXZ(e); e.mx = p[0]; e.mz = p[1]; }
  }

  // filters
  const isObsEvent = (e) => !!e.obs;
  function agentPass(e) {
    if (e.a == null) return true;
    if (S.agentsOn.has(e.a)) return true;
    if (!S.agents.includes(e.a)) return S.showObs || !e.obs;   // non-agent actors (observers, mobs)
    return false;
  }
  function evPass(e) {
    if (!S.groupsOn.has(e.g)) return false;
    if (isObsEvent(e) && !S.showObs) return false;
    return agentPass(e);
  }

  // ------------------------------------------------------------------------------------------------ data: windows
  const W = () => (S.summary && S.summary.win_ms) || 60000;
  const chunkKey = (t) => Math.floor(t / W());
  function getChunk(k, create) {
    let c = S.chunks.get(k);
    if (!c && create) { c = { k, pos: {}, mobs: [], items: [], vitals: [], loaded: false, loading: null }; S.chunks.set(k, c); }
    return c;
  }
  function sortDedupCols(c) {
    const n = c.t.length; let sorted = true;
    for (let i = 1; i < n; i++) if (c.t[i] <= c.t[i - 1]) { sorted = false; break; }
    if (sorted) return c;
    const idx = [...Array(n).keys()].sort((a, b) => c.t[a] - c.t[b]);
    const out = { t: [], d: [], x: [], y: [], z: [], yaw: [], f: [] };
    let last = -Infinity;
    for (const i of idx) {
      if (c.t[i] === last) continue; last = c.t[i];
      for (const key of ['t', 'd', 'x', 'y', 'z', 'yaw', 'f']) out[key].push(c[key] ? c[key][i] : null);
    }
    return out;
  }
  function sortDedupRows(rows) {
    rows.sort((a, b) => a[0] - b[0]);
    const out = []; let last = -Infinity;
    for (const r of rows) { if (r[0] !== last) out.push(r); last = r[0]; }
    return out;
  }
  function mergeWin(c, w) {
    for (const [name, cols] of Object.entries(w.pos || {})) {
      const cur = c.pos[name];
      if (!cur) { c.pos[name] = sortDedupCols(cols); continue; }
      for (const key of ['t', 'd', 'x', 'y', 'z', 'yaw', 'f']) for (const v of cols[key] || []) cur[key].push(v);
      c.pos[name] = sortDedupCols(cur);
    }
    for (const key of ['mobs', 'items', 'vitals']) {
      const add = w[key] || [];
      if (!add.length) continue;
      const before = c[key].length;
      for (const r of add) c[key].push(r);
      if (before) c[key] = sortDedupRows(c[key]);
    }
  }
  function loadChunk(k) {
    const c = getChunk(k, true);
    if (c.loaded || c.loading || c.failed) return;
    const token = S.token, from = k * W(), to = from + W();
    c.loading = api(`/api/run/${enc(S.id)}/window?from=${from}&to=${to}`).then((w) => {
      if (token !== S.token) return;
      mergeWin(c, w); c.loaded = true; c.loading = null; requestDraw(); schedulePanels();
    }).catch((e) => { c.loading = null; c.failed = true; console.warn('window', k, e); });
  }
  function ensureChunks() {
    if (!S.id) return;
    const k = chunkKey(S.T);
    const ahead = S.playing ? clamp(Math.ceil(S.speed / 12), 1, 6) : 1;
    for (let kk = k - 1; kk <= k + ahead; kk++) if (S.chunkSet.has(kk)) loadChunk(kk);
    if (S.chunks.size > 48) {
      const far = [...S.chunks.values()].filter((c) => !c.loading && S.chunkSet.has(c.k))
        .sort((a, b) => Math.abs(b.k - k) - Math.abs(a.k - k));
      for (const c of far.slice(0, S.chunks.size - 40)) if (Math.abs(c.k - k) > 3) S.chunks.delete(c.k);
    }
  }
  /** A chunk can answer "where was X at T" if it was loaded, or is beyond the index (live-only data). */
  const chunkUsable = (c) => c && (c.loaded || !S.chunkSet.has(c.k));
  function interp(p, n, T, maxGap, staleMs) {
    const [ps, pi] = p; const tp = ps.t[pi];
    let x = ps.x[pi], y = ps.y[pi], z = ps.z[pi]; const d = ps.d[pi];
    if (n) {
      const [ns, ni] = n; const tn = ns.t[ni];
      if (tn > tp && tn - tp <= maxGap && ns.d[ni] === d) {
        const f = clamp((T - tp) / (tn - tp), 0, 1);
        x += (ns.x[ni] - x) * f; y += (ns.y[ni] - y) * f; z += (ns.z[ni] - z) * f;
      }
    }
    return { x, y, z, d, age: T - tp, stale: T - tp > staleMs, yaw: ps.yaw ? ps.yaw[pi] : null, f: ps.f ? ps.f[pi] : 0 };
  }
  function posAt(name, T) {
    const k = chunkKey(T), c = S.chunks.get(k);
    if (chunkUsable(c)) {
      let p = null, n = null;
      const s = c.pos[name];
      if (s && s.t.length) { const i = upper(s.t, T) - 1; if (i >= 0) p = [s, i]; if (i + 1 < s.t.length) n = [s, i + 1]; }
      if (!p) { const cp = S.chunks.get(k - 1); const sp = cp && cp.pos[name]; if (sp && sp.t.length) p = [sp, sp.t.length - 1]; }
      if (!n) { const cn = S.chunks.get(k + 1); const sn = cn && cn.pos[name]; if (sn && sn.t.length) n = [sn, 0]; }
      if (p) return interp(p, n, T, 1500, 2500);
    }
    const tr = S.tracks[name];
    if (!tr || !tr.t.length) return null;
    const i = upper(tr.t, T) - 1;
    if (i < 0) return null;
    return interp([tr, i], i + 1 < tr.t.length ? [tr, i + 1] : null, T, 2500, 3500);
  }
  function latestRow(key, T, maxAge) {
    const k = chunkKey(T);
    for (const kk of [k, k - 1]) {
      const c = S.chunks.get(kk);
      if (!c || !c[key].length) continue;
      const i = upperRows(c[key], T);
      if (i > 0) { const r = c[key][i - 1]; return T - r[0] <= maxAge ? r : null; }
    }
    return null;
  }
  function vitalsAt(name, T) {
    const k = chunkKey(T);
    for (const kk of [k, k - 1, k - 2]) {
      const c = S.chunks.get(kk);
      if (!c) continue;
      const rows = c.vitals;
      for (let i = upperRows(rows, T) - 1; i >= 0; i--) {
        if (T - rows[i][0] > 70000) return null;
        const v = rows[i][1] && rows[i][1][name];
        if (v) return { hp: v[0], food: v[1], sat: v[2], air: v[3], xp: v[4], armor: v[5], t: rows[i][0] };
      }
    }
    return null;
  }

  // ------------------------------------------------------------------------------------------------ tiles
  function putTile(tl, tiles, regions) {
    const key = tl.dim + '|' + tl.cx + '|' + tl.cz;
    const old = tiles.get(key);
    if (old && (old.v || 0) > (tl.v || 0)) return;
    tiles.set(key, tl);
    if (!tl.rgb) return;
    const rx = Math.floor(tl.cx / REG), rz = Math.floor(tl.cz / REG), rk = tl.dim + '|' + rx + '|' + rz;
    let r = regions.get(rk);
    if (!r) {
      const cv = document.createElement('canvas'); cv.width = cv.height = REG * 16;
      r = { cv, ctx: cv.getContext('2d'), dim: tl.dim, rx, rz }; regions.set(rk, r);
    }
    let bin;
    try { bin = atob(tl.rgb); } catch (e) { return; }
    const img = r.ctx.createImageData(16, 16), d = img.data;
    for (let i = 0, j = 0; i < 256 && j + 2 < bin.length; i++, j += 3) {
      d[i * 4] = bin.charCodeAt(j); d[i * 4 + 1] = bin.charCodeAt(j + 1); d[i * 4 + 2] = bin.charCodeAt(j + 2); d[i * 4 + 3] = 255;
    }
    // columns are x-major within the chunk: index = (z&15)*16 + (x&15), i.e. row z, column x (INTERFACES.md section 5)
    r.ctx.putImageData(img, (tl.cx - rx * REG) * 16, (tl.cz - rz * REG) * 16);
  }
  function columnInfo(x, z) {
    const cx = Math.floor(x / 16), cz = Math.floor(z / 16);
    const tl = S.tiles.get(S.dim + '|' + cx + '|' + cz);
    if (!tl) return null;
    if (!tl.h && !tl._detail) {        // heights and materials are fetched per chunk, on hover
      tl._detail = 'loading'; const id = S.id;
      api(`/api/run/${enc(id)}/tile?dim=${enc(tl.dim)}&cx=${tl.cx}&cz=${tl.cz}`).then((d) => {
        if (id !== S.id) return;
        tl.h = d.h; tl.top = d.top; tl.pal = d.pal; tl._detail = 'ok';
      }).catch(() => { tl._detail = 'none'; });
    }
    const i = (Math.floor(z) & 15) * 16 + (Math.floor(x) & 15);
    const out = {};
    try {
      if (tl.h) { if (!tl._h) tl._h = atob(tl.h); out.y = (tl._h.charCodeAt(i * 2) | (tl._h.charCodeAt(i * 2 + 1) << 8)) - 64; }
      if (tl.top && tl.pal) { if (!tl._top) tl._top = atob(tl.top); out.mat = tl.pal[tl._top.charCodeAt(i)]; }
    } catch (e) { /* bad base64 */ }
    return out;
  }
  let atTimer = 0;
  function scheduleMapAtT() {
    if (!S.layers.mapAtT || !S.id) return;
    clearTimeout(atTimer);
    atTimer = setTimeout(async () => {
      const T = Math.round(S.T);
      if (S.atT != null && Math.abs(S.atT - T) < 5000) return;
      try {
        const r = await api(`/api/run/${enc(S.id)}/tiles?at=${T}`);
        const tiles = new Map(), regions = new Map();
        for (const tl of r.tiles || []) putTile(tl, tiles, regions);
        S.atRegions = regions; S.atT = T; requestDraw();
      } catch (e) { console.warn(e); }
    }, 350);
  }

  // ------------------------------------------------------------------------------------------------ map view
  const canvas = $('#map'); const ctx = canvas.getContext('2d');
  let CW = 0, CH = 0, DPR = 1;
  function resizeCanvas() {
    const r = $('#mapWrap').getBoundingClientRect();
    DPR = window.devicePixelRatio || 1; CW = r.width; CH = r.height;
    canvas.width = Math.max(1, Math.round(CW * DPR)); canvas.height = Math.max(1, Math.round(CH * DPR));
    requestDraw();
  }
  const w2s = (x, z) => [(x - S.view.x) * S.view.s + CW / 2, (z - S.view.z) * S.view.s + CH / 2];
  const s2w = (sx, sy) => [(sx - CW / 2) / S.view.s + S.view.x, (sy - CH / 2) / S.view.s + S.view.z];
  function fitView() {
    let minx = Infinity, minz = Infinity, maxx = -Infinity, maxz = -Infinity;
    for (const [name, tr] of Object.entries(S.tracks)) {
      if (!S.agents.includes(name)) continue;
      for (let i = 0; i < tr.t.length; i++) {
        if (tr.d[i] !== S.dim) continue;
        minx = Math.min(minx, tr.x[i]); maxx = Math.max(maxx, tr.x[i]); minz = Math.min(minz, tr.z[i]); maxz = Math.max(maxz, tr.z[i]);
      }
    }
    if (!Number.isFinite(minx)) {
      const bb = S.summary && S.summary.tiles && S.summary.tiles.bbox && S.summary.tiles.bbox[S.dim];
      if (bb) [minx, minz, maxx, maxz] = bb; else { minx = -64; minz = -64; maxx = 64; maxz = 64; }
    }
    const pad = 24;
    S.view.x = (minx + maxx) / 2; S.view.z = (minz + maxz) / 2;
    S.view.s = clamp(Math.min((CW || 800) / (maxx - minx + 2 * pad), (CH || 600) / (maxz - minz + 2 * pad)), 0.05, 24);
    requestDraw();
  }
  function zoomAt(f, sx, sy) {
    const [wx, wz] = s2w(sx, sy);
    S.view.s = clamp(S.view.s * f, 0.02, 48);
    S.view.x = wx - (sx - CW / 2) / S.view.s; S.view.z = wz - (sy - CH / 2) / S.view.s;
    requestDraw();
  }

  function requestDraw() { S.dirty = true; if (!S.raf) S.raf = requestAnimationFrame(frame); }
  function frame(ts) {
    S.raf = 0;
    if (S.playing) {
      const dt = S.lastFrame ? Math.min(250, ts - S.lastFrame) : 0; S.lastFrame = ts;
      let T = S.T + dt * (S.live && S.followNow ? 1 : S.speed);
      if (S.live && S.followNow && S.t1 - T > 6000) T = S.t1 - 1000;   // fell behind: catch up
      if (T >= S.t1) { T = S.t1; if (S.live) S.followNow = true; else setPlaying(false); }
      setT(T, { fromPlay: true });
    }
    if (S.dirty) { S.dirty = false; drawMap(); }
    if (S.playing && !S.raf) S.raf = requestAnimationFrame(frame);
  }

  function drawMap() {
    const c = ctx, css = S.css;
    c.setTransform(DPR, 0, 0, DPR, 0, 0);
    c.fillStyle = css['map-bg'] || '#111'; c.fillRect(0, 0, CW, CH);
    S.hits = [];
    if (!S.id || !S.summary) return;
    const T = S.T, s = S.view.s;
    if (S.followAgent) {
      const q = posAt(S.followAgent, T);
      if (q) { if (q.d !== S.dim) { S.dim = q.d; $('#dimSel').value = q.d; } S.view.x = q.x; S.view.z = q.z; }
    }
    // tiles
    if (S.layers.tiles) {
      c.imageSmoothingEnabled = s < 1;
      const regs = S.layers.mapAtT && S.atRegions ? S.atRegions : S.regions;
      const size = REG * 16;
      for (const r of regs.values()) {
        if (r.dim !== S.dim) continue;
        const [sx, sy] = w2s(r.rx * size, r.rz * size); const sw = size * s;
        if (sx > CW || sy > CH || sx + sw < 0 || sy + sw < 0) continue;
        c.drawImage(r.cv, sx, sy, sw, sw);
      }
    }
    if (S.layers.grid) drawGrid(c);
    if (S.layers.border) drawBorder(c, T);
    drawSpawn(c);
    if (S.layers.trails) drawTrails(c, T);
    if (S.layers.markers || S.layers.gifts) drawMarkers(c, T);
    if (S.layers.items) drawItems(c, T);
    if (S.layers.mobs) drawMobs(c, T);
    drawAgents(c, T);
    if (S.highlight) {
      const [hx, hy] = w2s(S.highlight[0], S.highlight[1]);
      c.strokeStyle = css.accent; c.lineWidth = 2; c.beginPath(); c.arc(hx, hy, 14, 0, Math.PI * 2); c.stroke();
    }
    drawScale(c);
  }
  function drawGrid(c) {
    const s = S.view.s;
    let step = 16; while (step * s < 24) step *= 2;
    const [x0, z0] = s2w(0, 0), [x1, z1] = s2w(CW, CH);
    c.strokeStyle = S.css.grid; c.lineWidth = 1; c.beginPath();
    for (let x = Math.floor(x0 / step) * step; x <= x1; x += step) { const sx = Math.round(w2s(x, 0)[0]) + 0.5; c.moveTo(sx, 0); c.lineTo(sx, CH); }
    for (let z = Math.floor(z0 / step) * step; z <= z1; z += step) { const sy = Math.round(w2s(0, z)[1]) + 0.5; c.moveTo(0, sy); c.lineTo(CW, sy); }
    c.stroke();
  }
  function borderAt(T) {
    const b = S.summary.border;
    if (!b || !b.size) return null;
    let size = b.size;
    const i = upper(S.borderEv.map((e) => e.t), T) - 1;
    if (i >= 0 && S.borderEv[i].border) size = S.borderEv[i].border;
    const ctr = Array.isArray(b.center) ? b.center : [0, 0];
    return { size, cx: ctr[0], cz: ctr[1] };
  }
  function drawBorder(c, T) {
    if (S.dim !== 'o') return;
    const b = borderAt(T); if (!b) return;
    const [x0, y0] = w2s(b.cx - b.size / 2, b.cz - b.size / 2), [x1, y1] = w2s(b.cx + b.size / 2, b.cz + b.size / 2);
    c.save(); c.setLineDash([8, 6]); c.strokeStyle = '#e5534b'; c.lineWidth = 2; c.strokeRect(x0, y0, x1 - x0, y1 - y0); c.restore();
    S.hits.push({ x: x0, y: y0, r: 6, html: `<b>World border</b><span class="row">size ${b.size}, centre ${b.cx}, ${b.cz}</span>` });
  }
  function drawSpawn(c) {
    if (S.dim !== 'o') return;
    const ws = S.summary.world_spawn;
    if (Array.isArray(ws)) {
      const [x, y] = w2s(ws[0], ws[2]);
      c.save(); c.translate(x, y); c.rotate(Math.PI / 4); c.strokeStyle = S.css.text; c.lineWidth = 1.5; c.strokeRect(-5, -5, 10, 10); c.restore();
      S.hits.push({ x, y, r: 8, html: `<b>World spawn</b><span class="row">${xyz(ws)}</span>` });
    }
    for (const sl of S.summary.slots || []) {
      if (!sl.pos) continue;
      const [x, y] = w2s(sl.pos[0], sl.pos[2]);
      c.strokeStyle = S.color[sl.player] || S.css.muted; c.lineWidth = 1.5; c.beginPath(); c.arc(x, y, 4, 0, Math.PI * 2); c.stroke();
      S.hits.push({ x, y, r: 6, html: `<b>Spawn slot</b> ${esc(sl.player)}<span class="row">${xyz(sl.pos)}</span>` });
    }
  }
  function drawTrails(c, T) {
    const from = S.trailSpan < 0 ? -Infinity : T - S.trailSpan;
    c.lineJoin = 'round'; c.lineCap = 'round';
    for (const name of S.agents) {
      if (!S.trailOn[name]) continue;
      const tr = S.tracks[name]; if (!tr || !tr.t.length) continue;
      const i0 = Math.max(0, lower(tr.t, from)), i1 = upper(tr.t, T);
      if (i1 - i0 < 1) continue;
      c.strokeStyle = S.color[name]; c.globalAlpha = S.agentsOn.has(name) ? 0.75 : 0.2; c.lineWidth = 2;
      c.beginPath();
      let pen = false, lastT = 0;
      const stride = Math.max(1, Math.floor((i1 - i0) / 4000));
      for (let i = i0; i < i1; i += stride) {
        if (tr.d[i] !== S.dim) { pen = false; continue; }
        const [sx, sy] = w2s(tr.x[i], tr.z[i]);
        if (!pen || tr.t[i] - lastT > 5000 * stride) c.moveTo(sx, sy); else c.lineTo(sx, sy);
        pen = true; lastT = tr.t[i];
      }
      const q = posAt(name, T);
      if (q && pen && !q.stale && q.d === S.dim) { const [sx, sy] = w2s(q.x, q.z); c.lineTo(sx, sy); }
      c.stroke();
    }
    c.globalAlpha = 1;
  }
  function arrow(c, x0, y0, x1, y1, color, w) {
    const a = Math.atan2(y1 - y0, x1 - x0), L = Math.hypot(x1 - x0, y1 - y0), h = Math.min(10, Math.max(6, L / 4));
    c.strokeStyle = color; c.fillStyle = color; c.lineWidth = w;
    c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1 - Math.cos(a) * h * 0.8, y1 - Math.sin(a) * h * 0.8); c.stroke();
    c.beginPath(); c.moveTo(x1, y1);
    c.lineTo(x1 - Math.cos(a - 0.45) * h, y1 - Math.sin(a - 0.45) * h); c.lineTo(x1 - Math.cos(a + 0.45) * h, y1 - Math.sin(a + 0.45) * h);
    c.closePath(); c.fill();
  }
  function drawMarkers(c, T) {
    const span = S.markerSpan, from = span < 0 ? -Infinity : T - span;
    const i0 = lower(S.mapT, from), i1 = upper(S.mapT, T);
    const s = S.view.s, sz = clamp(s * 0.9, 3, 10);
    const start = Math.max(i0, i1 - 40000);
    let hitsLeft = 6000;
    const labels = [];
    for (let i = start; i < i1; i++) {
      const e = S.mapEv[i];
      if ((e.d || 'o') !== S.dim) continue;
      const gift = e.k === 'pickup' && e.gift;
      if (gift ? !S.layers.gifts : !S.layers.markers) continue;
      if (!evPass(e)) continue;
      const [x, y] = w2s(e.mx, e.mz);
      if (!gift && (x < -20 || y < -20 || x > CW + 20 || y > CH + 20)) continue;
      const age = span < 0 ? 0 : (T - e.t) / span;
      c.globalAlpha = clamp(1 - 0.75 * age, 0.25, 1);
      const col = G[e.g].color;
      switch (e.k) {
        case 'block_place': c.fillStyle = col; c.fillRect(x - sz / 2, y - sz / 2, sz, sz); break;
        case 'block_break': c.strokeStyle = '#f0883e'; c.lineWidth = 1.5; c.beginPath(); c.moveTo(x - sz / 2, y - sz / 2); c.lineTo(x + sz / 2, y + sz / 2); c.moveTo(x + sz / 2, y - sz / 2); c.lineTo(x - sz / 2, y + sz / 2); c.stroke(); break;
        case 'container': {
          const tot = Object.values(e.diff || {}).reduce((a, b) => a + b, 0);
          c.fillStyle = col; c.fillRect(x - 6, y - 6, 12, 12);
          c.strokeStyle = tot > 0 ? '#3fb950' : tot < 0 ? '#f85149' : S.css.text; c.lineWidth = 2; c.strokeRect(x - 6, y - 6, 12, 12);
          break;
        }
        case 'drop': c.fillStyle = col; c.beginPath(); c.moveTo(x, y - 5); c.lineTo(x + 5, y + 4); c.lineTo(x - 5, y + 4); c.closePath(); c.fill(); break;
        case 'pickup': {
          if (!e.p0 || !e.p1) { c.fillStyle = col; c.beginPath(); c.arc(x, y, 5, 0, Math.PI * 2); c.fill(); break; }
          const [ax, ay] = w2s(e.p0[0], e.p0[2]), [bx, by] = w2s(e.p1[0], e.p1[2]);
          if (Math.hypot(bx - ax, by - ay) < 4) { c.fillStyle = col; c.beginPath(); c.arc(bx, by, 5, 0, Math.PI * 2); c.fill(); }
          else { arrow(c, ax, ay, bx, by, S.css['label-bg'], 5); arrow(c, ax, ay, bx, by, col, 2.5); }
          c.fillStyle = col; c.beginPath(); c.arc(ax, ay, 3, 0, Math.PI * 2); c.fill();
          if (S.layers.labels && T - e.t < 120000 && Math.hypot(bx - ax, by - ay) > 60) {
            labels.push([`${e.from || '?'} → ${e.a}: ${e.item || ''}`, (ax + bx) / 2, (ay + by) / 2 - 10, col]);
          }
          break;
        }
        case 'damage': c.strokeStyle = col; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 5, 0, Math.PI * 2); c.stroke(); break;
        case 'death': {
          c.strokeStyle = G.death.color; c.lineWidth = 3; c.beginPath(); c.moveTo(x - 7, y - 7); c.lineTo(x + 7, y + 7); c.moveTo(x + 7, y - 7); c.lineTo(x - 7, y + 7); c.stroke();
          c.lineWidth = 1.5; c.beginPath(); c.arc(x, y, 11, 0, Math.PI * 2); c.stroke(); break;
        }
        case 'respawn': c.strokeStyle = '#3fb950'; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 6, 0, Math.PI * 2); c.stroke(); break;
        case 'mob_death': c.fillStyle = '#8b2d2d'; c.beginPath(); c.arc(x, y, 3.5, 0, Math.PI * 2); c.fill(); break;
        case 'explode': c.fillStyle = 'rgba(240,136,62,.35)'; c.beginPath(); c.arc(x, y, Math.max(8, 4 * s), 0, Math.PI * 2); c.fill(); break;
        default: c.fillStyle = col; c.fillRect(x - 3, y - 3, 6, 6);
      }
      if (hitsLeft-- > 0) S.hits.push({ x, y, r: e.k === 'container' || e.k === 'death' ? 9 : 6, e });
    }
    c.globalAlpha = 1;
    c.font = '11px system-ui, sans-serif'; c.textBaseline = 'middle';
    for (const [lbl, mx, my, col] of labels.slice(-12)) {          // gift labels: the 12 most recent (< 2 min)
      const tw = c.measureText(lbl).width;
      c.fillStyle = S.css['label-bg']; c.fillRect(mx - tw / 2 - 4, my - 8, tw + 8, 16);
      c.fillStyle = col; c.fillText(lbl, mx - tw / 2, my);
    }
  }
  function drawMobs(c, T) {
    const row = latestRow('mobs', T, 1600); if (!row) return;
    for (const m of row[1]) {
      const [eid, type, dim, mx, my, mz, hp, target] = m;
      if (dim !== S.dim) continue;
      const [x, y] = w2s(mx, mz);
      if (x < -10 || y < -10 || x > CW + 10 || y > CH + 10) continue;
      const hostile = HOSTILE.has(type);
      c.fillStyle = hostile ? '#d1242f' : '#8c959f'; c.globalAlpha = 0.9;
      c.beginPath(); c.arc(x, y, hostile ? 3.5 : 3, 0, Math.PI * 2); c.fill();
      if (target != null && typeof target === 'string') {
        const q = posAt(target, T);
        if (q && q.d === S.dim) { const [tx, ty] = w2s(q.x, q.z); c.strokeStyle = 'rgba(209,36,47,.45)'; c.lineWidth = 1; c.setLineDash([3, 3]); c.beginPath(); c.moveTo(x, y); c.lineTo(tx, ty); c.stroke(); c.setLineDash([]); }
      }
      S.hits.push({ x, y, r: 5, html: `<b>${esc(type)}</b> #${eid}<span class="row">hp ${num(hp)}${target != null ? ' · target ' + esc(target) : ''}</span><span class="row">${xyz([mx, my, mz])}</span>` });
    }
    c.globalAlpha = 1;
  }
  function drawItems(c, T) {
    const row = latestRow('items', T, 1600); if (!row) return;
    c.fillStyle = '#d4a72c';
    for (const it of row[1]) {
      const [eid, item, dim, ix, iy, iz] = it;
      if (dim !== S.dim) continue;
      const [x, y] = w2s(ix, iz);
      if (x < -5 || y < -5 || x > CW + 5 || y > CH + 5) continue;
      c.fillRect(x - 1.5, y - 1.5, 3, 3);
      S.hits.push({ x, y, r: 4, html: `<b>item</b> ${esc(item)}<span class="row">${xyz([ix, iy, iz])}</span>` });
    }
  }
  function drawAgents(c, T) {
    c.font = '600 11px system-ui, sans-serif'; c.textBaseline = 'middle';
    for (const name of S.agents) {
      const q = posAt(name, T);
      if (!q || q.d !== S.dim || q.age > 30000) continue;
      const [x, y] = w2s(q.x, q.z);
      const on = S.agentsOn.has(name);
      c.globalAlpha = (q.stale ? 0.35 : 1) * (on ? 1 : 0.35);
      if (q.yaw != null && !q.stale) {
        const a = (q.yaw + 90) * Math.PI / 180;   // MC yaw 0 = +z (south), 90 = −x (west)
        c.strokeStyle = S.color[name]; c.lineWidth = 2; c.beginPath(); c.moveTo(x, y); c.lineTo(x + Math.cos(a) * 12, y + Math.sin(a) * 12); c.stroke();
      }
      c.fillStyle = S.color[name]; c.strokeStyle = S.css['label-bg'] || '#fff'; c.lineWidth = 2;
      c.beginPath(); c.arc(x, y, q.stale ? 5 : 6.5, 0, Math.PI * 2);
      if (q.stale) { c.strokeStyle = S.color[name]; c.stroke(); } else { c.fill(); c.stroke(); }
      if (S.layers.labels) {
        const tw = c.measureText(name).width;
        c.fillStyle = S.css['label-bg']; c.fillRect(x + 9, y - 8, tw + 8, 16);
        c.fillStyle = S.css['label-fg']; c.fillText(name, x + 13, y);
      }
      S.hits.push({ x, y, r: 9, agent: name, q });
    }
    c.globalAlpha = 1;
  }
  function drawScale(c) {
    const target = 120 / S.view.s;
    const p = Math.pow(10, Math.floor(Math.log10(target)));
    const nice = [1, 2, 5, 10].map((m) => m * p).filter((v) => v <= target).pop() || p;
    const L = nice * S.view.s, x = 14, y = CH - 18;
    c.fillStyle = S.css['label-bg']; c.fillRect(x - 6, y - 16, L + 12 + 70, 26);
    c.strokeStyle = S.css.text; c.lineWidth = 2; c.beginPath();
    c.moveTo(x, y - 5); c.lineTo(x, y); c.lineTo(x + L, y); c.lineTo(x + L, y - 5); c.stroke();
    c.fillStyle = S.css.text; c.font = '11px system-ui, sans-serif'; c.textBaseline = 'alphabetic';
    c.fillText(`${nice >= 1 ? nice : nice.toFixed(1)} block${nice === 1 ? '' : 's'}`, x + L + 8, y);
    c.fillStyle = S.css.muted; c.fillText('N ↑', x, y - 8);
  }

  // map interaction
  (() => {
    let drag = null;
    canvas.addEventListener('pointerdown', (ev) => {
      drag = { x: ev.clientX, y: ev.clientY, vx: S.view.x, vz: S.view.z, moved: false };
      canvas.setPointerCapture(ev.pointerId); canvas.classList.add('dragging');
    });
    canvas.addEventListener('pointermove', (ev) => {
      const r = canvas.getBoundingClientRect(); const sx = ev.clientX - r.left, sy = ev.clientY - r.top;
      if (drag) {
        const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
        if (drag.moved) {
          if (S.followAgent) { S.followAgent = ''; $('#followSel').value = ''; }
          S.view.x = drag.vx - dx / S.view.s; S.view.z = drag.vz - dy / S.view.s; requestDraw();
        }
      }
      const [wx, wz] = s2w(sx, sy);
      const ci = columnInfo(wx, wz);
      $('#readout').textContent = `x ${Math.floor(wx)}  z ${Math.floor(wz)}` + (ci && ci.y != null ? `  y ${ci.y}` : '') + (ci && ci.mat ? `  ${ci.mat}` : '');
      showTip(sx, sy);
    });
    const end = (ev) => {
      if (drag && !drag.moved) clickMap(ev);
      drag = null; canvas.classList.remove('dragging');
    };
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', () => { drag = null; canvas.classList.remove('dragging'); });
    canvas.addEventListener('pointerleave', () => { $('#tip').hidden = true; });
    canvas.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const r = canvas.getBoundingClientRect();
      zoomAt(Math.exp(-ev.deltaY * (ev.ctrlKey ? 0.01 : 0.0015)), ev.clientX - r.left, ev.clientY - r.top);
    }, { passive: false });
  })();
  function nearestHit(sx, sy) {
    let best = null, bd = Infinity;
    for (let i = S.hits.length - 1; i >= 0; i--) {
      const h = S.hits[i]; const d = Math.hypot(h.x - sx, h.y - sy);
      if (d <= h.r + 2 && (d < bd - 0.5 || (h.agent && d <= bd + 2))) { best = h; bd = d; }
    }
    return best;
  }
  function hitHtml(h) {
    if (h.html) return h.html;
    if (h.agent) {
      const a = h.agent, q = h.q, v = vitalsAt(a, S.T), st = stateAt(a, S.T);
      return `<b style="color:${S.color[a]}">${esc(a)}</b><span class="row">${xyz([q.x, q.y, q.z])}${q.stale ? ' · last seen ' + fmtDur(q.age) + ' ago' : ''}</span>` +
        (v ? `<span class="row">hp ${num(v.hp)} · food ${v.food}</span>` : st ? `<span class="row">hp ${num(st.hp)} · food ${st.food ?? '–'}</span>` : '') +
        (st && st.act ? `<span class="row">action ${esc(st.act)}</span>` : '');
    }
    const e = h.e;
    let extra = '';
    if (e.k === 'container') extra = `<span class="row">container: ${esc(itemsDiff(e.diff))}</span><span class="row">player: ${esc(itemsDiff(e.sdiff))}</span>` +
      `<span class="row muted">${num((e.dur || 0) / 1000)} s${e.shared ? ' · shared session (trust player diff)' : ''}</span>`;
    else if (e.k === 'pickup' && e.gift) extra = `<span class="row">${esc(e.from)} → ${esc(e.a)}</span>`;
    return `<b>${esc(G[e.g].label)}</b> <span class="muted">${rel(e.t)}</span><span class="row">${e.a ? '<b>' + esc(e.a) + '</b> ' : ''}${describe(e)}</span>${extra}`;
  }
  function showTip(sx, sy) {
    const h = nearestHit(sx, sy); const tip = $('#tip');
    if (!h) { tip.hidden = true; return; }
    tip.innerHTML = hitHtml(h); tip.hidden = false;
    const w = tip.offsetWidth, hh = tip.offsetHeight;
    tip.style.left = clamp(sx + 14, 4, CW - w - 4) + 'px'; tip.style.top = clamp(sy + 14, 4, CH - hh - 4) + 'px';
  }
  function clickMap(ev) {
    const r = canvas.getBoundingClientRect(); const h = nearestHit(ev.clientX - r.left, ev.clientY - r.top);
    if (h && h.agent) { S.followAgent = h.agent; $('#followSel').value = h.agent; requestDraw(); }
    else if (h && h.e) { setT(h.e.t); }
  }

  // ------------------------------------------------------------------------------------------------ describe events
  function describe(e) {
    switch (e.k) {
      case 'decision': return `<b class="mono">${esc(e.cmd || (e.empty ? '(empty)' : '(no command)'))}</b><span class="mono">${esc(fmtArgs(e.args))}</span>${e.pe ? ' <span class="bad">parse error</span>' : ''}`;
      case 'chat': return `“${esc(e.text)}”`;
      case 'whisper': return `→ ${esc((e.to || []).join(', '))}: <i>“${esc(e.text)}”</i>${e.ok === false ? ' <span class="bad">undelivered</span>' : ''}`;
      case 'message_sent': return `sent → ${esc(e.to)} (${esc(e.ch)}): “${esc(e.text)}”`;
      case 'chat_in': return `heard ${esc(e.from)} (${esc(e.ch)}): “${esc(e.text)}”`;
      case 'block_place': return `placed ${esc(e.mat)} ${xyz(e.b)}`;
      case 'block_break': return `broke ${esc(e.mat)}${e.tool ? ' with ' + esc(e.tool) : ''} ${xyz(e.b)}`;
      case 'container': return `${esc(e.kind)} ${esc(itemsDiff(e.diff))} ${xyz(e.b)}${e.shared ? ' <span class="warn">shared</span>' : ''}`;
      case 'drop': return `dropped ${esc(e.item)}`;
      case 'pickup': return e.gift ? `<b>gift</b> ${esc(e.item)} from ${esc(e.from)}` : `picked up ${esc(e.item)}${e.src ? ' <span class="muted">(' + esc(e.src) + ')</span>' : ''}`;
      case 'damage': return `${esc(e.v)} −${num(e.amt)} ${e.at ? 'by ' + esc(e.at) : esc(e.cause || '')} <span class="muted">hp ${num(e.hp)}</span>`;
      case 'death': return `<b>${esc(e.msg || 'died')}</b>`;
      case 'respawn': return `respawned ${xyz(e.p)}`;
      case 'agent_death': return `(agent log) died: ${esc(e.msg || '')}`;
      case 'agent_respawn': return '(agent log) respawned';
      case 'mob_death': return `${esc(e.ent)} died${e.a ? ' (killed by ' + esc(e.a) + ')' : ''}`;
      case 'explode': return `explosion (${esc(e.cause || e.by || '?')}) ${e.n ?? ''} blocks`;
      case 'craft': return `crafted ${esc(e.item)}${e.times > 1 ? ' ×' + e.times : ''}${e.station ? ' <span class="muted">at ' + esc(e.station) + '</span>' : ''}`;
      case 'sign': return `sign ${xyz(e.b)}: ${esc((e.lines || []).join(' / '))}`;
      case 'command': return `<code>${esc(e.line)}</code>`;
      case 'command_result': return `${esc(e.cmd || '')} → ${esc(short(e.res, 200))}`;
      case 'action_start': return `start ${esc(e.label)}`;
      case 'action_end': return `end ${esc(e.label)} <span class="${e.ok ? 'good' : 'bad'}">${e.ok ? 'ok' : 'failed'}</span>${e.int ? ' interrupted' : ''}${e.to ? ' timed out' : ''} ${num(e.dur)} s`;
      case 'state': return `hp ${num(e.hp)} · food ${e.food ?? '–'} · ${esc(e.act || 'idle')}`;
      case 'llm': return `${num(e.lat, 2)} s · ${e.pt ?? '?'}→${e.ct ?? '?'} tok${e.ok === false ? ' <span class="bad">failed</span>' : ''}${e.err ? ' ' + esc(short(e.err, 80)) : ''}`;
      case 'join': return `joined${e.obs ? ' (observer)' : ''}`;
      case 'quit': return `left${e.reason ? ' (' + esc(e.reason) + ')' : ''}`;
      case 'mark': return `mark <b>${esc(e.label)}</b>`;
      case 'world_state': return `time ${e.tod ?? '?'} · ${esc(e.weather || '')} · border ${e.border ?? '?'} · online ${e.online ?? '?'}`;
      case 'stats': return `tps ${num(e.tps)} · mspt ${num(e.mspt)} · dropped ${e.dropped ?? 0}`;
      default: {
        const skip = new Set(['t', 'k', 'a', 'i', 'g', 'mx', 'mz']);
        return esc(short(Object.entries(e).filter(([k]) => !skip.has(k)).map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' '), 200));
      }
    }
  }
  const kindLabel = (e) => (e.k === 'pickup' && e.gift ? 'gift' : e.k.replace('agent_', 'a·').replace('_', ' '));

  // ------------------------------------------------------------------------------------------------ chat panel
  function chatRow(e, i) {
    const col = S.color[e.a] || 'inherit';
    if (e.k === 'whisper') {
      return `<div class="msg whisper${e.obs ? ' obs' : ''}" data-i="${i}"><span class="mt">${rel(e.t)}</span><span class="txt">` +
        `${e.obs ? '<span class="otag">observer</span>' : ''}<span class="wtag">${esc(e.a)} → ${esc((e.to || []).join(', '))}</span>${esc(e.text)}` +
        `${e.ok === false ? ' <span class="bad">(undelivered)</span>' : ''}</span></div>`;
    }
    if (e.k === 'message_sent') {
      return `<div class="msg agentmsg${e.ch === 'whisper' ? ' whisper' : ''}" data-i="${i}"><span class="mt">${rel(e.t)}</span><span class="txt">` +
        `<span class="atag">agent log</span><span class="who" style="color:${col}">${esc(e.a)}</span> → ${esc(e.to)}: ${esc(e.text)}</span></div>`;
    }
    return `<div class="msg${e.obs ? ' obs' : ''}" data-i="${i}"><span class="mt">${rel(e.t)}</span><span class="txt">` +
      `${e.obs ? '<span class="otag">observer</span>' : ''}<span class="who" style="color:${col}">${esc(e.a)}</span> ${esc(e.text)}</span></div>`;
  }
  function buildChat() {
    const el = $('#chatList');
    el.innerHTML = S.chat.length ? S.chat.map(chatRow).join('') : '<div class="empty">No chat in this run.</div>';
    S.chatShown = -1; S.chatFollow = true; S.chatNow = null;
    applyChatFilter(); updateChat(true);
  }
  function appendChat(fromIdx) {
    const el = $('#chatList');
    if (fromIdx === 0) el.innerHTML = '';
    el.insertAdjacentHTML('beforeend', S.chat.slice(fromIdx).map((e, j) => chatRow(e, fromIdx + j)).join(''));
    applyChatFilter(fromIdx); updateChat(true);
  }
  function applyChatFilter(from = 0) {
    const nodes = $('#chatList').children;
    for (let i = from; i < nodes.length && i < S.chat.length; i++) {
      const e = S.chat[i];
      const to = Array.isArray(e.to) ? e.to : (e.to ? [e.to] : []);
      const ok = S.agentsOn.has(e.a) || to.some((x) => S.agentsOn.has(x)) || !S.agents.includes(e.a);
      nodes[i].classList.toggle('flt', !ok);
    }
  }
  function updateChat(force) {
    const el = $('#chatList'); const nodes = el.children;
    if (!S.chat.length || nodes.length !== S.chat.length) return;
    const n = upper(S.chatT, S.T);
    if (n === S.chatShown && !force) return;
    const old = S.chatShown;
    const lo = force || old < 0 ? 0 : Math.min(old, n), hi = force || old < 0 ? nodes.length : Math.max(old, n);
    for (let i = lo; i < hi; i++) nodes[i].classList.toggle('future', i >= n);
    S.chatShown = n;
    if (S.chatNow) S.chatNow.classList.remove('now');
    S.chatNow = null;
    for (let i = n - 1; i >= 0; i--) if (nodes[i].offsetParent !== null) { S.chatNow = nodes[i]; break; }
    const last = S.chatNow;
    if (last) { last.classList.add('now'); if (S.chatFollow) el.scrollTop = last.offsetTop + last.offsetHeight - el.clientHeight + 4; }
  }

  // ------------------------------------------------------------------------------------------------ events panel
  function updateEvents() {
    const el = $('#evList');
    if (!$('#tab-events').classList.contains('active')) return;
    const n = upper(S.evT, S.T);
    const before = [], after = [];
    for (let i = n - 1, scanned = 0; i >= 0 && before.length < 250 && scanned < 60000; i--, scanned++) if (evPass(S.events[i])) before.push(S.events[i]);
    for (let i = n, scanned = 0; i < S.events.length && after.length < 30 && scanned < 20000; i++, scanned++) if (evPass(S.events[i])) after.push(S.events[i]);
    const key = (before[0] ? before[0].i : -1) + ':' + (after[0] ? after[0].i : -1) + ':' + before.length + ':' + filterSig();
    if (key === S.evKey) return;
    S.evKey = key;
    const row = (e, fut) => `<div class="ev${fut ? ' future' : ''}" data-i="${e.i}"><span class="mt">${rel(e.t)}</span>` +
      `<span class="kind" style="background:${G[e.g].color}">${esc(kindLabel(e))}</span>` +
      `<span class="body">${e.a ? `<span class="who" style="color:${S.color[e.a] || 'inherit'}">${esc(e.a)}</span>` : ''}${describe(e)}</span></div>`;
    const html = before.slice().reverse().map((e) => row(e, false)).join('') + (after.length ? '<div class="ev sep" style="display:block;padding:0"></div>' : '') + after.map((e) => row(e, true)).join('');
    el.innerHTML = html || '<div class="empty">No events match the filters.</div>';
    $('#evCount').textContent = `${S.events.length.toLocaleString()} events · showing the last ${before.length} before the cursor and ${after.length} after`;
    const sep = el.querySelector('.sep');
    el.scrollTop = sep ? sep.offsetTop - el.clientHeight + 30 : el.scrollHeight;
  }
  const filterSig = () => [...S.groupsOn].join(',') + '|' + [...S.agentsOn].join(',') + '|' + S.showObs;

  // ------------------------------------------------------------------------------------------------ lanes
  function buildLanes() {
    const el = $('#lanes');
    el.innerHTML = S.agents.map((a) => `
      <div class="lane" data-a="${esc(a)}">
        <div class="lane-head">
          <div class="lane-title"><span class="sw round" style="background:${S.color[a]}"></span><b title="Follow on the map">${esc(a)}</b>
            <span class="tag dimtag"></span>
            <label title="Show this agent's trail"><input type="checkbox" class="trail" ${S.trailOn[a] ? 'checked' : ''}> trail</label></div>
          <div class="kv"><span class="k">health</span><span class="bar hp"><i></i></span><span class="hpv mono"></span></div>
          <div class="kv"><span class="k">food</span><span class="bar food"><i></i></span><span class="foodv mono"></span></div>
          <div class="kv"><span class="k">progress</span><span class="bar prog"><i></i></span><span class="progv mono"></span></div>
          <div class="kv"><span class="k">action</span><span class="v actv"></span><span></span></div>
          <div class="kv"><span class="k">llm</span><span class="v llmv"></span><span></span></div>
          <div class="inv"></div>
        </div>
        <div class="cards"></div>
      </div>`).join('') || '<div class="empty">No agents.</div>';
    for (const lane of el.querySelectorAll('.lane')) {
      const a = lane.dataset.a;
      lane.querySelector('.lane-title b').addEventListener('click', () => { S.followAgent = a; $('#followSel').value = a; requestDraw(); });
      lane.querySelector('.trail').addEventListener('change', (ev) => { S.trailOn[a] = ev.target.checked; syncTrailBoxes(); requestDraw(); });
      lane.querySelector('.cards').addEventListener('click', (ev) => onCardClick(ev, a));
      lane._last = null;
    }
    applyLaneFilter(); updateLanes(true);
  }
  function applyLaneFilter() { for (const lane of $('#lanes').querySelectorAll('.lane')) lane.classList.toggle('hidden', !S.agentsOn.has(lane.dataset.a)); }
  function stateAt(a, T) { const d = S.ag[a]; if (!d) return null; const i = upper(d.stT, T) - 1; return i >= 0 ? d.st[i] : null; }
  function invAt(a, T) { const d = S.ag[a]; if (!d) return null; const i = upper(d.invT, T) - 1; return i >= 0 ? d.inv[i].inv : null; }
  function updateLanes(force) {
    const T = S.T;
    for (const lane of $('#lanes').querySelectorAll('.lane')) {
      if (lane.classList.contains('hidden') && !force) continue;
      const a = lane.dataset.a, d = S.ag[a] || agentData(a);
      const v = vitalsAt(a, T), st = stateAt(a, T);
      const hp = v ? v.hp : st ? st.hp : null, food = v ? v.food : st ? st.food : null;
      lane.querySelector('.hp i').style.width = hp == null ? '0' : clamp(hp / 20 * 100, 0, 100) + '%';
      lane.querySelector('.hpv').textContent = hp == null ? '–' : num(hp);
      lane.querySelector('.food i').style.width = food == null ? '0' : clamp(food / 20 * 100, 0, 100) + '%';
      lane.querySelector('.foodv').textContent = food == null ? '–' : String(food);
      const q = posAt(a, T);
      lane.querySelector('.dimtag').textContent = q ? (q.stale ? 'not seen ' + fmtDur(q.age) : ({ o: '', n: 'nether', e: 'end' }[q.d] || q.d)) : '';
      // progress towards the stop rule
      const di = upper(d.decT, T); const done = di > 0 ? d.cum[di - 1] : 0, N = S.stop.n;
      lane.querySelector('.prog i').style.width = N ? clamp(done / N * 100, 0, 100) + '%' : '0';
      lane.querySelector('.progv').textContent = N ? `${done}/${N}` : String(done);
      // action
      let act = null;
      const ai = upper(d.actT, T) - 1;
      if (ai >= 0) {
        const e = d.act[ai];
        act = e.k === 'action_start' ? `${e.label} · ${fmtDur(T - e.t)}` : `idle · last ${e.label} ${e.ok ? '✓' : '✗'}`;
      } else if (st) act = st.act || 'idle';
      lane.querySelector('.actv').textContent = act || '–';
      lane.querySelector('.actv').title = act || '';
      // llm latency
      const li = upper(d.llmT, T);
      if (li > 0) {
        const last = d.llm[li - 1]; const recent = d.llm.slice(Math.max(0, li - 20), li).map((e) => e.lat).filter((x) => x != null);
        const mean = recent.length ? recent.reduce((x, y) => x + y, 0) / recent.length : null;
        lane.querySelector('.llmv').textContent = `last ${num(last.lat, 1)} s · avg20 ${num(mean, 1)} s · ${li} calls`;
      } else lane.querySelector('.llmv').textContent = '–';
      // inventory
      const inv = invAt(a, T);
      const invKey = inv ? JSON.stringify(inv) : '';
      if (invKey !== lane._inv) {
        lane._inv = invKey;
        const items = Object.entries(inv || {}).sort((x, y) => y[1] - x[1]);
        lane.querySelector('.inv').innerHTML = items.slice(0, 14).map(([k, n]) => `<span title="${esc(k)}">${esc(k.replace(/_/g, ' '))} ×${n}</span>`).join('') +
          (items.length > 14 ? `<span>+${items.length - 14} more</span>` : '');
        lane.querySelector('.inv').title = items.map(([k, n]) => `${k} ×${n}`).join('\n');
      }
      // decision cards
      if (di !== lane._last || force) { lane._last = di; renderCards(lane, a, d, di); }
    }
  }
  function renderCards(lane, a, d, di) {
    const out = [];
    for (let i = di - 1; i >= Math.max(0, di - 8); i--) {
      const e = d.dec[i]; const next = d.dec[i + 1];
      const ri = lower(d.resT, e.t); const res = ri < d.res.length && (!next || d.res[ri].t < next.t) ? d.res[ri] : null;
      let llm = null, best = 10001;
      for (let j = Math.max(0, lower(d.llmT, e.t - 10000)); j < d.llm.length && d.llm[j].t <= e.t + 10000; j++) {
        const dd = Math.abs(d.llm[j].t - e.t); if (dd < best) { best = dd; llm = d.llm[j]; }
      }
      out.push(`<div class="card${i === di - 1 ? ' cur' : ''}${e._open ? ' open' : ''}" data-i="${i}">
        <div class="card-h"><span class="cmd">${esc(e.cmd || (e.empty ? '(empty)' : '(none)'))}</span>
          ${e.empty ? '<span class="badge muted">empty</span>' : ''}${e.pe ? `<span class="badge bad" title="${esc(e.pe)}">parse error</span>` : ''}${e.nx ? '<span class="badge bad">unknown</span>' : ''}
          <span class="ct" title="${wall(e.t)}">${rel(e.t)}</span></div>
        ${Array.isArray(e.args) && e.args.length ? `<div class="args">${esc(fmtArgs(e.args))}</div>` : ''}
        ${e.pre ? `<div class="pre">${esc(e.pre)}</div>` : ''}
        ${e.reply ? `<div class="reply" title="click to expand">${esc(e.reply)}${e.rt && !e._full ? '…' : ''}</div>` : ''}
        ${res ? `<div class="res">→ ${esc(res.res || '')}</div>` : ''}
        <div class="foot">${llm ? `<span>llm ${num(llm.lat, 1)} s</span><span>${llm.pt ?? '?'}→${llm.ct ?? '?'} tok</span>` : ''}<span>#${S.ag[a].cum[i]}</span></div>
      </div>`);
    }
    lane.querySelector('.cards').innerHTML = out.join('') || '<div class="empty small">No decisions yet.</div>';
  }
  async function onCardClick(ev, a) {
    const card = ev.target.closest('.card'); if (!card) return;
    const d = S.ag[a]; const e = d.dec[+card.dataset.i]; if (!e) return;
    if (ev.target.closest('.reply, .pre, .res')) {
      e._open = !e._open; card.classList.toggle('open', e._open);
      if (e._open && e.rt && !e._full) {
        try {
          const full = await api(`/api/run/${enc(S.id)}/decision?a=${enc(a)}&t=${e.t}`);
          const pre = full.pre_text && full.pre_text.trim() ? full.pre_text : null;
          e.pre = pre; e.reply = pre && full.reply && full.reply.startsWith(pre) ? full.reply.slice(pre.length) : full.reply; e._full = true;
          const lane = card.closest('.lane'); renderCards(lane, a, d, lane._last);
        } catch (err) { toast('Could not load the full reply: ' + err.message); }
      }
      return;
    }
    setT(e.t);
  }

  // ------------------------------------------------------------------------------------------------ filters panel
  function buildFilters() {
    $('#layerBox').innerHTML = LAYERS.map(([id, label]) => `<label><input type="checkbox" data-layer="${id}" ${S.layers[id] ? 'checked' : ''}> ${esc(label)}</label>`).join('');
    const counts = {};
    for (const g of GROUPS) counts[g[0]] = (S.byGroup[g[0]] || []).length;
    $('#groupBox').innerHTML = GROUPS.map(([id, label, color]) => `<label><input type="checkbox" data-group="${id}" ${S.groupsOn.has(id) ? 'checked' : ''}>` +
      `<span class="sw" style="background:${color}"></span>${esc(label)}<span class="n">${counts[id] ? counts[id].toLocaleString() : ''}</span></label>`).join('');
    $('#agentBox').innerHTML = S.agents.map((a) => `<label><input type="checkbox" data-agent="${esc(a)}" ${S.agentsOn.has(a) ? 'checked' : ''}>` +
      `<span class="sw round" style="background:${S.color[a]}"></span>${esc(a)}` +
      `<span class="n"><input type="checkbox" data-trail="${esc(a)}" title="trail" ${S.trailOn[a] ? 'checked' : ''}> trail</span></label>`).join('');
    $('#showObs').checked = S.showObs;
  }
  function syncTrailBoxes() {
    for (const cb of document.querySelectorAll('[data-trail]')) cb.checked = !!S.trailOn[cb.dataset.trail];
    for (const lane of document.querySelectorAll('.lane')) { const cb = lane.querySelector('.trail'); if (cb) cb.checked = !!S.trailOn[lane.dataset.a]; }
  }
  function filtersChanged() {
    applyChatFilter(); updateChat(true); applyLaneFilter(); S.evKey = null; schedulePanels(); requestDraw(); drawTicks();
  }
  $('#tab-filters').addEventListener('change', (ev) => {
    const t = ev.target;
    if (t.dataset.layer) {
      S.layers[t.dataset.layer] = t.checked; store.set('layer.' + t.dataset.layer, t.checked);
      if (t.dataset.layer === 'mapAtT') { S.atT = null; if (t.checked) scheduleMapAtT(); }
      requestDraw();
    } else if (t.dataset.group) { t.checked ? S.groupsOn.add(t.dataset.group) : S.groupsOn.delete(t.dataset.group); filtersChanged(); }
    else if (t.dataset.agent) { t.checked ? S.agentsOn.add(t.dataset.agent) : S.agentsOn.delete(t.dataset.agent); filtersChanged(); }
    else if (t.dataset.trail) { S.trailOn[t.dataset.trail] = t.checked; syncTrailBoxes(); requestDraw(); }
    else if (t.id === 'showObs') { S.showObs = t.checked; filtersChanged(); }
    else if (t.id === 'trailSpan') { S.trailSpan = +t.value; requestDraw(); }
    else if (t.id === 'markerSpan') { S.markerSpan = +t.value; requestDraw(); }
  });
  $('#tab-filters').addEventListener('click', (ev) => {
    const t = ev.target; const which = t.dataset.all || t.dataset.none; if (!which) return;
    const on = !!t.dataset.all;
    if (which === 'groups') S.groupsOn = new Set(on ? GROUPS.map((g) => g[0]) : []);
    else S.agentsOn = new Set(on ? S.agents : []);
    buildFilters(); filtersChanged();
  });
  // label clicks on the nested trail checkbox must not toggle the agent checkbox
  $('#agentBox').addEventListener('click', (ev) => { if (ev.target.dataset.trail) ev.stopPropagation(); }, true);

  // ------------------------------------------------------------------------------------------------ timeline
  const slider = $('#slider');
  function setT(T, opt = {}) {
    if (!S.id) return;
    S.T = clamp(T, S.t0, S.t1);
    if (S.live && !opt.fromPlay && !opt.live) S.followNow = S.T >= S.t1 - 1500;
    slider.value = String(Math.round(S.T - S.t0));
    $('#clock').innerHTML = `<b>${rel(S.T)}</b> / ${fmtDur(S.t1 - S.t0)} <span class="muted">${wall(S.T)}</span>`;
    ensureChunks(); requestDraw(); schedulePanels(); scheduleMapAtT();
    if (!S.playing) { clearTimeout(setT.h); setT.h = setTimeout(writeHash, 400); }
  }
  let panelTimer = 0;
  function schedulePanels() {
    if (panelTimer) return;
    panelTimer = setTimeout(() => { panelTimer = 0; updateChat(); updateEvents(); updateLanes(); }, S.playing ? 120 : 16);
  }
  function setPlaying(on) {
    S.playing = on; S.lastFrame = 0;
    $('#playBtn').textContent = on ? '❚❚' : '▶';
    if (on && !S.live && S.T >= S.t1 - 10) setT(S.t0);
    if (on) { if (!S.raf) S.raf = requestAnimationFrame(frame); } else writeHash();
  }
  function setSpeed(v) {
    S.speed = v; store.set('speed', v);
    for (const b of document.querySelectorAll('#speeds button')) b.classList.toggle('active', +b.dataset.speed === v);
  }
  slider.addEventListener('input', () => setT(S.t0 + +slider.value));
  function togglePlay() {
    const on = !S.playing;
    if (S.live) S.followNow = on && S.T >= S.t1 - 3000;
    setPlaying(on);
  }
  $('#playBtn').addEventListener('click', togglePlay);
  $('#speeds').addEventListener('click', (ev) => { const b = ev.target.closest('button'); if (b) setSpeed(+b.dataset.speed); });

  function drawTicks() {
    const cv = $('#ticks'); const r = cv.getBoundingClientRect(); const dpr = window.devicePixelRatio || 1;
    cv.width = Math.max(1, Math.round(r.width * dpr)); cv.height = Math.max(1, Math.round(r.height * dpr));
    const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, r.width, r.height);
    if (!S.id || !S.summary || !S.events) return;
    const span = Math.max(1, S.t1 - S.t0), Wd = r.width, H = r.height;
    const X = (t) => ((t - S.t0) / span) * (Wd - 3) + 1.5;
    // decision density (filtered agents)
    const bins = new Float32Array(Math.max(1, Math.floor(Wd)));
    for (const e of S.byGroup.decision || []) if (S.agentsOn.has(e.a)) { const b = Math.floor(X(e.t)); if (b >= 0 && b < bins.length) bins[b]++; }
    let mx = 0; for (const v of bins) mx = Math.max(mx, v);
    if (mx) {
      c.fillStyle = G.decision.color; c.globalAlpha = 0.25;
      for (let i = 0; i < bins.length; i++) if (bins[i]) { const h = (bins[i] / mx) * H * 0.55; c.fillRect(i, H - h, 1, h); }
      c.globalAlpha = 1;
    }
    const rows = [['death', 0], ['gift', 0], ['whisper', 1], ['chat', 1], ['container', 2], ['session', 2]];
    for (const [g, row] of rows) {
      if (!S.groupsOn.has(g) && g !== 'death') continue;
      c.fillStyle = G[g].color;
      let lastX = -2;
      for (const e of S.byGroup[g] || []) {
        if (g === 'session' && e.k !== 'mark') continue;
        if (!agentPass(e) || (e.obs && !S.showObs)) continue;
        const x = Math.round(X(e.t)); if (x === lastX) continue; lastX = x;
        c.fillRect(x, row * (H / 3) + 1, g === 'death' ? 2 : 1, H / 3 - 2);
      }
    }
    const tStop = S.meta && S.meta.t_stop_begin ? S.meta.t_stop_begin * 1000 : null;
    if (tStop && tStop > S.t0 && tStop < S.t1) { c.fillStyle = S.css.bad || '#e5534b'; c.fillRect(X(tStop), 0, 1, H); }
  }
  function buildJump() {
    const opts = [['any', 'Any shown event'], ...GROUPS.filter((g) => (S.byGroup[g[0]] || []).length).map((g) => [g[0], g[1]])];
    const sel = $('#jumpSel'); const cur = sel.value || store.get('jump', 'decision');
    sel.innerHTML = opts.map(([id, l]) => `<option value="${id}">${esc(l)}</option>`).join('');
    sel.value = opts.some((o) => o[0] === cur) ? cur : 'any';
  }
  function jump(dir) {
    const g = $('#jumpSel').value; store.set('jump', g);
    const list = g === 'any' ? S.events : (S.byGroup[g] || []);
    const ts = g === 'any' ? S.evT : S.byGroupT[g];
    const pass = (e) => (g === 'any' ? evPass(e) : (!(e.obs && !S.showObs) && agentPass(e)));
    if (dir > 0) { for (let i = upper(ts, S.T + 1); i < list.length; i++) if (pass(list[i])) { setT(list[i].t); flash(list[i]); return; } }
    else { for (let i = lower(ts, S.T - 1) - 1; i >= 0; i--) if (pass(list[i])) { setT(list[i].t); flash(list[i]); return; } }
    toast(dir > 0 ? 'No later event of that type.' : 'No earlier event of that type.', 2000);
  }
  function flash(e) {
    if (e.mx != null && (e.d || 'o') === S.dim) {
      S.highlight = [e.mx, e.mz]; clearTimeout(flash.h); flash.h = setTimeout(() => { S.highlight = null; requestDraw(); }, 1500);
    }
  }
  $('#prevBtn').addEventListener('click', () => jump(-1));
  $('#nextBtn').addEventListener('click', () => jump(1));

  // ------------------------------------------------------------------------------------------------ live mode
  function startLive() {
    S.live = true; S.followNow = true; $('#liveBtn').classList.add('on');
    const token = ++S.liveToken;
    setT(S.t1, { live: true }); setPlaying(true);
    pollLive(token);
  }
  function stopLive() {
    S.live = false; S.liveToken++; clearTimeout(S.liveTimer); $('#liveBtn').classList.remove('on'); $('#liveStatus').textContent = '';
  }
  async function pollLive(token) {
    if (!S.live || token !== S.liveToken) return;
    let delay = 1000;
    try {
      const r = await api(`/api/run/${enc(S.id)}/live?norm=1&lines=0&cursor=${enc(JSON.stringify(S.cursor))}`);
      if (token !== S.liveToken) return;
      S.cursor = r.cursor;
      const n = applyLive(r.norm || {});
      if (r.more) delay = 30;
      const lag = (r.now - S.t1) / 1000;
      $('#liveStatus').textContent = `live · +${n} · data ${lag < 2 ? 'current' : num(lag, 0) + ' s old'}`;
    } catch (e) {
      delay = 3000; $('#liveStatus').textContent = 'live · ' + e.message;
    }
    S.liveTimer = setTimeout(() => pollLive(token), delay);
  }
  function applyLive(norm) {
    let maxT = S.t1, n = 0;
    const seen = new Set(S.agents);
    const win = norm.win || {};
    for (const [name, cols] of Object.entries(win.pos || {})) {
      if (!cols.t.length) continue;
      if (!S.summary.observers || !S.summary.observers.includes(name)) seen.add(name);
      let start = 0;
      for (let i = 1; i <= cols.t.length; i++) {
        if (i === cols.t.length || chunkKey(cols.t[i]) !== chunkKey(cols.t[start])) {
          const c = getChunk(chunkKey(cols.t[start]), true);
          const part = {}; for (const key of ['t', 'd', 'x', 'y', 'z', 'yaw', 'f']) part[key] = (cols[key] || []).slice(start, i);
          mergeWin(c, { pos: { [name]: part } });
          start = i;
        }
      }
      appendTrack(name, cols);
      maxT = Math.max(maxT, cols.t[cols.t.length - 1]); n += cols.t.length;
    }
    for (const key of ['mobs', 'items', 'vitals']) {
      for (const r of win[key] || []) { mergeWin(getChunk(chunkKey(r[0]), true), { [key]: [r] }); maxT = Math.max(maxT, r[0]); n++; }
    }
    for (const tl of norm.tiles || []) { putTile(tl, S.tiles, S.regions); n++; }
    const evs = norm.events || [];
    if (evs.length) {
      n += evs.length;
      const lastT = S.events.length ? S.events[S.events.length - 1].t : -Infinity;
      const chatBefore = S.chat.length;
      for (const e of evs) { S.events.push(e); maxT = Math.max(maxT, e.t); if (e.a && !S.agents.includes(e.a) && /^agent_/.test(e.a)) seen.add(e.a); }
      const inOrder = evs[0].t >= lastT;
      if (!inOrder) S.events.sort((a, b) => a.t - b.t);
      indexEvents();
      if (inOrder && S.chat.length > chatBefore) appendChat(chatBefore); else if (S.chat.length !== chatBefore) buildChat();
      S.evKey = null;
      if (evs.some((e) => e.k === 'stream_end')) $('#liveStatus').textContent = 'stream ended';
    }
    if (seen.size !== S.agents.length) { setAgents([...seen].sort()); buildFilters(); buildLanes(); }
    if (maxT > S.t1) {
      S.t1 = maxT; slider.max = String(S.t1 - S.t0);
      if (S.followNow && !S.playing) setPlaying(true);
      drawTicksThrottled();
    }
    if (n) { schedulePanels(); requestDraw(); }
    return n;
  }
  let ticksTimer = 0;
  function drawTicksThrottled() { if (!ticksTimer) ticksTimer = setTimeout(() => { ticksTimer = 0; drawTicks(); renderRunInfo(); }, 2000); }
  $('#liveBtn').addEventListener('click', () => { if (S.live) { stopLive(); setPlaying(false); } else if (S.id) startLive(); });

  // ------------------------------------------------------------------------------------------------ misc wiring
  for (const b of document.querySelectorAll('.tabs button')) {
    b.addEventListener('click', () => {
      for (const x of document.querySelectorAll('.tabs button')) x.classList.toggle('active', x === b);
      for (const t of document.querySelectorAll('.tab')) t.classList.toggle('active', t.id === 'tab-' + b.dataset.tab);
      store.set('tab', b.dataset.tab); S.evKey = null; schedulePanels(); updateChat(true);
    });
  }
  const rowClick = (sel, list) => $(sel).addEventListener('click', (ev) => {
    const row = ev.target.closest('[data-i]'); if (!row) return;
    const e = list()[+row.dataset.i]; if (e) { setT(e.t); flash(e); }
  });
  rowClick('#chatList', () => S.chat);
  rowClick('#evList', () => S.events);
  $('#evList').addEventListener('mouseover', (ev) => {
    const row = ev.target.closest('[data-i]'); const e = row && S.events[+row.dataset.i];
    S.highlight = e && e.mx != null && (e.d || 'o') === S.dim ? [e.mx, e.mz] : null; requestDraw();
  });
  $('#evList').addEventListener('mouseleave', () => { S.highlight = null; requestDraw(); });
  $('#chatList').addEventListener('scroll', () => {
    const el = $('#chatList'); S.chatFollow = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  });
  $('#chatObs').addEventListener('change', (ev) => { $('#chatList').classList.toggle('show-obs', ev.target.checked); updateChat(true); });
  $('#chatFuture').addEventListener('change', (ev) => { $('#chatList').classList.toggle('show-future', ev.target.checked); updateChat(true); });
  $('#chatAgentMsgs').addEventListener('change', (ev) => { $('#chatList').classList.toggle('show-agentmsg', ev.target.checked); updateChat(true); });
  $('#runSel').addEventListener('change', (ev) => { if (ev.target.value) openRun(ev.target.value); });
  $('#zoomIn').addEventListener('click', () => zoomAt(1.5, CW / 2, CH / 2));
  $('#zoomOut').addEventListener('click', () => zoomAt(1 / 1.5, CW / 2, CH / 2));
  $('#fitBtn').addEventListener('click', () => { S.followAgent = ''; $('#followSel').value = ''; fitView(); });
  $('#dimSel').addEventListener('change', (ev) => { S.dim = ev.target.value; S.followAgent = ''; $('#followSel').value = ''; fitView(); });
  $('#followSel').addEventListener('change', (ev) => { S.followAgent = ev.target.value; requestDraw(); });
  $('#themeBtn').addEventListener('click', () => {
    const cur = store.get('theme', 'auto'); const nx = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
    store.set('theme', nx); applyTheme(nx);
  });
  (() => {   // lanes splitter
    const split = $('#split'); let start = null;
    const setH = (h) => { document.documentElement.style.setProperty('--lanes-h', clamp(h, 80, window.innerHeight - 220) + 'px'); };
    const saved = store.get('lanesH', null); if (saved) setH(saved);
    split.addEventListener('pointerdown', (ev) => { start = { y: ev.clientY, h: $('#lanes').getBoundingClientRect().height }; split.setPointerCapture(ev.pointerId); });
    split.addEventListener('pointermove', (ev) => { if (start) setH(start.h - (ev.clientY - start.y)); });
    split.addEventListener('pointerup', () => { if (start) store.set('lanesH', $('#lanes').getBoundingClientRect().height); start = null; });
  })();
  document.addEventListener('keydown', (ev) => {
    if (ev.target.closest('input[type=text], select, textarea') || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (ev.target === slider && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) return;
    const step = ev.shiftKey ? 60000 : 5000;
    switch (ev.key) {
      case ' ': ev.preventDefault(); togglePlay(); break;
      case 'ArrowLeft': setT(S.T - step); break;
      case 'ArrowRight': setT(S.T + step); break;
      case '[': jump(-1); break;
      case ']': jump(1); break;
      case 'f': case 'F': $('#fitBtn').click(); break;
      case 'l': case 'L': $('#liveBtn').click(); break;
      case '+': case '=': zoomAt(1.5, CW / 2, CH / 2); break;
      case '-': zoomAt(1 / 1.5, CW / 2, CH / 2); break;
      default: return;
    }
  });
  new ResizeObserver(() => { resizeCanvas(); drawTicks(); }).observe($('#mapWrap'));
  new ResizeObserver(() => drawTicks()).observe($('#sliderWrap'));

  // ------------------------------------------------------------------------------------------------ boot
  async function boot() {
    applyTheme(store.get('theme', 'auto'));
    setSpeed(S.speed);
    const tab = store.get('tab', 'chat'); const tb = document.querySelector(`.tabs button[data-tab="${tab}"]`); if (tb) tb.click();
    resizeCanvas();
    try {
      const runs = await loadRuns();
      if (!runs.length) { showLoading('No runs found under the --root folder.'); $('.spinner').hidden = true; return; }
      const h = hashParams();
      const pick = (h.run && runs.find((r) => r.id === h.run)) || runs.find((r) => r.live) || runs[0];
      await openRun(pick.id, h.run === pick.id ? h.t : null);
    } catch (e) {
      toast('Could not reach the viewer server: ' + e.message, 15000);
    }
  }
  window.addEventListener('hashchange', () => {
    const h = hashParams();
    if (h.run && h.run !== S.id && S.runs.some((r) => r.id === h.run)) openRun(h.run, h.t);
    else if (h.t != null && S.id && Math.abs(S.t0 + h.t * 1000 - S.T) > 1500) setT(S.t0 + h.t * 1000);
  });
  window.mcrec = { S, setT, openRun, posAt };   // for debugging from the console
  boot();
})();
