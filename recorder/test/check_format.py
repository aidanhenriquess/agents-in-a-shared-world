#!/usr/bin/env python3
"""Compare a recorder output folder with fixtures/sample_run/recorder (the viewer/runner contract). Stdlib only.

    python3 recorder/test/check_format.py <run_dir>/recorder

For every record type present in both: every key of the fixture record must exist in ours with the same JSON
shape (object/array/string/number/bool; null in either side is accepted). Also validates item strings, pos rows,
tile sizes and recorder_status keys.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "sample_run" / "recorder"
ITEM = re.compile(r"^[a-z0-9_./]+:\d+(@\d+)?(#[0-9a-f]{8})?$")


def shape(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "arr"
    return "obj"


def load(p: Path):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def first_by_type(recs):
    out = {}
    for r in recs:
        out.setdefault(r["type"], []).append(r)
    return out


def main() -> int:
    ours_dir = Path(sys.argv[1])
    fx = first_by_type(load(FIX / "events.jsonl"))
    ours = first_by_type(load(ours_dir / "events.jsonl"))
    problems, compared = [], []
    for typ, frecs in fx.items():
        if typ not in ours:
            continue
        compared.append(typ)
        fkeys = {}
        for fr in frecs:
            for k, v in fr.items():
                if shape(v) is not None:
                    fkeys.setdefault(k, shape(v))
        common = set.intersection(*(set(fr) for fr in frecs))  # keys every fixture record of this type has
        for r in ours[typ]:
            for k in common:
                if k not in r:
                    problems.append(f"{typ}: missing key {k}")
            for k, sh in fkeys.items():
                if k in r and r[k] is not None and shape(r[k]) != sh:
                    problems.append(f"{typ}.{k}: shape {shape(r[k])} != fixture {sh}")
    # field-level checks
    for r in ours.get("pos", []):
        for name, row in r["players"].items():
            if not (len(row) == 7 and row[0] in ("o", "n", "e") and isinstance(row[6], int)):
                problems.append(f"pos row {name}: {row}")
    for typ in ("inv", "inv_full"):
        for r in ours.get(typ, []):
            for slot, it in r["slots"]:
                if not isinstance(slot, int) or (it is not None and not ITEM.match(it)):
                    problems.append(f"{typ} slot {slot} {it}")
    for typ, key in (("drop", "item"), ("pickup", "item"), ("craft", "item"), ("consume", "item"), ("furnace_take", "item")):
        for r in ours.get(typ, []):
            if r.get(key) is not None and not ITEM.match(r[key]):
                problems.append(f"{typ}.{key} = {r[key]}")
    for r in ours.get("death", []):
        for it in r["drops"]:
            if not ITEM.match(it):
                problems.append(f"death drop {it}")
    for r in ours.get("container_close", []):
        for m in (r["diff"], r["self_diff"]):
            if not all(isinstance(v, int) for v in m.values()):
                problems.append(f"container diff values {m}")
    if any(set(r) & {"etype"} and r["type"] not in ("mob_seen",) for r in sum(ours.values(), [])):
        problems.append("etype outside mob_seen")
    tiles_p = ours_dir / "map_tiles.jsonl"
    ntiles = 0
    if tiles_p.exists():
        ft = load(FIX / "map_tiles.jsonl")[0]
        for t in load(tiles_p):
            ntiles += 1
            if set(ft) - set(t):
                problems.append(f"tile missing {set(ft) - set(t)}")
            sizes = tuple(len(base64.b64decode(t[k])) for k in ("rgb", "h", "top"))
            if sizes != (768, 512, 256):
                problems.append(f"tile sizes {sizes}")
            top = base64.b64decode(t["top"])
            if max(top) >= len(t["pal"]):
                problems.append("tile top index outside pal")
    st = json.loads((ours_dir / "recorder_status.json").read_text())
    for k in ("written", "dropped", "errors", "listener_errors"):
        if k not in st:
            problems.append(f"recorder_status missing {k}")
    res = {"compared_types": sorted(compared), "our_types_not_in_fixture": sorted(set(ours) - set(fx)),
           "tiles_checked": ntiles, "problems": sorted(set(problems))[:50], "ok": not problems}
    print(json.dumps(res, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
