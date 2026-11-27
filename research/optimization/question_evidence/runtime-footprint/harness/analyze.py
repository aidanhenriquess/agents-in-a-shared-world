#!/usr/bin/env python3
"""Summarize footprint runs: per-agent CPU (% of one core, from ps cputime deltas), RSS, MindServer, Paper, MSPT."""
import csv, json, re, statistics as st, sys
from collections import defaultdict
from pathlib import Path

O = Path(__file__).resolve().parent


def summarize(run: Path):
    meta = json.loads((run / "meta.json").read_text())
    t0, t1 = meta.get("t_measure_start"), meta.get("t_measure_end")
    rows = defaultdict(list)  # (role,name,pid) -> [(t,cpu,rss)]
    with open(run / "proc.csv") as f:
        for r in csv.DictReader(f):
            rows[(r["role"], r["name"], r["pid"])].append((float(r["t"]), float(r["cpu_s"]), int(r["rss_b"])))
    agent_rates, agent_rss, agent_rss_max = [], [], []
    by_name = defaultdict(list)
    res = {"name": run.name, "n": meta["n"], "status": meta.get("status")}
    restarts = 0
    for (role, name, pid), v in rows.items():
        win = [x for x in v if t0 <= x[0] <= t1]
        if len(win) < 2:
            continue
        dt = win[-1][0] - win[0][0]
        rate = (win[-1][1] - win[0][1]) / dt * 100  # % of one core
        rss = st.median(x[2] for x in win) / 2**20
        rssmax = max(x[2] for x in win) / 2**20
        if role == "agent":
            by_name[name].append((dt, rate, rss, rssmax))
        elif role == "mindserver":
            res["mindserver_cpu_pct"] = round(rate, 2); res["mindserver_rss_mb"] = round(rss)
        elif role == "paper":
            res["paper_cpu_pct"] = round(rate, 1); res["paper_rss_mb"] = round(rss); res["paper_rss_max_mb"] = round(rssmax)
    # total agent CPU over the window, including restarted processes' startup work
    tot_cpu, wlen = 0.0, None
    rss_by_t = defaultdict(int)
    for (role, name, pid), v in rows.items():
        if role != "agent":
            continue
        win = [x for x in v if t0 <= x[0] <= t1]
        if not win:
            continue
        before = [x for x in v if x[0] < t0]
        start_cpu = win[0][1] if before else 0.0
        tot_cpu += win[-1][1] - start_cpu
        for x in win:
            rss_by_t[round(x[0])] += x[2]
    ts = sorted({round(x[0]) for v in rows.values() for x in v if t0 <= x[0] <= t1})
    if ts:
        wlen = ts[-1] - ts[0]
        res["agents_cpu_total_pct"] = round(tot_cpu / wlen * 100, 1)
        res["agents_cpu_total_per_agent_pct"] = round(tot_cpu / wlen * 100 / meta["n"], 2)
        res["agents_rss_sum_mb_med"] = round(st.median(rss_by_t.values()) / 2**20)
    for name, segs in by_name.items():
        restarts += len(segs) - 1
        seg = max(segs, key=lambda s: s[0])  # longest-lived process in the window
        agent_rates.append(seg[1]); agent_rss.append(seg[2]); agent_rss_max.append(seg[3])
    if agent_rates:
        res["agents_seen"] = len(agent_rates)
        res["agent_cpu_pct_mean"] = round(st.mean(agent_rates), 2)
        res["agent_cpu_pct_sum"] = round(sum(agent_rates), 1)
        res["agent_rss_mb_mean"] = round(st.mean(agent_rss))
        res["agent_rss_mb_max"] = round(max(agent_rss_max))
        res["agent_proc_restarts"] = restarts
    # startup cost: cpu at first sample where the agent is seen vs ~60s later handled in fp
    # tps
    ms = []
    try:
        with open(run / "server_tps.csv") as f:
            for r in csv.DictReader(f):
                if t0 <= float(r["t_wall"]) <= t1 and r.get("mspt_med_10s"):
                    ms.append((float(r["mspt_med_10s"]), float(r["mspt_p95_10s"]), float(r["mspt_max_10s"]), float(r["tps_10s"])))
    except FileNotFoundError:
        pass
    if ms:
        res["mspt_med"] = round(st.median(m[0] for m in ms), 2)
        res["mspt_p95_med"] = round(st.median(m[1] for m in ms), 2)
        res["mspt_max"] = round(max(m[2] for m in ms), 1)
        res["tps_min"] = round(min(m[3] for m in ms), 2)
    # paper heap (G1 used after collections is noisy; take median 'used')
    try:
        heaps = json.loads((run / "heap_info.json").read_text())
        used = []
        for h in heaps:
            if t0 <= h["t"] <= t1:
                m = re.search(r"used (\d+)K", h["out"])
                if m:
                    used.append(int(m.group(1)) / 1024)
        if used:
            res["paper_heap_used_mb_med"] = round(st.median(used))
    except FileNotFoundError:
        pass
    # agent-internal samples
    fp = run / "fp"
    cols, ents, pkts, pbytes, heap, ext, elp99 = [], [], [], [], [], [], []
    top = defaultdict(int)
    if fp.exists():
        for f in fp.glob("*.mem.jsonl"):
            for l in f.read_text().splitlines():
                d = json.loads(l)
                tw = meta["t_mind_start"] + d["t"]  # approx (process start ~ mind start)
                if not (t0 <= tw <= t1):
                    continue
                if d.get("columns") is not None:
                    cols.append(d["columns"]); ents.append(d["entities"])
                pkts.append(d["packets"] / 10); pbytes.append(d["packet_bytes"] / 10)
                heap.append(d["heapUsed"] / 2**20); ext.append(d["external"] / 2**20); elp99.append(d["el_delay_p99_ms"])
                for k, v in d["top_packets"]:
                    top[k] += v
    if cols:
        res["columns_med"] = st.median(cols); res["entities_med"] = st.median(ents)
    if pkts:
        res["packets_per_s_med"] = round(st.median(pkts)); res["kB_per_s_med"] = round(st.median(pbytes) / 1024, 1)
        res["heapUsed_mb_med"] = round(st.median(heap)); res["external_mb_med"] = round(st.median(ext))
        res["el_p99_ms_med"] = round(st.median(elp99), 1)
        res["top_packets"] = sorted(top.items(), key=lambda x: -x[1])[:6]
    # decisions
    dec, calls = 0, 0
    mdir = run / "mindcraft"
    if mdir.exists():
        for f in mdir.glob("agent_*.jsonl"):
            for l in f.read_text().splitlines():
                try:
                    d = json.loads(l)
                except Exception:
                    continue
                if not (t0 <= d["t_wall"] <= t1):
                    continue
                if d["event"] == "decision":
                    dec += 1
                if d["event"] == "llm_call":
                    calls += 1
    res["decisions_in_window"] = dec
    res["llm_calls_in_window"] = calls
    return res


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(p.name for p in (O / "runs").iterdir())
    out = [summarize(O / "runs" / n) for n in names]
    for r in out:
        print(json.dumps(r))
