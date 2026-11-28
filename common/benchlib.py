"""Shared helpers for mc-capacity-bench (config, paths, run folders, small utilities)."""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "bench.config.json"
RESULTS = ROOT / "results"
RAW = RESULTS / "raw"
SERVER_DIR = ROOT / "server"
LIVE_DIR = SERVER_DIR / "live"            # Paper working directory
CLEAN_WORLD_DIR = SERVER_DIR / "clean_world"  # pristine seeded world, copied in before every run
PROFILES_DIR = ROOT / "profiles"
WORLD_DIRS = ("world", "world_nether", "world_the_end")

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|§[0-9a-fk-or]", re.I)


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return json.load(f)


def now_stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def unique_dir(base: Path) -> Path:
    """Return base if unused, else base__<timestamp>. Never overwrites an existing run."""
    if not base.exists():
        base.mkdir(parents=True)
        return base
    alt = base.with_name(f"{base.name}__{now_stamp()}")
    alt.mkdir(parents=True)
    return alt


def strip_ansi(s: str) -> str:
    return ANSI_RE.sub("", s)


def start_caffeinate() -> subprocess.Popen | None:
    """Keep the Mac awake (no idle sleep) for as long as this Python process lives."""
    if sys.platform != "darwin" or not shutil.which("caffeinate"):
        return None
    return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])


def on_ac_power() -> bool | None:
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
        return "AC Power" in out
    except Exception:
        return None


def parse_pmset_batt(out: str) -> dict:
    """`pmset -g batt` -> {"ac": True|False|None, "pct": int|None}. A Mac without a battery reports AC and no %."""
    if not out:
        return {"ac": None, "pct": None}
    m = re.search(r"(\d{1,3})%", out)
    ac = True if "AC Power" in out else (False if "Battery Power" in out else None)
    return {"ac": ac, "pct": int(m.group(1)) if m else None}


def battery_state() -> dict:
    """{"ac", "pct"} from pmset (QUESTIONS.md Q71, 2026-11-28: running on battery is not an error; a battery below
    10% is). Never raises: {"ac": None, "pct": None} when pmset gives nothing."""
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return {"ac": None, "pct": None}
    return parse_pmset_batt(out)


def resolve_java(cfg: dict) -> str | None:
    """Find a Java >= java_min. /usr/bin/java on this Mac is an old x86 Java 8, so never trust it blindly."""
    want = int(cfg["server"].get("java_min", 21))
    explicit = cfg["server"].get("java_bin", "auto")
    candidates: list[str] = []
    if explicit and explicit != "auto":
        candidates.append(explicit)
    candidates.append(f"/opt/homebrew/opt/openjdk@{want}/bin/java")
    for v in (str(want), f"{want}+"):
        try:
            home = subprocess.run(["/usr/libexec/java_home", "-v", v], capture_output=True, text=True, timeout=5).stdout.strip()
            if home:
                candidates.append(str(Path(home) / "bin" / "java"))
        except Exception:
            pass
    candidates.append("/opt/homebrew/opt/openjdk/bin/java")
    found = [(c, java_major(c)) for c in candidates]
    if explicit and explicit != "auto" and found[0][1] is not None and found[0][1] >= want:
        return found[0][0]
    for c, ver in found:  # prefer the exact major the server targets (21), then anything newer
        if ver == want:
            return c
    for c, ver in found:
        if ver is not None and ver >= want:
            return c
    return None


def java_major(java_bin: str) -> int | None:
    try:
        out = subprocess.run([java_bin, "-version"], capture_output=True, text=True, timeout=10)
        m = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
        if not m:
            return None
        major = int(m.group(1))
        return int(m.group(2)) if major == 1 and m.group(2) else major
    except Exception:
        return None


def node_version() -> str | None:
    try:
        return subprocess.run(["node", "-v"], capture_output=True, text=True, timeout=10).stdout.strip().lstrip("v")
    except Exception:
        return None


def version_tuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def git_commit(path: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lms_bin() -> str | None:
    p = shutil.which("lms")
    if p:
        return p
    cand = Path.home() / ".lmstudio" / "bin" / "lms"
    return str(cand) if cand.exists() else None


def lms_ps() -> str | None:
    b = lms_bin()
    if not b:
        return None
    try:
        return subprocess.run([b, "ps"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return None


def lms_run(args: list[str]) -> str | None:
    """stdout of a read-only `lms` command (e.g. ["version"], ["runtime", "ls"]) for run records, or None."""
    b = lms_bin()
    if not b:
        return None
    try:
        return subprocess.run([b, *args], capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return None


def lms_ps_json(ident: str) -> dict | None:
    """The loaded instance's row from `lms ps --json` (path, contextLength, parallel, …), or None."""
    b = lms_bin()
    if not b:
        return None
    try:
        rows = json.loads(subprocess.run([b, "ps", "--json"], capture_output=True, text=True, timeout=20).stdout)
        return next((r for r in rows if r.get("identifier") == ident), None)
    except Exception:  # noqa: BLE001
        return None


def static_first_conversing(tpl: str) -> str:
    """Cache-friendly order of Mindcraft's default `conversing` prompt: same text, different order.

    Default: intro naming the bot -> goal/persona -> memory -> STATS -> INVENTORY -> COMMAND DOCS -> examples.
    STATS change on every call, so nothing after them can come from LM Studio's prompt cache; the ~2k-token command
    docs are re-read every time. Here the static text comes first and the bot's name moves below the docs:
    intro (no name) -> COMMAND DOCS -> "Your name is $NAME." -> goal/persona -> memory -> STATS -> INVENTORY -> examples.
    """
    first, rest = tpl.split("\n", 1)
    if " named $NAME " not in first or rest.count("\n$COMMAND_DOCS") != 1:
        raise ValueError("unexpected Mindcraft conversing template; review static_first_conversing before using it")
    return (first.replace(" named $NAME", "") + "\n$COMMAND_DOCS\nYour name is $NAME.\n"
            + rest.replace("\n$COMMAND_DOCS", ""))


def lmstudio_models(base_url: str) -> dict:
    """Best-effort snapshot of what LM Studio reports (OpenAI list + native REST state)."""
    import httpx
    out: dict = {}
    root = base_url.rstrip("/").removesuffix("/v1")
    for key, url in (("openai_models", f"{base_url.rstrip('/')}/models"),
                     ("rest_v0_models", f"{root}/api/v0/models"),
                     ("rest_v1_models", f"{root}/api/v1/models")):
        try:
            r = httpx.get(url, timeout=10)
            out[key] = r.json() if r.status_code == 200 else {"status": r.status_code}
        except Exception as e:  # noqa: BLE001
            out[key] = {"error": str(e)}
    return out


def git_short_patch_hash() -> str | None:
    p = ROOT / "mindcraft_patch" / "bench_hooks.patch"
    return sha256_file(p)[:16] if p.exists() else None


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2, default=str)
