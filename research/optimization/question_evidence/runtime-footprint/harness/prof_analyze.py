#!/usr/bin/env python3
"""Aggregate V8 .cpuprofile files: self time by package / source file / function, and inclusive time for key roots."""
import json, re, sys
from collections import defaultdict
from pathlib import Path


def pkg_of(url):
    if not url:
        return None
    m = re.search(r"node_modules/((?:@[^/]+/)?[^/]+)/(.*)", url)
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"/(src/.*)$", url)
    if m:
        return "mindcraft", m.group(1)
    if url.startswith("node:"):
        return "node-core", url
    return "other", url


def analyze(files, top=25):
    self_pkg = defaultdict(float)
    self_file = defaultdict(float)
    self_fn = defaultdict(float)
    incl_pkg_src = defaultdict(float)  # inclusive time attributed to the first mindcraft frame on the stack (who asked)
    total = 0.0
    idle = 0.0
    for f in files:
        p = json.loads(Path(f).read_text())
        nodes = {n["id"]: n for n in p["nodes"]}
        parent = {}
        for n in p["nodes"]:
            for c in n.get("children", []):
                parent[c] = n["id"]
        # sample counts * interval
        dts = p.get("timeDeltas", [])
        samples = p.get("samples", [])
        cnt = defaultdict(float)
        for sid, dt in zip(samples, dts):
            cnt[sid] += dt / 1000.0  # ms
        for nid, ms in cnt.items():
            n = nodes[nid]
            cf = n["callFrame"]
            name = cf.get("functionName") or "(anon)"
            url = cf.get("url", "")
            if name in ("(idle)",):
                idle += ms
                continue
            total += ms
            if name in ("(program)", "(garbage collector)"):
                self_pkg[name] += ms
                self_fn[name] += ms
                continue
            po = pkg_of(url)
            pk = po[0] if po else "(native/builtin)"
            self_pkg[pk] += ms
            self_file[(pk, po[1] if po else "")] += ms
            self_fn[(name, pk, (po[1] if po else "").split("/")[-1], cf.get("lineNumber"))] += ms
            # walk up to the nearest mindcraft frame (or a mineflayer plugin) for attribution
            cur = nid
            attrib = None
            while cur in parent:
                cf2 = nodes[cur]["callFrame"]
                po2 = pkg_of(cf2.get("url", ""))
                if po2 and po2[0] == "mindcraft":
                    attrib = po2[1] + ":" + (cf2.get("functionName") or "(anon)")
                    break
                cur = parent[cur]
            incl_pkg_src[attrib or "(no mindcraft frame: library/event-driven)"] += ms
    return total, idle, self_pkg, self_file, self_fn, incl_pkg_src


if __name__ == "__main__":
    files = sys.argv[1:]
    total, idle, sp, sf, sfn, inc = analyze(files)
    print(f"profiles: {len(files)}  busy ms: {total:.0f}  idle ms: {idle:.0f}  busy share: {total/(total+idle):.3f}")
    print("\n== self time by package ==")
    for k, v in sorted(sp.items(), key=lambda x: -x[1])[:20]:
        print(f"{v/total*100:6.1f}%  {k}")
    print("\n== self time by file ==")
    for k, v in sorted(sf.items(), key=lambda x: -x[1])[:25]:
        print(f"{v/total*100:6.1f}%  {k[0]}  {k[1]}")
    print("\n== self time by function ==")
    for k, v in sorted(sfn.items(), key=lambda x: -x[1])[:30]:
        print(f"{v/total*100:6.1f}%  {k}")
    print("\n== time attributed to nearest mindcraft caller ==")
    for k, v in sorted(inc.items(), key=lambda x: -x[1])[:25]:
        print(f"{v/total*100:6.1f}%  {k}")
