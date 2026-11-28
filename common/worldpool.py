"""Shared helpers for the world pool (setup/make_world_pool.py) and the world runner (stage_w/run_world.py).

- Seeds: 64-bit signed longs. Python keeps ints; every file we write holds them as JSON strings
  (INTERFACES.md change 1: JavaScript cannot hold 64-bit integers exactly).
- tree_sha256(): a content hash of a world folder set (world, world_nether, world_the_end), so a run can prove it
  got the pool world it asked for. session.lock and uid.dat are left out (Paper rewrites them on every start).
- McRec console lines (INTERFACES.md section 3) and Paper's `seed` reply.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from pathlib import Path

WORLD_DIRS = ("world", "world_nether", "world_the_end")
HASH_SKIP = {"session.lock", "uid.dat", ".DS_Store"}

SEED_REPLY_RE = re.compile(r"Seed: \[(-?\d+)\]")
MCREC_RE = re.compile(r"\[McRec\] (READY|SETUP_ERROR|WRITE_ERROR|PREGEN_DONE|SCREEN|STATUS|MARK|GAMERULES)\b ?(.*)$")
READY_RE = re.compile(r"run=(\S+) seed=(-?\d+) setup_sha=([0-9a-f]+)")
JOIN_RE = re.compile(r"\]: (\w{3,16}) joined the game")


def new_seed() -> int:
    """secrets.randbits(64) as a signed long (the range Minecraft's level-seed accepts)."""
    u = secrets.randbits(64)
    return u - (1 << 64) if u >= (1 << 63) else u


def seed_str(seed) -> str | None:
    """A seed as the JSON string we write (None stays None)."""
    if seed is None:
        return None
    return str(int(seed))


def seed_int(seed) -> int | None:
    if seed is None or seed == "":
        return None
    return int(str(seed).strip())


def tree_sha256(root: Path, dirs=WORLD_DIRS) -> str:
    """sha256 over (relative path, sha256 of the file) of every file under root/<dir> for the given dirs, in sorted
    order. Independent of where root is and of file times."""
    root = Path(root)
    h = hashlib.sha256()
    for d in dirs:
        base = root / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.is_symlink() or p.name in HASH_SKIP:
                continue
            fh = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    fh.update(chunk)
            h.update(str(p.relative_to(root)).encode() + b"\0" + fh.hexdigest().encode() + b"\n")
    return h.hexdigest()


def read_world_meta(world_dir: Path) -> dict:
    return json.loads((Path(world_dir) / "world_meta.json").read_text())


def pool_dir(bench: Path, pool_id: str) -> Path:
    return Path(bench) / "server" / "world_pool" / pool_id


def pool_worlds(pool: Path) -> list[str]:
    """IDs of the accepted worlds of a pool, in order (wNNNN folders with a world_meta.json that passed)."""
    out = []
    for d in sorted(Path(pool).glob("w[0-9][0-9][0-9][0-9]")):
        try:
            m = read_world_meta(d)
        except (OSError, ValueError):
            continue
        if (m.get("screen") or {}).get("pass") and (d / "world").is_dir():
            out.append(d.name)
    return out


def parse_mcrec(line: str):
    """(kind, payload) for a McRec console line, else None. JSON payloads are decoded (None if they do not parse)."""
    m = MCREC_RE.search(line)
    if not m:
        return None
    kind, rest = m.group(1), m.group(2).strip()
    if kind in ("SETUP_ERROR", "PREGEN_DONE", "SCREEN", "STATUS"):
        try:
            return kind, json.loads(rest)
        except ValueError:
            return kind, {"_raw": rest}
    if kind == "READY":
        r = READY_RE.search(rest)
        return kind, ({"run": r.group(1), "seed": r.group(2), "setup_sha": r.group(3)} if r else {"_raw": rest})
    return kind, rest
