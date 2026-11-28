"""Agent names for a world (STUDY_DESIGN.md section 4): k names drawn at random from common/names.json.

- load(path) -> (entries, sha256 of the file). Each entry: {"name", "gender_cue", "group"} (the metadata is for analysis
  only and is never shown to agents). Names are checked: Minecraft usernames (3-16 letters, digits, _), unique
  ignoring case.
- draw(entries, k, observers) uses secrets.SystemRandom().sample; a draw that contains an observer name (ignoring
  case) is rejected and drawn again (the same distribution as drawing from the list without the observers).
- named_profiles(): per-world copies of the agent profiles with "name" replaced. The files keep their names
  (agent_01.json ...), so the slot a01 is the profile agent_01.json; Mindcraft takes the in-game username, the bench
  log file name (mindcraft/<name>.jsonl) and the bots/<name>/ memory folder from the profile's "name".
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from pathlib import Path

NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
RESERVED = {"mindcraft_main"}   # the Mindcraft main process's bench log is mindcraft/mindcraft_main.jsonl


def load(path: Path) -> tuple[list[dict], str]:
    data = Path(path).read_bytes()
    doc = json.loads(data)
    entries = doc.get("names") if isinstance(doc, dict) else doc
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path}: no names list")
    out, seen = [], set()
    for i, e in enumerate(entries):
        e = {"name": e} if isinstance(e, str) else dict(e)
        n = e.get("name")
        if not isinstance(n, str) or not NAME_RE.match(n) or n.lower() in RESERVED:
            raise ValueError(f"{path}: names[{i}] {n!r} is not a Minecraft username (3-16 letters, digits, _)")
        if n.lower() in seen:
            raise ValueError(f"{path}: {n!r} appears twice (names are compared ignoring case)")
        seen.add(n.lower())
        out.append({"name": n, "gender_cue": e.get("gender_cue"), "group": e.get("group")})
    return out, hashlib.sha256(data).hexdigest()


def usable(entries: list[dict], observers: list[str] | None) -> list[dict]:
    obs = {o.lower() for o in (observers or [])}
    return [e for e in entries if e["name"].lower() not in obs]


def draw(entries: list[dict], k: int, observers: list[str] | None = None, rng=None, max_tries: int = 1000) \
        -> tuple[list[dict], int]:
    """(k entries in draw order, number of draws made). Raises ValueError if the list cannot supply k names."""
    if len(usable(entries, observers)) < k:
        raise ValueError(f"only {len(usable(entries, observers))} names (without the observers) for k={k}")
    rng = rng or secrets.SystemRandom()
    obs = {o.lower() for o in (observers or [])}
    for tries in range(1, max_tries + 1):
        pick = rng.sample(entries, k)
        if not any(e["name"].lower() in obs for e in pick):
            return [dict(e) for e in pick], tries
    raise ValueError(f"no draw without an observer name in {max_tries} tries")


def slot(i: int) -> str:
    """Slot id of the i-th agent (0-based): a01, a02, ..."""
    return f"a{i + 1:02d}"


def named_profiles(profiles: list[str], names: list[str], dest: Path) -> list[str]:
    """Copies of `profiles` in `dest` (same file names) with "name" set to names[i]. Returns the new paths."""
    if len(profiles) != len(names):
        raise ValueError("one name per profile")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for p, n in zip(profiles, names):
        prof = json.loads(Path(p).read_text())
        prof["name"] = n
        q = dest / Path(p).name
        q.write_text(json.dumps(prof, indent=4) + "\n")
        out.append(str(q))
    return out
