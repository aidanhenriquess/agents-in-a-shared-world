"""Paths in records and logs without the user's home folder (research/PUBLIC_RELEASE.md, full audit 2026-11-27).

Rule for records (run_meta.json, configs, state, ledgers, summaries): a path is written relative to BENCH
(mc-capacity-bench/), POSIX style, e.g. "research/optimization/overnight/runs/x/worlds/w0001__base/profiles_named/
agent_01.json". A few fields are relative to another base and say so in their documentation: the recorder config's
output.dir (relative to the Paper working directory, where the plugin resolves it) and run_meta recorder.config_path
(relative to the run folder). A path outside BENCH but inside the home folder is written relative to BENCH too
("../../Documents/x": it still resolves from BENCH and the common part, which holds the user name, is gone); any other
path (/opt/homebrew/..., /private/tmp/...) holds no personal name and is kept.

Rule for logs (kit_log.txt, the step logs, stdout): the home folder is shown as "~" (the rest of the path stays, so a
printed command still works in a shell).

- rec_path(p): one path as recorded (BENCH-relative, or unchanged outside the home folder).
- relativize(obj): a copy of a JSON-like object with every absolute path string under BENCH or the home folder
  rewritten by rec_path, and the home folder replaced by "~" inside any other string (error texts, command lines).
- relativizing(write_json): a write_json that writes relativize(obj) (the object passed in is not changed).
- scrub_text(s): "~" for the home folder in a free text line (logs).
- home_paths(obj): (where, value) of every string that still holds the home folder (tests, the run's own audit).
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

BENCH = Path(__file__).resolve().parent.parent
HOME = Path.home()


def _forms(p: Path) -> list[str]:
    """The spellings of a folder as it can appear in a string: as given, resolved, and URL-quoted (file:// URIs)."""
    out = []
    for x in (str(p), os.path.realpath(str(p))):
        for y in (x, quote(x)):
            if y not in out:
                out.append(y)
    return sorted(out, key=len, reverse=True)


_BENCH_FORMS = _forms(BENCH)
_HOME_FORMS = _forms(HOME)


def _under(s: str, base_forms: list[str]) -> str | None:
    """The part of absolute path s below one of base_forms ("" for the base itself), or None."""
    for b in base_forms:
        if s == b:
            return ""
        if s.startswith(b + "/"):
            return s[len(b) + 1:]
    return None


def rec_path(p, bench: Path | None = None) -> str | None:
    """A path as recorded: BENCH-relative if under BENCH ("." for BENCH itself) or anywhere in the home folder
    (os.path.relpath from BENCH, "../.."), else unchanged. None stays None."""
    if p is None:
        return None
    s = str(p)
    if not s.startswith("/"):
        return s
    bf = _forms(bench) if bench is not None else _BENCH_FORMS
    r = _under(s, bf)
    if r is not None:
        return r or "."
    r = _under(s, _HOME_FORMS)
    if r is not None:
        return os.path.relpath(os.path.join(str(HOME), r), str(bench if bench is not None else BENCH))
    return s


def scrub_text(s: str) -> str:
    """The home folder as "~" inside any text (log lines, error messages, command lines)."""
    if not isinstance(s, str) or not s:
        return s
    for h in _HOME_FORMS:
        if h in s:
            s = s.replace(h, "~")
    return s


def _is_path(s: str) -> bool:
    return s.startswith("/") and "\n" not in s and len(s) < 4096 and (
        _under(s, _BENCH_FORMS) is not None or _under(s, _HOME_FORMS) is not None)


def relativize(obj):
    """A copy of obj (dicts, lists, tuples, strings, numbers) with paths as in rec_path and the home folder scrubbed
    from every other string (keys included)."""
    if isinstance(obj, str):
        return rec_path(obj) if _is_path(obj) else scrub_text(obj)
    if isinstance(obj, dict):
        return {(relativize(k) if isinstance(k, str) else k): relativize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [relativize(v) for v in obj]
    if isinstance(obj, Path):
        return rec_path(obj)
    return obj


def relativizing(write_json):
    """Wrap a write_json(path, obj, ...) so it writes relativize(obj). Idempotent (a wrapped writer is not wrapped
    again)."""
    if getattr(write_json, "_relativizing", False):
        return write_json

    def _write(path, obj, *a, **kw):
        return write_json(path, relativize(obj), *a, **kw)
    _write._relativizing = True
    return _write


def home_paths(obj, where: str = "") -> list[tuple[str, str]]:
    """(where, value) of every string in obj (keys included) that still contains the home folder."""
    out: list[tuple[str, str]] = []
    if isinstance(obj, str):
        if any(h in obj for h in _HOME_FORMS):
            out.append((where or "$", obj[:200]))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and any(h in k for h in _HOME_FORMS):
                out.append((f"{where}.<key>", k[:200]))
            out += home_paths(v, f"{where}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            out += home_paths(v, f"{where}[{i}]")
    return out


def home_in_text(text: str) -> bool:
    return any(h in (text or "") for h in _HOME_FORMS)
