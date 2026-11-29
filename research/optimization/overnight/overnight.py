#!/usr/bin/env python3
"""Overnight kit: live Mindcraft trials (extended_commands ON vs OFF) + latency scripts + one comparison table.

Arms: on = the bench's settings_overrides with extended_commands true (the new setup); off = a pure baseline:
extended_commands false and every switch of its family (craft_fix, movement_fixes, ..., chat_routing 'stock') set to
the old behaviour explicitly, so bench.config.json's craft_fix true (Q41) does not reach it; off_fixes (--off-fixes,
instead of off; QUESTIONS.md Q58 is open) = the old setup plus the mechanics fixes (common/conditions.FIX_SWITCHES).

Normally started through run_all.sh (which picks the bench venv and keeps the Mac awake). Examples:
  ./run_all.sh --dry-run                      # print the plan with time estimates; starts nothing, calls nothing
  ./run_all.sh                                # the full night (plan "full", about 9.5 h)
  ./run_all.sh --deadline 07:30               # same, but skip any step that would end after 07:30
  ./run_all.sh --plan core                    # only the 8 live trials (about 5.5 h)
  ./run_all.sh --resume runs/<folder>         # continue a night that was interrupted (finished steps are skipped)
  ./run_all.sh --list-variants                # optional LM Studio / Mindcraft variants (not run unless asked)

Per model step it unloads every model, loads the one it needs (same lms load command as PRE_RUN_CHECKLIST.md),
runs, and unloads again. Every step runs in its own process; a failed step is logged, its folder is set aside
(moved, never deleted), it is retried once if time allows, and the night goes on. The comparison table is built at
the end in every case. touch <out>/STOP to stop after the current step. Nothing in BENCH or REPO is modified:
the live trials use a frozen copy of the Mindcraft tree, the kit's own Paper working directory and output folder.

Anthropic API models (api_models.json; haiku55 = Claude Haiku 5.5), e.g. the API plan:
  ./run_all.sh --plan api --dry-run           # smoke trial, then haiku55 K10/K3 ON/OFF (ABBA), analysis; with costs
  ./run_all.sh --plan api --max-usd 15        # the same for real (needs ANTHROPIC_API_KEY in mindcraft-ce/keys.json)
For an API model the kit loads no LLM (LM Studio keeps only the embedding model), skips lmstudio_check, the latency
scripts and the LM Studio variants, hands the API key only to the Mindcraft process (never written anywhere; the
output folder is scanned for it after every step), stops on API errors that no retry fixes, and stops cleanly when
the night's spend plus the projected cost of the remaining API steps would exceed --max-usd.
An API model with "embedding": null in api_models.json (haiku55_high_cache_noex / _fixedex) gets profiles without an
embedding block; its steps use no LM Studio at all, and a plan made only of such models runs no lms command, sends no
request to LM Studio and does not need it running. "on_settings" in a model entry adds Mindcraft settings to that
model's ON-arm steps (conversation_examples "none" / "fixed" for those two).

Campaigns (README.md "Campaign mode"): --plan campaign --campaign <file>; a cycle campaign with "parallel": {"worlds": W}
runs up to W worlds at once (runner slots with their own Paper copy, tree copy and ports, one BENCH/.paper_lock, budget
reservations, any error stops every running world: the others are excluded as stopped_by_halt). --plan capacity
--campaign <file> is the ramp test (W = 1, 2, ... worlds at once, 1 in-game day each, until a stop rule; README.md
"Capacity ramp"). Records and logs hold no home folder (common/relpaths.py).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import datetime as dt
import json
import math
import os
import queue
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent.parent
REPO = BENCH / "mindcraft-ce"
PRE_TIER1_TREE = HERE.parent / "baseline_pre_tier1" / "tree"  # durable pre-Tier-1 copy (its settings.js keys)
LAT = HERE.parent / "latency_scripts"
sys.path.insert(0, str(BENCH / "common"))
from benchlib import WORLD_DIRS, battery_state, lms_bin as bench_lms_bin, load_config, node_version, on_ac_power, resolve_java  # noqa: E402,E501
import run_health  # noqa: E402  (BENCH/common/run_health.py, read-only use)
import conditions  # noqa: E402  (BENCH/common/conditions.py: sub-setting rules, OFF-arm baseline, gate check)
import worldpool  # noqa: E402  (BENCH/common/worldpool.py: pool worlds, seeds)
import agent_names  # noqa: E402  (BENCH/common/agent_names.py: the agents' names list)
import halt_watch  # noqa: E402  (BENCH/common/halt_watch.py: detector thresholds)
from decisions import DecisionTailer  # noqa: E402  (BENCH/common/decisions.py: decision counts of a running cell)
from paperlock import PaperLock  # noqa: E402  (BENCH/common/paperlock.py: the shared BENCH/.paper_lock)
import relpaths  # noqa: E402  (BENCH/common/relpaths.py: no home folder in records and logs)
sys.path.insert(0, str(HERE))
import api_kit  # noqa: E402  (this kit: API prices, cost from llm_call records, key handling and scan)
import campaign  # noqa: E402  (this kit: campaign file, cell order, ledger, budget; pure functions)

ARMS = ("on", "off", "off_fixes")
# The API model of the real runs (provisional, 2026-11-27: the examples test may switch it to haiku55_high_cache_fixedex).
DEFAULT_API_MODEL = "haiku55_high_cache_noex"
DEFAULT_MODELS = {"api": DEFAULT_API_MODEL}   # --models default per plan; every other plan: qwen36,andy42
LOCAL_DEFAULT_MODELS = "qwen36,andy42"
API_STOP_S = 30   # agent time after a trial's measured window until Mindcraft is stopped (cost projection)

DEFAULT_MC_PORT = 25565
SERVER_FILES = ["libraries", "cache", "versions", "plugins", "config", "bukkit.yml", "spigot.yml", "commands.yml",
                "help.yml", "permissions.yml", "eula.txt", "ops.json", "whitelist.json", "banned-ips.json",
                "banned-players.json", "usercache.json", "version_history.json"]
TREE_EXCLUDES = ["/node_modules", "/tmp", "/keys.json", "/.env", "/code_records", "/experiments", "/wandb", "/results",
                 "/server_data*", ".DS_Store"]
QUICK = {"measure_min": 15, "warmup_min": 3, "sim_min": 8, "sim_warmup_min": 2}


# ----------------------------------------------------------------------------------------------- small helpers
def now() -> float:
    return time.time()


def hm(t: float) -> str:
    return time.strftime("%H:%M", time.localtime(t))


def usd(x: float) -> str:
    """Dollars for the cost-guard lines: cents, or 4 decimals below 10 cents (mock runs spend fractions of a cent)."""
    return f"${x:.2f}" if x == 0 or abs(x) >= 0.1 else f"${x:.4f}"


def dur(s: float) -> str:
    s = int(s)
    return f"{s // 3600}h{(s % 3600) // 60:02d}m" if s >= 3600 else f"{s // 60}m{s % 60:02d}s"


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


_PMSET_SLEEP_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) [+-]\d{4} Sleep\s+Entering Sleep state due to '([^']*)'")


def sleep_events(t0: float, t1: float, log_text: str | None = None) -> list[tuple[str, str]]:
    """System sleeps between t0 and t1 (epoch s) from `pmset -g log`: [(local time, reason)]. A sleep disconnects the
    agents from the MindServer, which restarts them on wake (fix-reviews e2e runs). [] when pmset is not available."""
    if log_text is None:
        try:
            log_text = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, timeout=60).stdout
        except Exception:  # noqa: BLE001
            return []
    out = []
    for line in log_text.splitlines():
        m = _PMSET_SLEEP_RE.match(line)
        if not m:
            continue
        try:
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if t0 <= t <= t1:
            out.append((m.group(1), m.group(2)))
    return out


def sleep_settings() -> dict:
    """{'sleep_disabled': bool|None, 'lid_closed': bool|None} from pmset / ioreg (macOS only)."""
    res: dict = {"sleep_disabled": None, "lid_closed": None}
    try:
        out = subprocess.run(["pmset", "-g"], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"SleepDisabled\s+(\d)", out)
        if m:
            res["sleep_disabled"] = m.group(1) == "1"
    except Exception:  # noqa: BLE001
        pass
    try:
        out = subprocess.run(["ioreg", "-r", "-k", "AppleClamshellState", "-d", "4"], capture_output=True, text=True,
                             timeout=10).stdout
        m = re.search(r'"AppleClamshellState" = (Yes|No)', out)
        if m:
            res["lid_closed"] = m.group(1) == "Yes"
    except Exception:  # noqa: BLE001
        pass
    return res


def http_json(url: str, body: dict | None = None, timeout: float = 30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "null")


class Log:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "a", buffering=1)
        self.lock = threading.Lock()

    def __call__(self, msg: str = "") -> None:
        with self.lock:
            for line in str(msg).splitlines() or [""]:   # the home folder shows as ~ (relpaths.scrub_text)
                stamped = f"[{time.strftime('%H:%M:%S')}] {relpaths.scrub_text(line)}"
                print(stamped, flush=True)
                self.f.write(stamped + "\n")


# ----------------------------------------------------------------------------------------------- the plan
class Step:
    def __init__(self, kind: str, name: str, est_s: float, **kw):
        self.kind, self.name, self.est_s = kind, name, est_s
        self.model = kw.get("model")
        self.k = kw.get("k")
        self.arm = kw.get("arm")
        self.variant = kw.get("variant")
        self.attempt = 1
        self.kw = kw

    def __repr__(self) -> str:
        return self.name


def stage_b_pairs(models: list[str], ks: list[int], arms: list[str] | None = None) -> list[tuple[str, int, list[str]]]:
    """Highest K first (the capacity question), models alternating; the arm order flips every pair (ABBA), so slow
    drift over the night (swap, heat) does not favour one arm."""
    order = [x for x in ARMS if x in (arms or ["on", "off"])]
    out = []
    for i, (k, m) in enumerate((k, m) for k in sorted(ks, reverse=True) for m in models):
        out.append((m, k, list(order) if i % 2 == 0 else list(reversed(order))))
    return out


# ----------------------------------------------------------------------------------------------- the kit
class Kit:
    def __init__(self, a: argparse.Namespace):
        self.a = a
        self.cfg = load_config()                        # BENCH/bench.config.json, read only
        self.variants = json.loads((HERE / "variants.json").read_text())
        self.mock = bool(a.mock)
        if self.mock:
            if ":1234" in a.mock:
                sys.exit("--mock must not point at LM Studio's port 1234")
            self.base_url = a.mock.rstrip("/")
            if not self.base_url.endswith("/v1"):
                self.base_url += "/v1"
            self.lms = str(HERE / "mock" / "fake_lms")
        else:
            self.base_url = self.cfg["lmstudio"]["base_url"].rstrip("/")
            self.lms = a.lms_bin or bench_lms_bin() or str(Path.home() / ".lmstudio" / "bin" / "lms")
        self.rest_root = self.base_url[: -len("/v1")]
        if a.resume:
            self.out = Path(a.resume).resolve()
        else:
            tag = a.label or a.plan
            self.out = (Path(a.out).resolve() if a.out else
                        HERE / "runs" / f"{time.strftime('%Y%m%d-%H%M')}_{tag}{'_MOCK' if self.mock else ''}")
        self.tree = self.out / "tree"
        self.server_dir = self.out / "server_work"
        self.state_path = self.out / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"steps": {}}
        self.loaded_once: set[str] = set()
        self.stop_requested = False
        self.hard_stop = False
        self.child: subprocess.Popen | None = None
        self.log: Log | None = None
        self.t_start = now()
        self.deadline = self._deadline(a.deadline)
        self.warnings: list[str] = []
        self.touched_lms = False
        self.last_load: dict | None = None  # the exact load of the model now resident (recorded in each step config)
        # Anthropic API models (api_models.json). The key is read in run(), kept only in memory and handed only to
        # the Mindcraft process of an API step (bench_wrappers.py); it is never logged or written.
        self.api = api_kit.load_api_models()
        self.api_key: str | None = None
        self.api_key_source = ""
        self.api_halt: str | None = None      # reason every remaining API step is skipped (smoke failed, cost guard)
        self.halt_all: str | None = None      # reason every remaining step is skipped (the API key was found on disk)
        self.queue: list[Step] = []           # steps not started yet (the cost guard projects them)
        self.emb_state: dict = {}             # LM Studio embedding server state for the current API step
        self.api_lms_ok = False               # LM Studio answered for the current API step (unload after it)
        self.pair_state: dict = {}            # (model, k, variant) -> ("started" | "declined", reason)
        self.rate_decline: dict = {}          # (model, k, variant) -> reason (rate-limit check after the smoke trial)
        self.rate_checked: set = set()        # API models whose smoke trial the rate-limit check has read
        mu = getattr(a, "max_usd", None)
        self.max_usd = 15.0 if mu is None else float(mu)
        # parallel worlds (campaign parallel.worlds, --plan capacity): runner slots, the shared Paper lock, the halt
        self._state_lock = threading.RLock()
        self._halt_lock = threading.Lock()
        self._prep_lock = threading.Lock()
        self._lock_mutex = threading.Lock()
        self._lock_refs = 0
        self._lock_obj: PaperLock | None = None
        self.slots: list[dict] = []           # runner slots: {slot, mc_port, mindserver_port, server_dir, tree}
        self.halt_origin: str | None = None   # the cell whose error (or "campaign") halted the campaign
        self.halt_pending: dict | None = None  # {"cell", "why"}: a world's detector tripped; its run_cell is still running
        self.camp_errors: list[str] = []      # further errors after the first (parallel worlds)
        self.stopped_by_halt: dict[str, str] = {}   # cell -> what halted the campaign while it ran
        self.cap_stop: str | None = None      # capacity ramp: a live machine limit stops the step's worlds
        self._api_ready: dict[str, str] = {}  # model -> ident, prepared once for parallel worlds
        self.mock_anthropic = (getattr(a, "mock_anthropic", None) or "").rstrip("/") or None
        if self.mock_anthropic:
            if not self.mock:
                sys.exit("--mock-anthropic is for --mock validation only (a real run talks to api.anthropic.com)")
            if "anthropic.com" in self.mock_anthropic or not api_kit.is_loopback_url(self.mock_anthropic):
                sys.exit("--mock-anthropic must be the fake server on this machine (http://127.0.0.1:<port>), "
                         "never api.anthropic.com")

    # ---------------------------------------------------------------- time plan
    @staticmethod
    def _deadline(hhmm: str | None) -> float:
        if not hhmm:
            return 0
        h, m = map(int, hhmm.split(":"))
        d = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        if d.timestamp() <= now():
            d += dt.timedelta(days=1)
        return d.timestamp()

    def est_load(self, model: str | None = None) -> float:
        if model and self.is_api(model):
            if not self.api_embedding(model):
                return 0                     # nothing is loaded (no embedding model, LM Studio not used)
            return 10 if self.mock else 20   # only the embedding model is loaded
        return 30 if self.mock else 90

    def est_stage_b(self, model: str | None = None, smoke: bool = False) -> float:
        a = self.a
        return a.cooldown_s + self.est_load(model) + 60 + self.window_s(smoke) + 90

    def window_s(self, smoke: bool = False) -> float:
        """Agent time of a live trial: warm-up + measured window (the smoke trial has its own short windows)."""
        a = self.a
        if smoke:
            return getattr(a, "smoke_warmup_s", 60) + getattr(a, "smoke_measure_s", 120)
        return a.warmup_min * 60 + a.measure_min * 60

    # ---------------------------------------------------------------- models
    def models(self) -> list[str]:
        return [m.strip() for m in (self.a.models or LOCAL_DEFAULT_MODELS).split(",") if m.strip()]

    def is_api(self, model: str | None) -> bool:
        return bool(model) and model in self.api["models"]

    def api_ident(self, model: str) -> str:
        return self.api["models"][model]["identifier"]

    def api_step(self, step: "Step") -> bool:
        return step.kind in ("stageB", "smoke", "cell") and self.is_api(step.model)

    def api_embedding(self, model: str | None) -> bool:
        """Does this API model's profile keep the embedding block (LM Studio's embedding model)? Yes unless its
        api_models.json entry has "embedding": null (then Mindcraft has no embedding model and LM Studio is not used)."""
        spec = self.api["models"].get(model or "") or {}
        return not ("embedding" in spec and spec["embedding"] is None)

    def needs_lms(self, step: "Step") -> bool:
        """Does this step use LM Studio? Local-model steps (the LLM) and API steps of a model with an embedding model
        do; the analysis and API steps of a model with "embedding": null do not."""
        if step.kind == "analysis":
            return False
        if self.is_api(step.model):
            return self.api_embedding(step.model)
        return True

    def plan_needs_lms(self, steps: list | None = None) -> bool:
        return any(self.needs_lms(s) for s in (steps if steps is not None else getattr(self, "plan", [])))

    def est_latency(self) -> float:
        a = self.a
        n_cfg = len(a.latency_configs.split())
        n_k = len(a.latency_ks.split())
        probe = 60 if self.mock else 300
        return self.est_load() + n_cfg * probe + n_cfg * n_k * (a.sim_min * 60 + 30 + 45)

    def est_sim(self) -> float:
        return self.est_load() + self.a.sim_min * 60 + 75

    def arms(self) -> list[str]:
        arms = [x.strip() for x in self.a.arms.split(",") if x.strip()]
        bad = [x for x in arms if x not in ARMS]
        if bad:
            sys.exit(f"unknown arm(s) {bad}; arms are {', '.join(ARMS)}")
        if getattr(self.a, "off_fixes", False):  # 'old setup + fixes' instead of the pure baseline (Q58 is open)
            arms = ["off_fixes" if x == "off" else x for x in arms]
        return list(dict.fromkeys(arms))

    def rules_root(self) -> Path:
        """The tree whose code defines the extended_commands switches: the frozen tree once it exists."""
        if (self.tree / "src").is_dir():
            return self.tree
        return Path(self.a.tree).resolve() if getattr(self.a, "tree", None) else REPO

    def fix_switches(self) -> list[str]:
        v = getattr(self.a, "off_fixes_switches", None)
        return [x.strip() for x in v.split(",") if x.strip()] if v else list(conditions.FIX_SWITCHES)

    def arm_overrides(self, arm: str, variant: str | None = None, model: str | None = None) -> dict:
        """settings_overrides for one arm: the bench's, then the arm, then the API model's on_settings (api_models.json,
        ON only), then --settings-json (both arms), then --on-settings-json (ON only), then a Mindcraft sim variant."""
        so = dict(self.cfg["mindcraft"]["settings_overrides"])
        if arm == "on":
            so["extended_commands"] = True
        elif arm == "off":
            so.update(conditions.baseline_off_settings(self.rules_root()))
        elif arm == "off_fixes":
            so.update(conditions.fixes_settings(self.rules_root(), self.fix_switches()))
        else:
            raise ValueError(f"unknown arm {arm}")
        if arm == "on" and model and self.is_api(model):
            so.update(copy.deepcopy(self.api["models"][model].get("on_settings") or {}))  # the OFF arms stay the baseline
        if getattr(self.a, "settings_json", None):
            so.update(json.loads(self.a.settings_json))
        if arm == "on" and getattr(self.a, "on_settings_json", None):
            so.update(json.loads(self.a.on_settings_json))  # new-setup arm only; the baseline arm is untouched
        if variant and variant in self.variants["mindcraft_sim"]:
            so.update(self.variants["mindcraft_sim"][variant]["settings"])
        return so

    def build_plan(self) -> list[Step]:
        a = self.a
        models = self.models()
        unknown = [m for m in models if m not in self.cfg["models"] and not self.is_api(m)]
        if unknown:
            sys.exit(f"unknown model(s) {unknown}; bench.config.json has {sorted(self.cfg['models'])}, "
                     f"api_models.json has {sorted(self.api['models'])}")
        ks = [int(k) for k in a.ks.split(",") if k.strip()]
        arms = self.arms()
        steps: list[Step] = []
        if a.plan in ("full", "core", "quick", "api"):
            for m, k, order in stage_b_pairs(models, ks, arms):
                for arm in order:
                    if arm in arms:
                        steps.append(Step("stageB", f"B-{m}-K{k}-{arm}", self.est_stage_b(m), model=m, k=k, arm=arm))
            # an API model starts with a short 1-agent smoke trial that stops the API steps on a bad key, model or
            # request (and gives the cost guard a measured rate before the long trials)
            smoke = [Step("smoke", f"smoke-{m}-K1-on", self.est_stage_b(m, smoke=True), model=m, k=1, arm="on")
                     for m in models if self.is_api(m) and any(s.model == m for s in steps)]
            steps = smoke + steps
        if a.plan in ("full", "latency", "quick"):
            for m in models:
                if not self.is_api(m):  # latency_scripts/ measure LM Studio; not applicable to an API model
                    steps.append(Step("latency", f"L-{m}", self.est_latency(), model=m))
        for v in [x.strip() for x in (a.variants or "").split(",") if x.strip()]:
            steps += self.variant_steps(v)
        if a.only:
            want = {x.strip() for x in a.only.split(",")}
            steps = [s for s in steps if s.name in want]
        steps.append(Step("analysis", "analysis", 60))
        return steps

    def variant_steps(self, v: str) -> list[Step]:
        lv, sv = self.variants["lmstudio"], self.variants["mindcraft_sim"]
        if v in lv:
            spec = lv[v]
            m = spec["model"]
            out = []
            for r in spec["runs"]:
                if r[0] == "stageB":
                    out.append(Step("stageB", f"V-{v}-B-K{r[1]}-{r[2]}", self.est_stage_b(), model=m, k=r[1], arm=r[2], variant=v))
                elif r[0] == "probe":
                    out.append(Step("probe", f"V-{v}-probe", self.est_load() + (60 if self.mock else 300), model=m, variant=v))
            return out
        if v in sv:  # sim_agents.mjs talks to LM Studio: local models only
            return [Step("sim", f"S-{m}-{v}", self.est_sim(), model=m, variant=v) for m in self.models() if not self.is_api(m)]
        sys.exit(f"unknown variant '{v}' (see --list-variants)")

    def print_plan(self, steps: list[Step]) -> None:
        t = now()
        has_api = any(self.api_step(s) for s in steps)
        lines = [f"plan '{self.a.plan}'{' (MOCK)' if self.mock else ''}: {len(steps)} steps -> {self.out}",
                 f"  live trials: warm-up {self.a.warmup_min} min + measure {self.a.measure_min} min each; "
                 f"latency sims: {self.a.sim_min} min each (warm-up {self.a.sim_warmup_min} min)",
                 "  step                                  est      ends" + ("     est. API cost" if has_api else "")]
        ledger = self.api_ledger() if has_api and self.out.exists() else []
        spent = sum(r["usd"] for r in ledger)
        api_steps = [s for s in steps if self.api_step(s)]
        proj = {s.name: self.project_usd(s, ledger) for s in api_steps}
        # the guard's own rule (_guard_decide), with each step's estimate taken as spent once it would have run
        guard_skips: dict = {}
        sim_spent, sim_pairs, t_sim = spent, {}, now()
        for i, s in enumerate(steps):
            if self.api_step(s):
                why, _, _ = self._guard_decide(s, steps[i + 1:], sim_spent, ledger, sim_pairs, t_sim, {})
                if why:
                    guard_skips[s.name] = why
                else:
                    sim_spent += proj[s.name]
            if s.name not in guard_skips:
                t_sim += s.est_s
        api_total = 0.0
        for s in steps:
            t += s.est_s
            flag = "" if not self.deadline or t <= self.deadline or s.kind == "analysis" else "  (after deadline -> will be skipped)"
            cost = ""
            if self.api_step(s):
                api_total += proj[s.name]
                cost = f"   ~${proj[s.name]:6.2f}"
                if s.name in guard_skips:
                    flag += "  (cost guard at this estimate: skip)"
            lines.append(f"  {s.name:<38}{dur(s.est_s):>8}   ~{hm(t)}{cost}{flag}")
        cum = spent + api_total
        lines.append(f"  total ~{dur(t - now())}, ends ~{time.strftime('%a %H:%M', time.localtime(t))}"
                     + (f"; deadline {time.strftime('%a %H:%M', time.localtime(self.deadline))}" if self.deadline else ""))
        if has_api:
            m0 = next(s.model for s in steps if self.api_step(s))
            rate, src = self.api_rate(m0, "on", ledger)
            lines.append(f"  API cost: ~${api_total:.2f} estimated for these steps (Claude Haiku 5.5 prices; {src}: "
                         f"~${rate * 3600:.2f} per agent-hour)" + (f", ${cum - api_total:.2f} already spent" if ledger else "")
                         + f". Cost guard --max-usd {usd(self.max_usd)}: checked every {getattr(self.a, 'guard_every_s', 60):g} s "
                         "during API trials and before each step, with the measured cost once there is one.")
            lines.append("  Cost guard per pair: a pair (ON and OFF at one K) starts only if spend + its projected cost "
                         "fits under the cap, K10 first, so the K3 pair is dropped first; after the smoke trial it uses "
                         "the measured cost, and the smoke trial's rate-limit headers can skip a pair the account's "
                         "limits cannot carry.")
            if guard_skips:
                lines.append(f"  !! at this estimate the cost guard skips {', '.join(guard_skips)} "
                             f"({next(iter(guard_skips.values()))}). Raise --max-usd or run fewer steps")
            for m in dict.fromkeys(s.model for s in steps if self.api_step(s)):  # every API model, in plan order
                spec = self.api["models"][m]
                r_m, src_m = self.api_rate(m, "on", ledger)
                emb = self.api_embedding(m)
                lines.append(f"  API model {m}: {self.api_ident(m)}, params {json.dumps(spec.get('params'))}, prompt layout "
                             f"{api_kit.prompt_layout_of(spec.get('params'))}; ~${r_m * 3600:.2f} per agent-hour ({src_m}); "
                             f"profiles = BENCH/profiles/{spec.get('profiles_from')} with the model block replaced"
                             + ("; no LLM is loaded in LM Studio (only the embedding model)" if emb else
                                " and no embedding block; LM Studio is not used for this model")
                             + (f"; ON-arm Mindcraft settings {json.dumps(spec['on_settings'])}" if spec.get("on_settings") else ""))
            if not self.plan_needs_lms(steps):
                lines.append("  LM Studio: not used by this plan (no embedding model, no local model): no lms command, "
                             "no request to it; it need not be running")
        if any(s.kind == "stageB" for s in steps):
            rules = conditions.sub_setting_rules(self.rules_root())
            for arm in self.arms():
                eff = conditions.effective_sub_settings(self.arm_overrides(arm), rules)
                on = sorted(k for k, v in eff.items() if v is True and k != "extended_commands")
                choices = ", ".join(f"{k}={eff[k]}" for k in conditions.CHOICE_FOLLOWS if k in eff)
                lines.append(f"  arm {arm:<9} extended_commands={str(eff['extended_commands']).lower()}; "
                             f"sub-settings on: {', '.join(on) or 'none'}" + (f"; {choices}" if choices else ""))
        (self.log or print)("\n".join(lines))

    # ---------------------------------------------------------------- state
    def save_state(self) -> None:
        """state.json, with every path relative to BENCH (relpaths; a resume resolves them again: campaign_file)."""
        with self._state_lock:
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(relpaths.relativize(self.state), indent=2, default=str))
            tmp.replace(self.state_path)

    def mark(self, step: Step, **kw) -> None:
        rec = self.state["steps"].setdefault(step.name, {})
        rec.update(kw)
        self.save_state()

    # ---------------------------------------------------------------- processes
    def run_proc(self, cmd: list[str], log_path: Path, timeout: float, cwd: Path, env: dict | None = None,
                 monitor=None, stdin_data: str | None = None, line_hook=None) -> int:
        """Run a child in its own session, mirror its output, enforce a timeout. Ctrl-C is forwarded once (SIGINT),
        so bench scripts shut down cleanly; a second Ctrl-C or the timeout escalates to SIGTERM / SIGKILL.
        monitor(): called about every 2 s while the child runs (API trials: errors and cost guard); a returned
        reason stops the child the same clean way as Ctrl-C, and so do 3 monitor exceptions in a row (a guard that
        cannot run must not let the trial go on unguarded). stdin_data: written to the child's stdin, which is then
        closed (the API key for bench_wrappers.py --key-stdin; never logged). line_hook(line): called with every output
        line (parallel worlds: a HALT_TRIP line stops the other worlds at once). The step log shows the home folder as ~."""
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log(f"$ {' '.join(str(c) for c in cmd)}")
        env = dict(env or os.environ)
        env["PYTHONUNBUFFERED"] = "1"   # bench scripts print progress; see it live in the step log
        mon_errors = 0
        with open(log_path, "a") as lf:
            p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True,
                                 stdin=subprocess.PIPE if stdin_data is not None else None)
            if stdin_data is not None:
                try:
                    p.stdin.write(stdin_data)
                    p.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
            self.child = p

            def pump():
                for line in p.stdout:
                    lf.write(relpaths.scrub_text(line))
                    lf.flush()
                    if line_hook is not None:
                        try:
                            line_hook(line)
                        except Exception:  # noqa: BLE001
                            pass
                    if self.a.verbose or line.startswith(("###", "  [", "run folder", "done:", "mindcraft started",
                                                          "server ready", "✗", "PREFLIGHT", "  - ", "health", "[1]", "[2]",
                                                          "[3]", "[4]", "    ✗", "sim:", "model ")):
                        self.log("    | " + line.rstrip())
            th = threading.Thread(target=pump, daemon=True)
            th.start()
            t_end = now() + timeout
            sent_int = False
            rc = None
            while rc is None:
                try:
                    rc = p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
                if rc is not None:
                    break
                why = None
                if monitor is not None and not sent_int:
                    try:
                        why = monitor()
                        mon_errors = 0
                    except Exception as e:  # noqa: BLE001
                        mon_errors += 1
                        self.log(f"  monitor error {mon_errors}/3: {type(e).__name__}: {e}")
                        if mon_errors >= 3:
                            why = f"the monitor failed 3 times in a row ({type(e).__name__}: {e})"[:300]
                if (self.stop_requested or now() > t_end or why) and not sent_int:
                    self.log("  -> sending SIGINT to the step (clean shutdown)" + (" [timeout]" if now() > t_end else "")
                             + (f" [{why}]" if why else ""))
                    try:
                        os.kill(p.pid, signal.SIGINT)
                    except ProcessLookupError:
                        pass
                    sent_int = True
                    t_end = max(t_end, now()) + 240
                elif sent_int and (now() > t_end or self.hard_stop):
                    self.log("  -> step did not stop; SIGTERM, then SIGKILL to its process group")
                    for sig in (signal.SIGTERM, signal.SIGKILL):
                        try:
                            os.killpg(p.pid, sig)
                        except ProcessLookupError:
                            break
                        try:
                            rc = p.wait(timeout=30)
                            break
                        except subprocess.TimeoutExpired:
                            continue
                    if rc is None:
                        rc = p.wait()
            th.join(timeout=10)
            self.child = None
            if now() > t_end and sent_int:
                return 124
            return rc

    def cleanup_processes(self, why: str, slots: list[dict] | None = None) -> None:
        """Stop only processes that belong to this night's folder (Paper in server_work, Mindcraft in tree, sims in
        latency/variants). Paper gets SIGTERM, which runs its shutdown hook (saves and stops). slots: only those runner
        slots' Paper and Mindcraft (after one of several parallel worlds; the others keep running)."""
        import psutil
        mine = []
        if slots is not None:
            roots = [str(s["server_dir"]) for s in slots] + [str(s["tree"]) for s in slots]
            cmd_roots = [str(s["tree"]) for s in slots]
        else:   # every slot, also the slot folders of an earlier session (a resume before prepare_slots)
            sl = list(self.slots or [{"server_dir": self.server_dir, "tree": self.tree}])
            have = {str(s["server_dir"]) for s in sl}
            for d in sorted((self.out / "slots").glob("s*")) if (self.out / "slots").is_dir() else []:
                if str(d / "server_work") not in have:
                    sl.append({"server_dir": d / "server_work", "tree": d / "tree"})
            roots = [str(s["server_dir"]) for s in sl] + [str(s["tree"]) for s in sl] + \
                [str(self.out / "latency"), str(self.out / "variants")]
            cmd_roots = [r for r in roots if r not in {str(s["server_dir"]) for s in sl}]
        for p in psutil.process_iter(["pid", "name", "cmdline", "username"]):
            if p.pid == os.getpid():
                continue
            try:
                cwd = p.cwd()
                cmd = " ".join(p.info["cmdline"] or [])
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            if any(cwd == r or cwd.startswith(r + os.sep) for r in roots) or any(r in cmd for r in cmd_roots):
                if "overnight.py" in cmd or "analyze.py" in cmd:
                    continue
                mine.append(p)
        if not mine:
            return
        self.log(f"cleanup ({why}): stopping {len(mine)} leftover process(es): "
                 + ", ".join(f"{p.pid}:{p.info['name']}" for p in mine))
        for p in mine:
            try:
                p.send_signal(signal.SIGTERM)
            except psutil.NoSuchProcess:
                pass
        gone, alive = psutil.wait_procs(mine, timeout=60)
        for p in alive:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        if alive:
            self.log(f"  killed {len(alive)} that ignored SIGTERM")

    # ---------------------------------------------------------------- LM Studio
    def lms_env(self) -> dict:
        env = os.environ.copy()
        if self.mock:
            env["MOCK_LMS_URL"] = self.rest_root
        return env

    def lms_cmd(self, *args: str, timeout: float = 600) -> tuple[int, str]:
        if self.mock and not Path(self.lms).name.startswith("fake_lms"):
            raise RuntimeError("mock mode must use mock/fake_lms")
        try:
            r = subprocess.run([self.lms, *args], capture_output=True, text=True, timeout=timeout, env=self.lms_env())
        except subprocess.TimeoutExpired:
            self.log(f"  lms {' '.join(args)}: timed out after {timeout}s")
            return 124, ""
        out = (r.stdout + r.stderr).strip()
        self.log(f"  lms {' '.join(args)} -> rc {r.returncode}" + (f": {out.splitlines()[-1][:200]}" if out else ""))
        return r.returncode, r.stdout

    def unload_all(self) -> None:
        self.lms_cmd("unload", "--all", timeout=180)

    def listed_ids(self) -> list[str] | None:
        """Model identifiers the server lists, or None if it does not answer."""
        try:
            return [m.get("id") for m in (http_json(self.base_url + "/models", timeout=10) or {}).get("data", [])]
        except Exception:  # noqa: BLE001
            return None

    def ps_json(self) -> list[dict]:
        rc, out = self.lms_cmd("ps", "--json", timeout=60)
        try:
            return json.loads(out) if rc == 0 else []
        except json.JSONDecodeError:
            return []

    def prepare_model(self, model: str, variant: str | None) -> str:
        """unload all -> load model (+ variant) -> load embedding -> wait until listed -> check. Returns identifier."""
        mc = self.cfg["models"][model]
        ident = mc["identifier"]
        spec = self.variants["lmstudio"].get(variant) if variant else None
        self.touched_lms = True
        self.unload_all()
        if spec and spec.get("load") == "rest":
            body = {"model": mc["lms_load_key"], "context_length": mc["load_context_length"],
                    "parallel": self.cfg["lmstudio"]["max_concurrent_predictions"], **spec["rest"], "echo_load_config": True}
            self.log(f"  REST load (variant {variant}): POST {self.rest_root}/api/v1/models/load {json.dumps(body)}")
            self.last_load = {"method": "rest", "body": body, "variant": variant,
                              "embedding_argv": ["load", self.cfg["lmstudio"]["embedding_model"], "-y"]}
            resp = http_json(self.rest_root + "/api/v1/models/load", body, timeout=900)
            self.log(f"  -> {json.dumps(resp)[:400]}")
            llms = [r for r in self.ps_json() if r.get("type", "llm") == "llm" and r.get("identifier")]
            if len(llms) != 1:
                raise RuntimeError(f"REST load: expected 1 loaded LLM, found {[r.get('identifier') for r in llms]}")
            ident = llms[0]["identifier"]
            self.log(f"  variant instance identifier: {ident} (profiles for this step use it as the model name)")
        else:
            extra = list(spec.get("lms_extra", [])) if spec else []
            if any("<DRAFT_MODEL_KEY>" in x for x in extra):
                if not self.a.draft_model:
                    raise RuntimeError(f"variant {variant} needs --draft-model <lms model key>")
                extra = [x.replace("<DRAFT_MODEL_KEY>", self.a.draft_model) for x in extra]
            argv = ["load", mc["lms_load_key"], "--identifier", ident, "--context-length", str(mc["load_context_length"]),
                    "--gpu", "max", "--parallel", str(self.cfg["lmstudio"]["max_concurrent_predictions"]), *extra, "-y"]
            self.last_load = {"method": "lms", "argv": argv, "variant": variant,
                              "embedding_argv": ["load", self.cfg["lmstudio"]["embedding_model"], "-y"]}
            rc, _ = self.lms_cmd(*argv, timeout=900)
            if rc != 0:
                raise RuntimeError(f"lms load {mc['lms_load_key']} failed (rc {rc})")
        emb = self.cfg["lmstudio"]["embedding_model"]
        rc, _ = self.lms_cmd("load", emb, "-y", timeout=300)
        if rc != 0:
            self.warn(f"embedding model {emb} did not load (Mindcraft falls back to word overlap)")
        t_end = now() + 180
        while now() < t_end and ident not in (self.listed_ids() or []):
            time.sleep(2)
        if ident not in (self.listed_ids() or []):
            raise RuntimeError(f"{ident} not listed at {self.base_url}/models after loading")
        key = f"{model}|{variant or ''}"
        if key not in self.loaded_once and not self.a.skip_lms_check:
            self.loaded_once.add(key)
            cfgp = self.write_cfg(f"check_{model}{'_' + variant if variant else ''}", model, "on", variant, ident)
            rc = self.run_proc([sys.executable, HERE / "bench_wrappers.py", "lmstudio_check", "--cfg", cfgp,
                                "--out-root", self.out, "--lms-bin", self.lms, "--", "--model", model],
                               self.out / "logs" / f"lmstudio_check_{model}.log", 900, HERE, self.lms_env())
            if rc == 1:
                raise RuntimeError("lmstudio_check: model not usable (see logs/lmstudio_check_*.log)")
            if rc != 0:
                self.warn(f"lmstudio_check {model}{' ' + variant if variant else ''} reported a problem (rc {rc}); "
                          "see logs/lmstudio_check_*.log. Continuing.")
        return ident

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)
        self.state.setdefault("warnings", []).append(msg)
        self.save_state()
        self.log("WARNING: " + msg)

    # ---------------------------------------------------------------- setup
    def write_cfg(self, name: str, model: str, arm: str, variant: str | None, ident: str,
                  extra_settings: dict | None = None, server_seed=None, extra_kit: dict | None = None,
                  slot: dict | None = None) -> Path:
        """The config of one step. Campaign cells add extra_settings (the campaign's base and condition settings,
        after the arm's), server_seed (the pool world's seed, recorded as conditions.world.seed) and extra_kit; a
        parallel world its runner slot (tree copy, Minecraft and MindServer ports). Paths are relative to BENCH (the
        runners use BENCH / mindcraft.dir; relpaths)."""
        c = copy.deepcopy(self.cfg)
        tree = Path(slot["tree"]) if slot else self.tree
        c["mindcraft"]["dir"] = relpaths.rec_path(tree)
        c["mindcraft"]["settings_overrides"] = self.arm_overrides(arm, variant, model)
        if extra_settings:
            c["mindcraft"]["settings_overrides"].update(copy.deepcopy(extra_settings))
        if server_seed is not None:
            c["server"]["seed"] = worldpool.seed_str(server_seed)
        c["mindcraft"]["mindserver_port"] = int(slot["mindserver_port"]) if slot else self.a.mindserver_port
        c["server"]["properties"]["server-port"] = str(slot["mc_port"] if slot else self.a.mc_port)
        c["lmstudio"]["base_url"] = self.base_url
        if self.is_api(model):  # kit-side model entry (api_models.json); bench.config.json has only LM Studio models
            c["models"][model] = copy.deepcopy(self.api["models"][model])
            # LM Studio-only settings that do not apply: no context cap on API calls (claude.js sets max_tokens), and
            # the recorded LM Studio concurrency says N/A
            c["lmstudio"]["enforce_context_limit"] = False
            c["lmstudio"]["concurrency_setting_as_recorded"] = (
                f"N/A: {ident} is an Anthropic API model; no LM Studio LLM is loaded (LM Studio serves only the "
                f"embedding model {c['lmstudio']['embedding_model']})" if self.api_embedding(model) else
                f"N/A: {ident} is an Anthropic API model with no embedding model; LM Studio is not used")
        c["models"][model]["identifier"] = ident
        c["_kit"] = {"mock": self.mock, "arm": arm, "variant": variant, "tree": relpaths.rec_path(tree),
                     "out": relpaths.rec_path(self.out), "tree_source": relpaths.rec_path(self.state.get("tree_source")),
                     "kit": relpaths.rec_path(HERE), "runner_slot": slot["slot"] if slot else None,
                     "fix_switches": self.fix_switches() if arm == "off_fixes" else None}
        if self.last_load:
            c["_kit"]["load"] = dict(self.last_load)  # common/conditions.py records it as the LM Studio load flags
        if extra_kit:
            c["_kit"].update(copy.deepcopy(extra_kit))
        if self.is_api(model):
            c["_kit"]["api"] = {"provider": "anthropic", "model_key": model, "model": ident,
                                "base_url": self.mock_anthropic if self.mock else None,
                                "embedding": dict(self.emb_state), "key_source": self.api_key_source,
                                "max_usd": self.max_usd, "pricing": api_kit.pricing_for(ident, self.api)}
        p = self.out / "configs" / f"{name}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(relpaths.relativize(c), indent=2)
        if self.api_key and self.api_key in text:  # cannot happen (the key is never put in c); checked before writing
            raise RuntimeError(f"config {p.name} would contain the API key; refusing")
        if self.mock and "anthropic.com" in text:
            raise RuntimeError(f"mock mode config {p} mentions anthropic.com; refusing")
        p.write_text(text)
        if self.mock and ":1234" in p.read_text():
            raise RuntimeError(f"mock mode config {p} mentions port 1234; refusing")
        return p

    def profiles_dir(self, model: str, ident: str) -> Path:
        """Copies of BENCH/profiles/<model> (byte-identical unless the model name or, in mock mode, the URL differs)."""
        tag = "bench" if ident == self.cfg["models"][model]["identifier"] else f"id-{re.sub(r'[^A-Za-z0-9_.-]', '_', ident)}"
        d = self.out / "profiles" / tag
        dst = d / model
        if not dst.exists():
            dst.mkdir(parents=True)
            for f in sorted((BENCH / "profiles" / model).glob("*.json")):
                if not self.mock and tag == "bench":
                    shutil.copy2(f, dst / f.name)
                    continue
                prof = json.loads(f.read_text())
                if isinstance(prof.get("model"), dict) and f.name.startswith("agent_"):
                    prof["model"]["model"] = ident
                    if self.mock:
                        prof["model"]["url"] = self.base_url
                        if isinstance(prof.get("embedding"), dict):
                            prof["embedding"]["url"] = self.base_url
                (dst / f.name).write_text(json.dumps(prof, indent=4))
            if self.mock and ":1234" in "".join(p.read_text() for p in dst.glob("*.json")):
                raise RuntimeError(f"mock profiles in {dst} still mention port 1234")
        return d

    # ---------------------------------------------------------------- Anthropic API models
    def api_profiles_dir(self, model: str, ident: str) -> Path:
        """BENCH/profiles/<profiles_from> (qwen36: same names, modes and static-first `conversing`), with each agent's
        whole model block replaced by {api, model, params} from api_models.json: no url, no sampling params. Every
        API request goes through the run's API relay (api_relay.py; Q76a): bench_wrappers gives Mindcraft
        ANTHROPIC_BASE_URL = the relay, whose upstream is https://api.anthropic.com, or the fake Anthropic server in
        mock mode (so mock profiles have no model url either since 2026-11-28 night; a url would bypass the relay).
        The embedding block (LM Studio's nomic model) is kept, unless the entry has "embedding": null: then it is left
        out (Mindcraft gets no embedding model; LM Studio not used). Mock mode: the embedding url is the mock LM Studio.
        What they were written from (model block, source profiles' sha256, embedding url) is kept next to them in
        <model>.kit_spec.json and in state.json; on --resume, profiles written from anything else are moved aside
        (never deleted) and written again, with a warning."""
        spec = self.api["models"][model]
        src = BENCH / "profiles" / spec["profiles_from"]
        d = self.out / "profiles" / "api"
        dst = d / model
        block = {"api": spec["api"], "model": ident, "params": copy.deepcopy(spec.get("params") or {})}
        emb = self.api_embedding(model)
        want = {"model_block": block, "profiles_from": spec["profiles_from"],
                "source_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(src.glob("*.json"))},
                "embedding_url": self.base_url if self.mock and emb else None}
        if not emb:
            want["embedding_block"] = "left out (api_models.json embedding: null)"
        spec_path = d / f"{model}.kit_spec.json"
        if dst.exists():
            try:
                have = json.loads(spec_path.read_text())
            except (OSError, ValueError):
                have = None
            if have == want:
                return d
            aside = d / f"_old_{model}_{time.strftime('%Y%m%d-%H%M%S')}"
            shutil.move(str(dst), str(aside))
            if spec_path.exists():
                shutil.move(str(spec_path), str(aside / spec_path.name))
            changed = sorted(k for k in want if not have or have.get(k) != want[k])
            self.warn(f"API profiles for {model} were written from other settings ({', '.join(changed)} changed); "
                      f"written again from the current api_models.json; the old ones are in profiles/api/{aside.name}")
        dst.mkdir(parents=True)
        for f in sorted(src.glob("*.json")):
            prof = json.loads(f.read_text())
            if f.name.startswith("agent_") and isinstance(prof.get("model"), dict):
                prof["model"] = copy.deepcopy(block)   # replaced, not merged (no url, temperature or other leftovers)
                if not emb:
                    prof.pop("embedding", None)        # no embedding model: Mindcraft never calls LM Studio
                elif self.mock and isinstance(prof.get("embedding"), dict):
                    prof["embedding"]["url"] = self.base_url
            elif f.name == "profiles_meta.json":
                prof.update({"model_key": model, "identifier": ident, "api": spec["api"],
                             "derived_from": f"profiles/{spec['profiles_from']} (model block replaced by the overnight kit"
                                             + ("" if emb else "; embedding block left out") + ")",
                             "model_block": block})
            (dst / f.name).write_text(json.dumps(prof, indent=4) + "\n")
        text = "".join(p.read_text() for p in dst.glob("*.json"))
        if self.mock and (":1234" in text or "anthropic.com" in text):
            raise RuntimeError(f"mock API profiles in {dst} mention port 1234 or anthropic.com; refusing")
        if any("url" in (json.loads(p.read_text()).get("model") or {}) for p in dst.glob("agent_*.json")):
            raise RuntimeError(f"API profiles in {dst} have a model url; every request must go through the API relay")
        spec_path.write_text(json.dumps(want, indent=1))
        self.state.setdefault("api_profiles", {})[model] = {
            "spec_sha256": hashlib.sha256(json.dumps(want, sort_keys=True).encode()).hexdigest()[:16],
            "model_block": block, "written": time.strftime("%F %T")}
        return d

    def prepare_api(self, model: str) -> str:
        """API step: no LLM. If LM Studio answers: unload all, load only the embedding model, and make sure no LLM is
        resident. If it does not answer: warn, call no lms command, and record it (Mindcraft falls back to word-overlap
        example selection). A model with "embedding": null (api_models.json) has no embedding model: LM Studio is not
        used, so nothing is asked of it (no request, no lms command) and embedding_available is false whether it runs or
        not. Returns the API model id."""
        ident = self.api_ident(model)
        if not self.api_embedding(model):
            self.api_lms_ok = False   # no unload after the step either
            self.emb_state = {"configured": False, "available": False, "server": None, "model": None,
                              "reason": "no embedding model configured (api_models.json embedding: null); LM Studio "
                                        "is not used"}
            self.last_load = {"method": "api", "provider": "anthropic",
                              "llm": f"N/A: {ident} runs on the Anthropic API; no LM Studio LLM is loaded",
                              "embedding_argv": None}
            self.log(f"  {model}: no embedding model configured; LM Studio is not used (no lms command, no request)")
            return ident
        emb = self.cfg["lmstudio"]["embedding_model"]
        st: dict = {"server": self.base_url, "model": emb, "available": False}
        ids = self.listed_ids()
        self.api_lms_ok = ids is not None
        if ids is None:
            st["reason"] = f"LM Studio did not answer at {self.base_url}"
            self.warn(f"LM Studio is not reachable at {self.base_url}: no embedding model for {model}; Mindcraft falls "
                      "back to word-overlap example selection (recorded in run_meta.json api_model.embedding)")
        else:
            self.touched_lms = True
            self.unload_all()
            rc, _ = self.lms_cmd("load", emb, "-y", timeout=300)
            t_end = now() + 60
            while now() < t_end and emb not in (self.listed_ids() or []):
                time.sleep(2)
            llms = [r.get("identifier") for r in self.ps_json() if r.get("type", "llm") == "llm"]
            if llms:
                raise RuntimeError(f"LM Studio still has an LLM loaded ({llms}) after unload --all; an API trial must "
                                   "run with no LLM loaded")
            if emb in (self.listed_ids() or []):
                st["available"] = True
            else:
                st["reason"] = f"lms load {emb} -> rc {rc}, not listed at {self.base_url}/models"
                self.warn(f"embedding model {emb} did not load for {model} (Mindcraft falls back to word overlap)")
        self.emb_state = st
        self.last_load = {"method": "api", "provider": "anthropic",
                          "llm": f"N/A: {ident} runs on the Anthropic API; no LM Studio LLM is loaded",
                          "embedding_argv": ["load", emb, "-y"] if st["available"] else None}
        return ident

    def api_env(self) -> dict:
        """Env for bench_wrappers.py of an API step: no ANTHROPIC_* variable from the user's shell, no NODE_OPTIONS /
        NODE_DEBUG. The key is not in it: run_api_trial writes it to the child's stdin (--key-stdin), and
        bench_wrappers gives it only to `node main.js`."""
        return {k: v for k, v in self.lms_env().items()
                if not k.startswith("ANTHROPIC_") and k not in ("NODE_OPTIONS", "NODE_DEBUG", "OVERNIGHT_ANTHROPIC_API_KEY")}

    def api_run_dirs(self) -> list[Path]:
        """Every run folder of this night that may hold API calls (trials, the smoke trial, set-aside attempts)."""
        out: list[Path] = []
        for pat in ("stageB/*", "smoke/stageB/*", "worlds/*", "_set_aside/*"):
            out += [d for d in sorted(self.out.glob(pat)) if (d / "mindcraft").is_dir()]
        return out

    def api_ledger(self) -> list[dict]:
        """Per API run folder: USD so far (llm_call records at Haiku 5.5 prices; aborted calls estimated) and agent
        seconds (agents x time since Mindcraft started)."""
        rows = []
        for d in self.api_run_dirs():
            try:
                meta = json.loads((d / "run_meta.json").read_text())
            except (OSError, ValueError):
                meta = {}
            calls = api_kit.read_llm_calls(d)
            if not api_kit.is_api_run(meta, calls):
                continue
            s = api_kit.summarize_calls(calls, self.api, api_kit.run_write_ttl(meta))
            # the relay's usage counts (Q76a) feed the spend too: the larger of the two (api_kit.run_usd)
            spend = api_kit.run_usd(d, calls, self.api, api_kit.run_write_ttl(meta))
            k = (meta.get("plan") or {}).get("k")
            t0 = meta.get("t_mindcraft_start")
            # a run without t_end is still going or was cut off: its agent time ends at its last call, so a stopped
            # run does not keep adding agent-seconds (which would make the measured rate look cheaper)
            t1 = meta.get("t_end") or max([c.get("t_wall", 0) for c in calls] + [t0 or 0])
            kit = (meta.get("config_snapshot") or {}).get("_kit") or {}
            rows.append({"dir": d.name, "usd": spend["usd"], "agent_s": (k * max(0.0, t1 - t0)) if k and t0 is not None else 0.0,
                         "arm": kit.get("arm"), "model": (meta.get("plan") or {}).get("model"), "calls": s["calls"],
                         "usd_llm_call": spend["usd_llm_call"], "usd_relay": spend["usd_relay"]})
        return rows

    def api_rate(self, model: str, arm: str | None, ledger: list[dict]) -> tuple[float, str]:
        """USD per agent-second for a step of this model and arm: measured for that arm (>= 300 agent-seconds), else
        measured over all API trials so far (>= 120 agent-seconds), else the prior in api_models.json."""
        def rate(rows):
            a = sum(r["agent_s"] for r in rows)
            return (sum(r["usd"] for r in rows) / a, a) if a >= 120 else (None, a)
        same = [r for r in ledger if r["model"] == model]
        r_arm, a_arm = rate([r for r in same if r["arm"] == arm])
        if r_arm is not None and a_arm >= 300:
            return r_arm, f"measured, {arm} arm"
        r_all, _ = rate(same)
        if r_all is not None:
            return r_all, "measured, all API trials so far"
        override = getattr(self.a, "cost_prior_usd_per_agent_hour", None)
        if override is not None:
            return override / 3600, "prior from --cost-prior-usd-per-agent-hour"
        ident = self.api_ident(model)
        ttl = api_kit.write_ttl_of(self.api["models"][model].get("params"))
        scale = self.api["models"][model].get("cost_prior_scale")
        return (api_kit.prior_usd_per_agent_hour(self.api, ident, ttl, model) / 3600,
                "estimate from api_models.json cost_prior" + (f" x {scale:g} (cost_prior_scale)" if scale not in (None, 1) else ""))

    def project_usd(self, step: Step, ledger: list[dict]) -> float:
        if step.kind == "cell":   # campaign cell: K x N decisions at the campaign's USD per decision
            return campaign.project_cell_usd(step.kw["cell"], getattr(self, "camp_rate", None) or
                                             float(self.api["cost_prior"].get("usd_per_decision", 0.00056)))
        rate, _ = self.api_rate(step.model, step.arm, ledger)
        return rate * step.k * (self.window_s(step.kind == "smoke") + API_STOP_S)

    @staticmethod
    def pair_key(step: Step) -> tuple:
        return (step.model, step.k, step.variant)

    def _done_before(self, step: Step) -> bool:
        return bool(self.a.resume) and (self.state.get("steps", {}).get(step.name) or {}).get("status") == "done"

    def _fits_deadline(self, steps: list[Step], t0: float) -> set:
        """Names of the steps that would start (in this order, from t0) and end before --deadline."""
        if not self.deadline:
            return {s.name for s in steps}
        t, ok = t0, set()
        for s in steps:
            if self._done_before(s):
                continue
            if t + s.est_s <= self.deadline:
                ok.add(s.name)
                t += s.est_s
        return ok

    def _guard_decide(self, step: Step, rest: list[Step], spent: float, ledger: list[dict], pair_state: dict,
                      t0: float, rate_decline: dict) -> tuple[str | None, float, str]:
        """The cost guard's decision before an API step: (reason to skip it or None, projected USD, what was checked).
        Smoke trial: its own cost. A live trial is decided per pair (the arms of one model and K, run back to back as
        ABBA): a pair starts only if spend + the projected cost of all its trials still to run (not done in an earlier
        session, not cut by --deadline) fits under --max-usd; a pair that does not fit is skipped whole, so no trial is
        left without its partner. Pairs come in plan order (K10 before K3), so the K3 pair is the one dropped first.
        The later trial of a started pair only needs its own cost to fit; if it does not (its partner cost much more than
        projected), it is skipped and logged as unpaired. A pair the rate-limit check declined is skipped too."""
        cap = self.max_usd
        if step.kind == "smoke":
            need = self.project_usd(step, ledger)
            why = (f"cost guard: {usd(spent)} spent + {usd(need)} for the smoke trial > --max-usd {usd(cap)}"
                   if spent + need > cap else None)
            return why, need, f"smoke trial {usd(need)}"
        key = self.pair_key(step)
        st = pair_state.get(key)
        if st and st[0] == "declined":
            return st[1], 0.0, "pair skipped earlier"
        if st and st[0] == "started":
            need = self.project_usd(step, ledger)
            if spent + need > cap:
                return (f"cost guard: {usd(spent)} spent + {usd(need)} for {step.name} > --max-usd {usd(cap)}; its pair "
                        "had started, so the trial run before it is now UNPAIRED (it cost more than projected)"), need, \
                    f"{step.name} {usd(need)} (pair under way)"
            return None, need, f"{step.name} {usd(need)} (pair under way)"
        if key in rate_decline:
            pair_state[key] = ("declined", rate_decline[key])
            return rate_decline[key], 0.0, "rate limits"
        timed = self._fits_deadline([step, *rest], t0)
        names, members = set(), []
        for s in [step, *rest]:
            if (self.api_step(s) and self.pair_key(s) == key and s.name not in names and not self._done_before(s)
                    and s.name in timed):
                names.add(s.name)
                members.append(s)
        need = sum(self.project_usd(s, ledger) for s in members)
        what = f"pair {', '.join(s.name for s in members)} {usd(need)}"
        if spent + need > cap:
            why = (f"cost guard: {usd(spent)} spent + {usd(need)} projected for the pair "
                   f"{' + '.join(s.name for s in members)} > --max-usd {usd(cap)}; pair skipped")
            pair_state[key] = ("declined", why)
            return why, need, what
        pair_state[key] = ("started", None)
        return None, need, what

    def api_guard_before(self, step: Step, rest: list[Step]) -> str | None:
        """Before an API step: the rate-limit check (once the smoke trial has run), then _guard_decide."""
        self.api_rate_check()
        ledger = self.api_ledger()
        spent = sum(r["usd"] for r in ledger)
        why, need, what = self._guard_decide(step, rest, spent, ledger, self.pair_state, now(), self.rate_decline)
        api = self.state.setdefault("api", {})
        api.update({"spent_usd": round(spent, 4), "max_usd": self.max_usd})
        api.setdefault("pairs", {})
        for (m, k, v), st in self.pair_state.items():
            api["pairs"][f"{m}-K{k}" + (f"-{v}" if v else "")] = st[0] + (f": {st[1]}" if st[1] else "")
        self.log(f"  cost guard: {usd(spent)} spent tonight; {what}; cap {usd(self.max_usd)} -> "
                 + ("run" if not why else "skip"))
        return why

    def api_rate_check(self) -> None:
        """After the smoke trial (also on --resume): the smoke trial's per-agent request and token rates x K against
        the per-minute limits in the anthropic-ratelimit-* headers claude.js logged. Above RATE_WARN of a limit: a loud
        warning (kit_log, state.json, comparison.md); above RATE_SKIP: that K's pair is skipped with the reason."""
        for model in sorted({s.model for s in self.plan if self.api_step(s)}):
            if model in self.rate_checked:
                continue
            d = self.out / "smoke" / "stageB" / f"{model}_K1_smoke"
            if not (d / "run_meta.json").exists():
                continue
            try:
                meta = json.loads((d / "run_meta.json").read_text())
            except (OSError, ValueError):
                continue
            calls = api_kit.read_llm_calls(d)
            if not any(c.get("ok") for c in calls) or not meta.get("t_end"):
                continue
            self.rate_checked.add(model)
            rec: dict = {"model": model, "smoke_run": d.name}
            limits = api_kit.latest_rate_limits(calls)
            rec["limits_per_min"] = limits
            if not limits:
                self.log(f"  rate limits ({model}): the smoke trial's responses had no anthropic-ratelimit-* headers; "
                         "not checked")
                self.state.setdefault("api", {}).setdefault("rate_limits", {})[model] = rec
                continue
            t0, te = meta.get("t_measure_start"), meta.get("t_measure_end")
            t1 = min(te, meta.get("t_stop_begin") or te) if te else None
            demand = api_kit.per_agent_demand(calls, 1, t0, t1) if t0 and t1 else None
            if demand is None:   # no call in the measured window: the whole run since Mindcraft started
                ts = meta.get("t_mindcraft_start") or 0
                demand = api_kit.per_agent_demand(calls, 1, ts, max(c.get("t_wall", 0) for c in calls))
            rec["per_agent_per_min"] = demand
            rec["projections"] = []
            if not demand:
                self.state.setdefault("api", {}).setdefault("rate_limits", {})[model] = rec
                continue
            ks = sorted({s.k for s in self.plan if self.api_step(s) and s.kind == "stageB" and s.model == model},
                        reverse=True)
            for k in ks:
                pr = api_kit.rate_projection(limits, demand, k)
                rec["projections"].append(pr)
                parts = "; ".join(f"{n.replace('_', ' ')} {r['demand_per_min']:,}/min of {r['limit_per_min']:,} "
                                  f"({r['share']:.0%})" for n, r in pr["limits"].items())
                if pr["decision"] == "ok":
                    self.log(f"  rate limits ({model} K={k}): projected {parts} - fine")
                    continue
                msg = (f"!!! RATE LIMITS ({model} K={k}): projected {parts}; worst {pr['worst_share']:.0%} of a limit")
                if pr["decision"] == "skip":
                    reason = (f"rate limits: at K={k} the projected demand is {pr['worst_share']:.0%} of the account's "
                              f"limit (> {api_kit.RATE_SKIP:.0%}; {parts}); pair skipped")
                    for v in {s.variant for s in self.plan if self.api_step(s) and s.model == model and s.k == k}:
                        self.rate_decline[(model, k, v)] = reason
                    msg += f" > {api_kit.RATE_SKIP:.0%}: the K={k} pair is SKIPPED"
                else:
                    msg += (f" > {api_kit.RATE_WARN:.0%}: expect 429s; a throttled trial measures the limit, not the "
                            "setup (analyze.py flags it)")
                self.warn(msg)
            self.state.setdefault("api", {}).setdefault("rate_limits", {})[model] = rec
            self.save_state()

    def api_monitor(self, step: Step, run_dir: Path):
        """Called by run_proc while an API trial runs. Every 5 s (smoke) or 15 s: stop on an API error that no retry
        fixes. Every --guard-every-s: log the spend and stop the trial when the night's spend plus the projected rest
        of this trial (plus two check intervals of margin) would exceed --max-usd."""
        smoke = step.kind == "smoke"
        st = {"err": 0.0, "cost": now()}
        t_step0 = now()
        every = float(getattr(self.a, "guard_every_s", 60))

        def _mon() -> str | None:
            t = now()
            if t - st["err"] < (5 if smoke else 15):
                return None
            st["err"] = t
            fatal = api_kit.fatal_api_error(api_kit.read_llm_calls(run_dir), smoke)
            if fatal:
                self.api_halt = f"{step.name}: {fatal}"
                self.log(f"  !! {self.api_halt}")
                return "API error that no retry fixes"
            if t - st["cost"] < every:
                return None
            st["cost"] = t
            ledger = self.api_ledger()
            spent = sum(r["usd"] for r in ledger)
            rate, src = self.api_rate(step.model, step.arm, ledger)
            try:
                end = json.loads((run_dir / "run_meta.json").read_text()).get("t_measure_end")
            except (OSError, ValueError):
                end = None
            end = end or (t_step0 + getattr(self.a, "cooldown_s", 0) + 90 + self.window_s(smoke))
            cur = rate * step.k * max(0.0, end + API_STOP_S - t)
            margin = rate * step.k * 2 * every
            later = sum(self.project_usd(s, ledger) for s in self.queue if self.api_step(s))
            self.log(f"  cost guard: {usd(spent)} spent tonight; rest of this trial ~{usd(cur)}; later API steps "
                     f"~{usd(later)}; cap {usd(self.max_usd)} ({src}: ${rate * 3600:.2f}/agent-h)")
            self.state.setdefault("api", {}).update({"spent_usd": round(spent, 4), "max_usd": self.max_usd})
            if spent + cur + margin > self.max_usd:
                self.api_halt = (f"cost guard: {usd(spent)} spent + ~{usd(cur)} for the rest of {step.name} + {usd(margin)} "
                                 f"margin > --max-usd {usd(self.max_usd)}; trial stopped")
                self.log(f"  !! {self.api_halt}")
                return "cost guard"
            if spent + cur + later > self.max_usd:
                self.log("  cost guard: the later API steps do not all fit under the cap at this rate; they are decided "
                         "pair by pair before each starts")
            return None
        return _mon

    def api_health(self, run_dir: Path, smoke: bool) -> tuple[int, str]:
        """0 ok; 1 API problem (an error no retry fixes, or no successful call); 2 no API call at all (Mindcraft or
        Paper did not get that far). Smoke: the whole run counts; a main trial: its measured window, where at most
        half of the calls may fail."""
        calls = api_kit.read_llm_calls(run_dir)
        try:
            meta = json.loads((run_dir / "run_meta.json").read_text())
        except (OSError, ValueError):
            meta = {}
        s_all = api_kit.summarize_calls(calls, self.api, api_kit.run_write_ttl(meta))
        fatal = api_kit.fatal_api_error(calls, smoke)
        if fatal:
            return 1, fatal
        if not calls:
            return 2, "no API call was made"
        if not s_all["ok"]:
            return 1, f"no successful API call ({s_all['failed']} failed; HTTP errors {s_all['http_errors_by_status']})"
        cost = f"${s_all['usd_total']:.3f} for the whole run"
        if smoke:
            ok = [c for c in calls if c.get("ok")]
            if any(c.get("input_tokens") is None or c.get("completion_tokens") is None for c in ok):
                return 1, "successful calls without usage fields (the cost guard could not count them)"
            if s_all["unpriced_calls"]:
                models = sorted({str(c.get("model")) for c in ok if not api_kit.pricing_for(c.get("model"), self.api)})
                return 1, (f"{s_all['unpriced_calls']} successful calls of {models} have no price in api_models.json "
                           "(the cost guard could not count them)")
            return 0, (f"API ok: {s_all['ok']} successful calls, {s_all['failed']} failed, cache read share "
                       f"{s_all['cache_read_share']}, {cost}")
        t0, te = meta.get("t_measure_start"), meta.get("t_measure_end")
        t1 = min(te, meta.get("t_stop_begin") or te) if te else None
        w = api_kit.summarize_calls(calls, self.api, api_kit.run_write_ttl(meta), t0, t1)
        if not w["ok"]:
            return 1, "no successful API call in the measured window"
        tried = w["ok"] + w["failed"]
        if w["failed"] / tried > 0.5:
            return 1, f"{w['failed']} of {tried} API calls failed in the measured window ({w['http_errors_by_status']})"
        return 0, f"API ok: {w['ok']} successful calls in the measured window, {w['failed']} failed; {cost}"

    def run_api_trial(self, step: Step) -> tuple[bool, str]:
        """A live trial (or the smoke trial) of an API model through the bench runner; see run_stage_b."""
        a = self.a
        smoke = step.kind == "smoke"
        label = "smoke" if smoke else step.arm
        root = self.out / "smoke" if smoke else self.out
        run_dir = root / "stageB" / f"{step.model}_K{step.k}_{label}"
        if run_dir.exists():
            rc, msg = run_health.check(run_dir)
            arc, amsg = self.api_health(run_dir, smoke)
            if rc == 0 and arc == 0 and self.a.resume:
                return True, f"already done ({msg}; {amsg})"
            self.set_aside(run_dir, "earlier_attempt")
        ident = self.prepare_api(step.model)
        cfgp = self.write_cfg(step.name, step.model, step.arm, None, ident)
        prof = self.api_profiles_dir(step.model, ident)
        if a.cooldown_s:
            self.log(f"  cool-down {a.cooldown_s}s")
            self._sleep(a.cooldown_s)
        warm, meas = ((int(a.smoke_warmup_s), int(a.smoke_measure_s)) if smoke
                      else (int(a.warmup_min * 60), int(a.measure_min * 60)))
        cmd = [sys.executable, HERE / "bench_wrappers.py", "stage_b", "--cfg", cfgp, "--out-root", root,
               "--server-dir", self.server_dir, "--profiles-dir", prof, "--lms-bin", self.lms]
        if a.clean_world:
            cmd += ["--clean-world", a.clean_world]
        if a.allow_battery:
            cmd += ["--allow-battery"]
        cmd += ["--", "--model", step.model, "--k", str(step.k), "--warmup", str(warm), "--measure", str(meas),
                "--label", label]
        t0 = now()
        cmd.insert(cmd.index("--"), "--key-stdin")
        rc = self.run_proc(cmd, self.out / "logs" / f"{step.name}.log", warm + meas + (600 if smoke else 1500), HERE,
                           self.api_env(), monitor=self.api_monitor(step, run_dir), stdin_data=(self.api_key or "") + "\n")
        hrc, hmsg = run_health.check(run_dir) if run_dir.exists() else (2, "missing")
        arc, amsg = self.api_health(run_dir, smoke) if run_dir.exists() else (2, "missing")
        self.log(f"  health {run_dir.name}: {hmsg}; {amsg}")
        rec = {"step": step.name, "attempt": step.attempt, "model": step.model, "k": step.k, "arm": step.arm,
               "variant": None, "identifier": ident, "api": "anthropic", "smoke": smoke, "tree": str(self.tree),
               "config": str(cfgp), "profiles": str(prof), "rc": rc, "health_rc": hrc, "health": hmsg,
               "api_health_rc": arc, "api_health": amsg, "embedding": dict(self.emb_state), "t_start": t0,
               "t_end": now(), "mock": self.mock}
        if run_dir.exists():
            (run_dir / "kit_step.json").write_text(json.dumps(relpaths.relativize(rec), indent=2))
        if rc == 0 and hrc == 0 and arc == 0:
            return True, f"{hmsg}; {amsg}"
        if smoke and not self.api_halt:
            calls = api_kit.read_llm_calls(run_dir) if run_dir.exists() else []
            fatal = api_kit.fatal_api_error(calls, smoke=True) or ("no price in api_models.json" in amsg and amsg)
            if fatal or step.attempt > 1:
                self.api_halt = f"the API smoke trial failed ({amsg if arc else hmsg}); no API trial was started"
            else:  # only retryable trouble (429/529/5xx, a slow start): wait, then the smoke trial runs once more
                wait = float(getattr(a, "smoke_retry_wait_s", 60))
                self.log(f"  the smoke trial failed without an error that rules the API out ({amsg if arc else hmsg}); "
                         f"it runs once more after {wait:g} s")
                self._sleep(wait)
        if run_dir.exists():
            self.set_aside(run_dir, "api_halted" if self.api_halt else ("api_error" if arc == 1 else f"failed_rc{rc}"))
        return False, f"rc {rc}; {hmsg}; {amsg}"

    def scan_key(self, when: str) -> bool:
        """Is the API key anywhere under the output folder? Loud stop if so (files are left as they are)."""
        if not self.api_key:
            return True
        t0 = now()
        hits = api_kit.scan_for_secret(self.out, self.api_key)
        took = now() - t0
        self.state.setdefault("key_scans", []).append({"when": when, "t": now(), "files_with_key": len(hits),
                                                      "took_s": round(took, 1)})
        if not hits:
            self.log(f"  key scan ({when}): the API key is in no file under {self.out.name}/ ({took:.0f} s)")
            self.save_state()
            return True
        self.halt_all = f"the API key was found in {len(hits)} file(s) of the output folder ({when})"
        self.state["key_leak"] = {"when": when, "files": hits[:200]}
        self.save_state()
        bar = "#" * 110
        self.log(bar)
        self.log(f"### API KEY FOUND ON DISK ({when}): {len(hits)} file(s) under {self.out} contain the API key:")
        for h in hits[:50]:
            self.log(f"###   {h}")
        self.log("### Stopping the night now: no further step runs. Nothing was deleted or changed. Treat the key as")
        self.log("### exposed: delete or redact these files yourself, and revoke/rotate the key in the Anthropic Console.")
        self.log(bar)
        return False

    def freeze_tree(self) -> None:
        src = Path(self.a.tree).resolve() if self.a.tree else REPO
        self.state["tree_source"] = str(src)
        if (self.tree / "main.js").exists():
            self.log(f"tree: reusing {self.tree}")
            return
        self.log(f"tree: freezing {src} -> {self.tree} (node_modules linked, bots/ data left out)")
        self.tree.mkdir(parents=True)
        cmd = ["rsync", "-a", "--include=/bots/", "--include=/bots/*Template.js", "--exclude=/bots/*"]
        cmd += [f"--exclude={x}" for x in TREE_EXCLUDES] + [f"{src}/", f"{self.tree}/"]
        subprocess.run(cmd, check=True)
        nm = (src / "node_modules").resolve()
        os.symlink(nm, self.tree / "node_modules")
        info = self.out / "tree_info"
        info.mkdir(exist_ok=True)
        if (self.tree / ".git").exists():
            for name, args in (("git_head.txt", ["rev-parse", "HEAD"]), ("git_status.txt", ["status", "--porcelain"]),
                               ("git_diff.patch", ["diff", "HEAD"])):
                r = subprocess.run(["git", "--no-optional-locks", "-C", str(self.tree), *args], capture_output=True, text=True)
                (info / name).write_text(r.stdout)
        man = subprocess.run(["bash", "-c", "cd \"$0\" && find src settings.js main.js profiles -type f -print0 | sort -z | "
                              "xargs -0 shasum -a 256", str(self.tree)], capture_output=True, text=True)
        (info / "manifest_sha256.txt").write_text(man.stdout)
        self.save_state()

    def prepare_server(self, server_dir: Path | None = None, mc_port: int | None = None) -> None:
        """A Paper working copy (default server_work; a parallel world's slot has its own) with this kit's port."""
        sd = Path(server_dir) if server_dir is not None else self.server_dir
        port = int(mc_port if mc_port is not None else self.a.mc_port)
        src = Path(self.a.server_src).resolve() if self.a.server_src else BENCH / "server" / "live"
        jar = self.cfg["server"]["paper_jar"]
        if (sd / jar).exists() and (sd / "server.properties").exists():
            self.log(f"server: reusing {sd}")
        else:
            self.log(f"server: copying Paper files from {src} -> {sd} (no worlds, no logs)")
            sd.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / jar, sd / jar)
            for f in SERVER_FILES:
                s = src / f
                if s.is_dir():
                    shutil.copytree(s, sd / f, symlinks=True)
                elif s.exists():
                    shutil.copy2(s, sd / f)
        # same server.properties as setup/prepare_server.py writes, with this kit's port
        s = self.cfg["server"]
        props = dict(s["properties"])
        props.update({"level-seed": str(s["seed"]), "level-name": "world", "server-port": str(port),
                      "server-ip": "127.0.0.1", "online-mode": "false"})
        (sd / "server.properties").write_text(
            "# written by research/optimization/overnight (same keys as setup/prepare_server.py) - LOCAL ONLY\n"
            + "".join(f"{k}={v}\n" for k, v in props.items()))
        bk = sd / "bukkit.yml"
        if bk.exists():   # setup/prepare_server.py tune_bukkit(): bots log in back-to-back from 127.0.0.1
            bk.write_text(re.sub(r"(connection-throttle:\s*)-?\d+", r"\g<1>-1", bk.read_text()))
        if not (sd / "eula.txt").exists() or "eula=true" not in (sd / "eula.txt").read_text():
            raise RuntimeError(f"{sd}/eula.txt missing or not accepted (copy it from {src})")
        for d in WORLD_DIRS:
            if (sd / d).exists():
                dest = self.out / "_set_aside" / f"leftover_{sd.parent.name}_{d}_{time.strftime('%Y%m%d-%H%M%S')}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(sd / d), str(dest))
                self.log(f"server: moved leftover world {d} -> {dest}")

    def preflight(self) -> bool:
        ok = True

        def item(state: str, what: str, detail: str = "") -> None:
            nonlocal ok
            if state == "FAIL":
                ok = False
            if state == "WARN":
                self.warnings.append(f"{what}: {detail}")
            self.log(f"  [{state}] {what}{': ' + detail if detail else ''}")

        self.log("preflight:")
        item("OK" if sys.prefix != sys.base_prefix else "WARN", "python", f"{sys.executable}")
        nv = node_version()
        item("OK" if nv and nv.startswith("22.") else "FAIL", "node", f"v{nv}")
        java = resolve_java(self.cfg)
        item("OK" if java else "FAIL", "java", str(java))
        # an API-only plan needs LM Studio only for the embedding model; without it Mindcraft uses word overlap. A plan
        # whose every step is an API model with "embedding": null does not use LM Studio at all: no lms call, no request
        needs_lms = any(s.kind in ("stageB", "latency", "sim", "probe") and not self.is_api(s.model) for s in self.plan)
        uses_lms = self.plan_needs_lms()
        miss = "FAIL" if needs_lms else "WARN"
        if not uses_lms:
            item("OK", "LM Studio", "not used: every model of the plan runs on the Anthropic API with no embedding model "
                 "(api_models.json embedding: null); no lms command, no request to LM Studio, it need not run")
            ids = None
        else:
            item("OK" if Path(self.lms).exists() else miss, "lms CLI", self.lms + (" (MOCK)" if self.mock else ""))
            ids = self.listed_ids()
            item("OK" if ids is not None else miss, "LM Studio server" + (" (MOCK)" if self.mock else ""),
                 f"{self.base_url} answers; loaded now: {ids}" if ids is not None else f"{self.base_url} does not answer "
                 "(start LM Studio and its server: lms server start)" + ("" if needs_lms else
                 "; API trials then run without the embedding model (word-overlap example selection, recorded)"))
        if uses_lms and not self.mock and (ids is not None or needs_lms):
            rc, out = self.lms_cmd("ls", timeout=60)
            for m in self.models():
                if self.is_api(m):
                    continue
                key = self.cfg["models"][m]["lms_load_key"]
                item("OK" if key.lower() in out.lower() else "WARN", f"model {m} downloaded", key)
            emb = self.cfg["lmstudio"]["embedding_model"]
            if not needs_lms:
                item("OK" if emb.lower() in out.lower() else "WARN", "embedding model downloaded", emb)
        if any(self.api_step(s) for s in self.plan):
            self.preflight_api(item)
        free = shutil.disk_usage(self.out).free / 1e9
        item("OK" if free >= 15 else ("WARN" if free >= 5 else "FAIL"), "disk free", f"{free:.0f} GB (swap and worlds need room)")
        try:
            import psutil
            sw = psutil.swap_memory().used / 1e9
            item("OK" if sw <= 1.0 else "WARN", "swap in use", f"{sw:.1f} GB" + ("" if sw <= 1.0 else
                 " - restart the Mac first (PRE_RUN_CHECKLIST step 1); the summary flags runs that start with swap"))
        except ImportError:
            item("FAIL", "psutil", "missing (use BENCH/.venv/bin/python, as run_all.sh does)")
        bs = battery_state()
        if self.a.plan in ("campaign", "capacity"):   # Q71 (2026-11-28): battery is not an error; below 10% it is
            lim = float(halt_watch.DEFAULTS["battery_min_pct"])
            low = bs.get("ac") is False and isinstance(bs.get("pct"), (int, float)) and bs["pct"] < lim
            item("OK" if bs.get("ac") is True else ("FAIL" if low and not self.a.allow_battery else "WARN"), "power",
                 "AC" if bs.get("ac") is True else (f"battery {bs.get('pct')}%" + (
                     f" - below {lim:g}%, a world would halt at once; plug in" if low else
                     " (not an error, QUESTIONS.md Q71; a world halts only if the battery drops below "
                     f"{lim:g}%; plug in for long worlds)") if bs.get("ac") is False else "unknown"))
        else:
            ac = on_ac_power()
            item("OK" if ac else ("WARN" if self.a.allow_battery else "FAIL"), "power", "AC" if ac else "battery/unknown")
        # run_all.sh and run() hold caffeinate (-i -m -s) for the whole night, which stops idle sleep. Closing the lid
        # still sleeps a MacBook without an external display (pmset log 2026-11-24 01:30 'Clamshell Sleep', then
        # maintenance sleeps); every sleep disconnects and restarts the agents. Only SleepDisabled stops that.
        ss = sleep_settings()
        if ss["sleep_disabled"]:
            item("OK", "sleep", "SleepDisabled=1 (lid close does not sleep the Mac)")
        else:
            item("WARN", "sleep", "caffeinate keeps the Mac out of idle sleep, but closing the lid still sleeps it"
                 + (" (the lid is closed now)" if ss["lid_closed"] else "")
                 + ". Keep the lid open, or run `sudo pmset -a disablesleep 1` before and `sudo pmset -a disablesleep 0`"
                 " after the night. Steps hit by a sleep are marked in kit_log.txt")
        if self.slots:   # parallel worlds: every runner slot's ports (allocated free, distinct)
            for sl in self.slots:
                for p in (sl["mc_port"], sl["mindserver_port"]):
                    item("OK" if port_free(p) else "FAIL", f"port {p} (slot {sl['slot']})", "free" if port_free(p) else "busy")
        else:
            for p in (self.a.mc_port, self.a.mindserver_port):
                item("OK" if port_free(p) else "FAIL", f"port {p}", "free" if port_free(p) else "busy")
        cw = Path(self.a.clean_world) if self.a.clean_world else BENCH / "server" / "clean_world"
        item("OK" if (cw / "world").exists() else "FAIL", "clean world", str(cw))
        item("OK" if (self.tree / "src" / "bench" / "bench_log.js").exists() else "FAIL", "bench hooks in tree", str(self.tree))
        item("OK" if '"extended_commands"' in (self.tree / "settings.js").read_text() else "FAIL", "extended_commands setting in tree")
        # flag-off identity guard: command docs, skill docs and parses vs the pre-Tier-1 baseline
        chk = self.out / "checks"
        chk.mkdir(exist_ok=True)
        r = subprocess.run(["node", str(HERE / "tools" / "dump_docs.mjs"), str(self.tree), str(chk / "docs_flag_off.json")],
                           cwd=chk, capture_output=True, text=True, timeout=300)
        same = r.returncode == 0 and (chk / "docs_flag_off.json").read_bytes() == (HERE / "tools" / "docs_base.json").read_bytes()
        self.state["flag_off_docs_identical"] = same
        item("OK" if same else "WARN", "flag-off command/skill docs identical to pre-Tier-1 baseline",
             "yes" if same else f"NO (rc {r.returncode}) - the OFF arm may not equal the old command set; see checks/")
        self.check_arms(item, chk)
        if "latency" in {s.kind for s in self.plan} or any(s.kind == "sim" for s in self.plan):
            b = LAT / "_trees" / "tier1_snap"
            if not (b / "src").exists():
                subprocess.run(["bash", str(LAT / "prepare_trees.sh")], check=False)
            item("OK" if (b / "src").exists() else "WARN", "latency config B tree", str(b))
        if self.a.run_tests:
            t0 = now()
            r = subprocess.run(["bash", "-c", "node --test tests/*.test.js"], cwd=self.tree, capture_output=True, text=True)
            (chk / "unit_tests.txt").write_text(r.stdout + r.stderr)
            m = re.search(r"# pass (\d+)[\s\S]*# fail (\d+)", r.stdout)
            item("OK" if r.returncode == 0 else "WARN", "unit tests in frozen tree",
                 f"{m.group(1)} pass / {m.group(2)} fail in {now() - t0:.0f}s" if m else f"rc {r.returncode}")
        self.save_state()
        return ok

    def preflight_api(self, item) -> None:
        """API steps: where the key came from (never the key), the fake server in mock mode, ANTHROPIC_* variables from
        the shell that are dropped, the API profiles, and the plan's projected cost against --max-usd."""
        item("OK", "Anthropic API key", f"from {self.api_key_source} ({len(self.api_key or '')} characters; handed only "
             "to the Mindcraft process, never written)")
        dropped = sorted(k for k in os.environ if k.startswith("ANTHROPIC_"))
        if dropped:
            item("WARN", "ANTHROPIC_* variables in this shell", f"{dropped} are not passed to Mindcraft (the run uses "
                 "only the key above and the SDK's default endpoint)")
        if self.mock:
            try:
                stats = http_json(self.mock_anthropic + "/__mock/stats", timeout=5)
                item("OK", "fake Anthropic server (MOCK)", f"{self.mock_anthropic} answers ({stats.get('requests', 0)} "
                     "requests so far)")
            except Exception as e:  # noqa: BLE001
                item("FAIL", "fake Anthropic server (MOCK)", f"{self.mock_anthropic} does not answer: {e}")
        for m in [m for m in self.models() if self.is_api(m)]:
            try:
                d = self.api_profiles_dir(m, self.api_ident(m)) / m
                p = json.loads((d / "agent_01.json").read_text())
                item("OK", f"API profiles {m}", f"{d.relative_to(self.out)}: model {json.dumps(p['model'])}")
            except Exception as e:  # noqa: BLE001
                item("FAIL", f"API profiles {m}", f"{type(e).__name__}: {e}")
        ledger = self.api_ledger()
        spent = sum(r["usd"] for r in ledger)
        proj = sum(self.project_usd(s, ledger) for s in self.plan if self.api_step(s))
        item("OK" if spent + proj <= self.max_usd else "WARN", "projected API cost",
             f"{usd(proj)} for the plan" + (f" + {usd(spent)} already spent" if spent else "")
             + f" vs --max-usd {usd(self.max_usd)}" + ("" if spent + proj <= self.max_usd else
                                                      " - at this estimate the cost guard skips the API steps after the "
                                                      "smoke trial, unless the smoke trial measures a lower cost"))

    def check_arms(self, item, chk: Path) -> None:
        """Each live-trial arm's effective sub-settings and gates in the frozen tree (state.json "arms"). The OFF arm
        must be a pure baseline: its gates equal the flag-off reference (extended_commands false, every switch of its
        family left out), and its command/skill docs, rendered with the OFF arm's settings, equal the pre-Tier-1
        docs. --settings-json may change the baseline on purpose; then a difference is a warning, not a failure."""
        arms = [x for x in self.arms() if any(s.kind == "stageB" and s.arm == x for s in self.plan)]
        if not arms:
            return
        base = self.cfg["mindcraft"]["settings_overrides"]
        ref = conditions.reference_off_settings(base, self.tree)
        self.state["arms"] = {}
        for arm in arms:
            so = self.arm_overrides(arm)
            cmp = conditions.compare_gates(self.tree, so, ref)
            eff = conditions.effective_settings(self.tree, so, with_gates=False)
            rec = {"settings_overrides": so, "sub_settings": eff.get("sub_settings"), "gates": cmp.get("gates_a"),
                   "gates_differing_from_flag_off_reference": cmp.get("differences"), "error": cmp.get("error")}
            self.state["arms"][arm] = rec
            (chk / f"arm_{arm}.json").write_text(json.dumps(rec, indent=1, default=str))
            on = sorted(k for k, v in (rec["sub_settings"] or {}).items() if v is True)
            self.log(f"  arm {arm}: sub-settings on: {on or 'none'}; gates differing from flag-off: "
                     f"{sorted((cmp.get('differences') or {}).keys()) or 'none'}")
            if arm != "off":
                continue
            if cmp.get("error"):
                item("FAIL", "OFF arm is a pure baseline", f"could not evaluate the gates: {cmp['error']}")
                continue
            subs_on = [k for k, v in (rec["sub_settings"] or {}).items()
                       if (v is True) or (k in conditions.BASELINE_VALUES and v != conditions.BASELINE_VALUES[k])]
            # a key the pre-Tier-1 settings.js does not have, set to something other than the old behaviour (a new
            # switch the rules in conditions.py do not know yet, turned on in bench.config.json)
            try:
                known = set(conditions.settings_defaults(PRE_TIER1_TREE))
                unknown = conditions.unknown_non_baseline_keys(so, known, self.tree)
            except Exception as e:  # noqa: BLE001  (the gate and docs checks below still decide)
                unknown = {}
                item("WARN", "OFF arm: new settings check", f"could not read {PRE_TIER1_TREE}/settings.js: "
                     f"{type(e).__name__}: {e}"[:300])
            rec["unknown_non_baseline_keys"] = unknown
            (chk / "arm_off.json").write_text(json.dumps(rec, indent=1, default=str))
            sj = chk / "arm_off_settings.json"
            sj.write_text(json.dumps({**conditions.settings_defaults(self.tree), **so}, default=str))
            r = subprocess.run(["node", str(HERE / "tools" / "dump_docs.mjs"), str(self.tree), str(chk / "docs_off_arm.json"),
                               str(sj)], cwd=chk, capture_output=True, text=True, timeout=300)
            docs_same = r.returncode == 0 and (chk / "docs_off_arm.json").read_bytes() == (HERE / "tools" / "docs_base.json").read_bytes()
            pure = cmp.get("same") and not subs_on and docs_same and not unknown
            self.state["off_arm_pure_baseline"] = bool(pure)
            detail = ("yes: extended_commands false and every switch of its family off; gates equal the flag-off "
                      "reference; no other new setting on; docs with these settings equal the pre-Tier-1 docs") if pure else (
                f"NO: sub-settings on {subs_on}, gates differing {sorted((cmp.get('differences') or {}).keys())}, "
                f"settings unknown to the pre-Tier-1 tree and not off {unknown}, "
                f"docs identical {docs_same} (rc {r.returncode}); see checks/arm_off.json")
            item("OK" if pure else ("WARN" if self.a.settings_json else "FAIL"), "OFF arm is a pure baseline", detail)

    # ---------------------------------------------------------------- steps
    def can_run(self, step: Step, rest: list[Step] | None = None) -> str | None:
        if (self.out / "STOP").exists():
            return "STOP file"
        if self.stop_requested:
            return "stop requested (Ctrl-C)"
        if self.halt_all:
            return self.halt_all
        if self.deadline and now() + step.est_s > self.deadline:
            return f"would end after the deadline {hm(self.deadline)}"
        if self.api_step(step):
            if self.api_halt:
                return self.api_halt
            return self.api_guard_before(step, rest or [])
        return None

    def set_aside(self, run_dir: Path, reason: str) -> None:
        if run_dir.exists():
            dest = self.out / "_set_aside" / f"{run_dir.name}__{reason}_{time.strftime('%Y%m%d-%H%M%S')}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(run_dir), str(dest))
            self.log(f"  set aside {run_dir.name} -> {dest}")

    def run_stage_b(self, step: Step) -> tuple[bool, str]:
        if self.is_api(step.model):
            return self.run_api_trial(step)
        a = self.a
        label = step.arm + (f"_v-{step.variant}" if step.variant else "")
        run_dir = self.out / "stageB" / f"{step.model}_K{step.k}_{label}"
        if run_dir.exists():
            rc, msg = run_health.check(run_dir)
            if rc == 0 and self.a.resume:
                return True, f"already done ({msg})"
            self.set_aside(run_dir, "earlier_attempt")
        ident = self.prepare_model(step.model, step.variant)
        cfgp = self.write_cfg(step.name, step.model, step.arm, step.variant, ident)
        prof = self.profiles_dir(step.model, ident)
        if a.cooldown_s:
            self.log(f"  cool-down {a.cooldown_s}s")
            self._sleep(a.cooldown_s)
        cmd = [sys.executable, HERE / "bench_wrappers.py", "stage_b", "--cfg", cfgp, "--out-root", self.out,
               "--server-dir", self.server_dir, "--profiles-dir", prof, "--lms-bin", self.lms]
        if a.clean_world:
            cmd += ["--clean-world", a.clean_world]
        if a.allow_battery:
            cmd += ["--allow-battery"]
        cmd += ["--", "--model", step.model, "--k", str(step.k), "--warmup", str(int(a.warmup_min * 60)),
                "--measure", str(int(a.measure_min * 60)), "--label", label]
        t0 = now()
        rc = self.run_proc(cmd, self.out / "logs" / f"{step.name}.log", a.warmup_min * 60 + a.measure_min * 60 + 1500,
                           HERE, self.lms_env())
        hrc, hmsg = run_health.check(run_dir) if run_dir.exists() else (2, "missing")
        self.log(f"  health {run_dir.name}: {hmsg}")
        rec = {"step": step.name, "attempt": step.attempt, "model": step.model, "k": step.k, "arm": step.arm,
               "variant": step.variant, "identifier": ident, "tree": str(self.tree), "config": str(cfgp),
               "profiles": str(prof), "rc": rc, "health_rc": hrc, "health": hmsg, "t_start": t0, "t_end": now(),
               "mock": self.mock}
        if run_dir.exists():
            (run_dir / "kit_step.json").write_text(json.dumps(relpaths.relativize(rec), indent=2))
        if rc == 0 and hrc == 0:
            return True, hmsg
        if run_dir.exists():
            self.set_aside(run_dir, "model_died" if hrc == 1 else f"failed_rc{rc}")
        return False, f"rc {rc}; {hmsg}"

    def run_latency(self, step: Step) -> tuple[bool, str]:
        a = self.a
        d = self.out / "latency" / step.model
        if (d / f"summary_{step.model}.json").exists() and self.a.resume:
            return True, "already done"
        if d.exists() and any(d.iterdir()):
            self.set_aside(d, "earlier_attempt")
        d.mkdir(parents=True, exist_ok=True)
        ident = self.prepare_model(step.model, None)
        env = self.lms_env()
        a_root = a.latency_a_root or str(self.tree)
        env.update({"LMS_URL": self.base_url, "K_VALUES": a.latency_ks, "WARMUP_MIN": str(a.sim_warmup_min),
                    "ROUNDS": str(a.probe_rounds), "A_ROOT": a_root, "B_ROOT": str(LAT / "_trees" / "tier1_snap"),
                    "C_ROOT": str(self.tree), "CONFIGS": a.latency_configs})
        if ident != f"bench-{step.model}":
            return False, f"run_overnight.sh expects identifier bench-{step.model}, got {ident}"
        rc = self.run_proc(["bash", LAT / "run_overnight.sh", step.model, d, str(a.sim_min)],
                           self.out / "logs" / f"{step.name}.log", step.est_s * 1.5 + 900, d, env)
        ok = rc == 0 and (d / f"summary_{step.model}.json").exists()
        rows = json.loads((d / f"summary_{step.model}.json").read_text()) if ok else []
        if ok and not rows:
            ok = False
        return ok, f"rc {rc}; {len(rows)} sim rows"

    def run_sim_variant(self, step: Step) -> tuple[bool, str]:
        a = self.a
        spec = self.variants["mindcraft_sim"][step.variant]
        d = self.out / "latency" / step.model / f"simvar_{step.variant}_k10"
        if d.exists():
            self.set_aside(d, "earlier_attempt")
        d.parent.mkdir(parents=True, exist_ok=True)
        ident = self.prepare_model(step.model, None)
        cmd = ["node", LAT / "sim_agents.mjs", "--repo", self.tree, "--extended", "true", "--profiles",
               BENCH / "profiles" / step.model, "--agents", "10", "--minutes", str(a.sim_min), "--warmup-min",
               str(a.sim_warmup_min), "--url", self.base_url, "--model", ident, "--out", d,
               "--settings-json", json.dumps(spec["settings"])]
        rc = self.run_proc(cmd, self.out / "logs" / f"{step.name}.log", step.est_s * 1.5 + 600, d.parent, self.lms_env())
        ok = rc == 0 and (d / "run_meta.json").exists()
        return ok, f"rc {rc}"

    def run_probe(self, step: Step) -> tuple[bool, str]:
        d = self.out / "variants" / step.variant
        d.mkdir(parents=True, exist_ok=True)
        ident = self.prepare_model(step.model, step.variant)
        cmd = ["node", LAT / "prefix_probe.mjs", "--repo", self.tree, "--extended", "true", "--profile",
               BENCH / "profiles" / step.model / "agent_01.json", "--url", self.base_url, "--model", ident,
               "--rounds", str(self.a.probe_rounds), "--concurrent", "10", "--out", d / "probe.json"]
        rc = self.run_proc(cmd, d / "probe.txt", 1800, d, self.lms_env())
        return rc == 0 and (d / "probe.json").exists(), f"rc {rc}"

    def run_analysis(self) -> tuple[bool, str]:
        rc = self.run_proc([sys.executable, HERE / "analyze.py", self.out], self.out / "logs" / "analysis.log", 900, HERE)
        return rc == 0, f"rc {rc}; {self.out / 'comparison.md'}"

    def _sleep(self, s: float) -> None:
        t_end = now() + s
        while now() < t_end and not self.stop_requested:
            time.sleep(1)

    # ---------------------------------------------------------------- main loop
    def load_api_key(self) -> str | None:
        """For a plan with API steps: read the key (keys.json, then the environment; mock: a fake key from the
        environment only) and drop ANTHROPIC_API_KEY from this process's environment, so no child other than the
        Mindcraft process of an API step gets it. Returns an error text when there is no usable key."""
        key, src = api_kit.read_api_key(REPO, self.mock)
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.api_key, self.api_key_source = key, src
        if not key:
            return (f"no Anthropic API key ({src}). Paste the key into mindcraft-ce/keys.json as \"ANTHROPIC_API_KEY\" "
                    "(or put ANTHROPIC_API_KEY=... in mc-capacity-bench/.env, or export it)") if not self.mock else f"no fake API key for the mock ({src})"
        if self.mock and not self.mock_anthropic:
            return "mock mode with an API model needs --mock-anthropic http://127.0.0.1:<port> (mock/mock_anthropic.mjs)"
        return None

    def run(self) -> int:
        if self.a.plan == "campaign":
            return self.run_campaign()
        if self.a.plan == "capacity":
            return self.run_capacity()
        has_api = any(self.api_step(s) for s in self.build_plan())
        if self.a.dry_run:
            self.log = lambda msg="": print(relpaths.scrub_text(str(msg)), flush=True)
            self.plan = self.build_plan()
            self.log(f"### OVERNIGHT KIT dry run {'(MOCK)' if self.mock else ''}")
            self.print_plan(self.plan)
            if has_api:
                err = self.load_api_key()
                self.log(f"  API key: {'found in ' + self.api_key_source if not err else 'MISSING - ' + err}"
                         + ("; a real run stops before starting anything" if err else ""))
                self.api_key = None  # a dry run keeps nothing
            self.log("(dry run: nothing started, nothing loaded, no request sent, no folder created)")
            return 0
        if has_api:  # no key -> stop with a clear message before anything is created or started
            err = self.load_api_key()
            if err:
                print(f"### NOT STARTED: {err}. Nothing was created or started.", flush=True)
                return 2
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = Log(self.out / "kit_log.txt")
        self.state.setdefault("started", self.t_start)
        self.state["args"] = vars(self.a)
        self.state["mock"] = self.mock
        self.plan = self.build_plan()
        self.log(f"### OVERNIGHT KIT {time.strftime('%F %T')} {'(MOCK - not real measurements)' if self.mock else ''}")
        self.print_plan(self.plan)
        self.state["plan"] = [s.name for s in self.plan]
        self.save_state()
        caff = None
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            # run_all.sh already wraps this process in caffeinate; this one also covers a direct `python overnight.py`
            caff = subprocess.Popen(["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())])
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGHUP, self._on_signal)  # a closed terminal: the same clean wrap-up
        failed: list[str] = []
        skipped: list[str] = []
        setup_error = None
        try:
            try:
                self.freeze_tree()
                self.prepare_server()
                if not self.preflight() and not self.a.force:
                    setup_error = "preflight has [FAIL] items (see above; or pass --force)"
            except Exception as e:  # noqa: BLE001
                setup_error = f"{type(e).__name__}: {e}"
            if not setup_error and not self.scan_key("after setup, before any step"):
                setup_error = self.halt_all
            if setup_error:
                self.log(f"### SETUP FAILED - {setup_error}. Nothing was run.")
                self.state["setup_error"] = setup_error
                return 2
            queue = list(self.plan)
            self.queue = queue  # the cost guard projects the steps still in here
            while queue:
                step = queue.pop(0)
                if step.kind == "analysis":
                    continue
                prev = self.state["steps"].get(step.name, {})
                if self.a.resume and prev.get("status") == "done":
                    self.log(f"### SKIPPED {step.name} (done in an earlier session)")
                    continue
                why = self.can_run(step, queue)
                if why:
                    self.log(f"### SKIPPED {step.name} ({why}) {time.strftime('%F %T')}")
                    self.mark(step, status="skipped", note=why)
                    skipped.append(step.name)
                    continue
                self.log(f"### START {step.name} (attempt {step.attempt}, est {dur(step.est_s)}) {time.strftime('%F %T')}")
                self.mark(step, status="running", attempt=step.attempt, started=now())
                t0 = now()
                try:
                    if self.a.fail_step and step.name == self.a.fail_step and step.attempt == 1:
                        raise RuntimeError("injected failure (--fail-step, validation only)")
                    ok, msg = {"stageB": self.run_stage_b, "latency": self.run_latency, "sim": self.run_sim_variant,
                               "probe": self.run_probe, "smoke": self.run_api_trial}[step.kind](step)
                except Exception as e:  # noqa: BLE001  (one failed step must not end the night)
                    ok, msg = False, f"{type(e).__name__}: {e}"
                finally:
                    self.cleanup_processes(f"after {step.name}")
                    # API step without LM Studio (not reachable, or no embedding model configured): no lms call
                    if not self.api_step(step) or (self.api_lms_ok and self.needs_lms(step)):
                        try:
                            self.unload_all()
                        except Exception as e:  # noqa: BLE001
                            self.log(f"  unload failed: {e}")
                    if self.api_step(step):
                        spent = sum(r["usd"] for r in self.api_ledger())
                        self.state.setdefault("api", {}).update({"spent_usd": round(spent, 4), "max_usd": self.max_usd})
                        self.log(f"  API spend tonight so far: {usd(spent)} of --max-usd {usd(self.max_usd)}")
                    self.scan_key(f"after {step.name}")
                took = now() - t0
                slept = sleep_events(t0, now())
                if slept:
                    # the result stands, but its agents were disconnected and restarted at each wake
                    self.log(f"  [WARN] the Mac slept {len(slept)} time(s) during {step.name} (pmset log: "
                             + "; ".join(f"{t} {why}" for t, why in slept[:5]) + "); agents restart after each wake")
                    self.warnings.append(f"{step.name}: Mac slept {len(slept)} time(s)")
                    self.mark(step, sleeps=len(slept), sleeps_attempt=step.attempt, sleep_events=slept[:20])
                if ok:
                    self.log(f"### DONE {step.name} in {dur(took)} - {msg}")
                    self.mark(step, status="done", ended=now(), took_s=took, note=msg)
                else:
                    self.log(f"### FAILED {step.name} after {dur(took)} - {msg}")
                    self.mark(step, status="failed", ended=now(), took_s=took, note=msg)
                    if (step.attempt <= self.a.retries or (step.kind == "smoke" and step.attempt == 1)) \
                            and not self.stop_requested and not self.halt_all \
                            and not (self.api_step(step) and self.api_halt):
                        retry = Step(step.kind, step.name, step.est_s, **step.kw)
                        retry.attempt = step.attempt + 1
                        queue.insert(0, retry)
                        self.log(f"  will retry {step.name} once (attempt {retry.attempt})")
                    else:
                        failed.append(step.name)
        finally:
            self.log("### WRAP-UP: stopping leftovers, unloading models, building the comparison table")
            self.cleanup_processes("wrap-up")
            if self.touched_lms:
                try:
                    self.unload_all()
                except Exception as e:  # noqa: BLE001
                    self.log(f"  unload failed: {e}")
            if (self.out / "stageB").exists() or (self.out / "latency").exists() or (self.out / "smoke").exists():
                ok, msg = self.run_analysis()
                self.log(f"### {'DONE' if ok else 'FAILED'} analysis - {msg}")
            if self.api_key:
                if self.api_halt:
                    self.log(f"### API steps stopped early: {self.api_halt}")
                    self.state.setdefault("api", {})["halt"] = self.api_halt
                spent = sum(r["usd"] for r in self.api_ledger())
                self.state.setdefault("api", {}).update({"spent_usd": round(spent, 4), "max_usd": self.max_usd,
                                                         "key_source": self.api_key_source})
                self.log(f"### API spend tonight: {usd(spent)} (llm_call records at Claude Haiku 5.5 prices) of "
                         f"--max-usd {usd(self.max_usd)}")
                if not self.halt_all:
                    self.scan_key("wrap-up, after the analysis")
            if (self.out / "STOP").exists():
                (self.out / "STOP").rename(self.out / f"STOP.used_{time.strftime('%Y%m%d-%H%M%S')}")
            self.state["ended"] = now()
            self.state["failed_steps"] = failed
            self.state["skipped_steps"] = skipped
            self.save_state()
            if setup_error:
                self.log(f"### ENDED WITHOUT RUNNING ANYTHING after {dur(now() - self.t_start)}: {setup_error}")
            else:
                self.log(f"### ALL DONE in {dur(now() - self.t_start)}. failed steps: {failed or 'none'}; skipped: "
                         f"{skipped or 'none'}; warnings: {len(self.warnings)}. Results: {self.out / 'comparison.md'}")
            if self.halt_all:
                self.log(f"### STOPPED: {self.halt_all}. See the ### API KEY FOUND ON DISK lines above.")
            if caff:
                caff.terminate()
        if self.halt_all:
            return 3
        return 1 if failed or skipped else 0

    # ================================================================ campaign mode (--plan campaign)
    # A campaign runs conditions x pool worlds (recorder/INTERFACES.md section 8). The rules are in campaign.py; this
    # part runs them: one frozen tree and one server_work for the whole campaign (a --resume of the same folder reuses
    # both), the McRec (and Flashback) jars pinned in <out>/jars/ and installed into server_work/plugins/, each cell
    # through bench_wrappers.py world -> stage_w/run_world.py, the append-only ledger, the budget across batches, a key
    # scan after every cell (then the optional gzip), and the disk check before every cell.
    def pool_root(self) -> Path:
        return Path(self.a.pool_root).resolve() if getattr(self.a, "pool_root", None) else BENCH / "server" / "world_pool"

    def campaign_file(self) -> Path | None:
        if getattr(self.a, "campaign", None):
            return Path(self.a.campaign).resolve()
        f = (self.state.get("campaign") or {}).get("file")
        if not f:
            return None
        p = Path(f).expanduser()
        return p if p.is_absolute() else (BENCH / p).resolve()   # state.json keeps it relative to BENCH

    def campaign_load(self, tree: Path) -> tuple[dict, list[str]]:
        """The campaign file, validated against `tree`'s settings.js and the pool. (normalized, errors)."""
        f = self.campaign_file()
        if not f or not f.exists():
            return {}, [f"campaign file not found: {f}"]
        try:
            raw = campaign.load(f)
        except (OSError, ValueError) as e:
            return {}, [f"{f}: {type(e).__name__}: {e}"]
        errs: list[str] = []
        try:
            defaults = conditions.settings_defaults(tree)
            keys = campaign.settings_keys(defaults, (tree / "settings.js").read_text(), conditions.sub_setting_rules(tree))
        except Exception as e:  # noqa: BLE001
            keys = set()
            errs.append(f"could not read {tree}/settings.js: {type(e).__name__}: {e}")
        pool = self.pool_root() / str(raw.get("pool") or "")
        pool_ws = worldpool.pool_worlds(pool) if raw.get("pool") and pool.is_dir() else []
        if raw.get("pool") and not pool.is_dir():
            errs.append(f"pool {pool} not found (make it with setup/make_world_pool.py --pool-id {raw.get('pool')} --n ...)")
        n, verrs = campaign.validate(raw, settings_keys=keys, api_models=set(self.api["models"]), pool_worlds=pool_ws,
                                     max_agents=int(self.cfg["mindcraft"].get("max_agents", 10)))
        n["_file"] = str(f)
        n["_pool_dir"] = str(pool)
        # observers from a git-ignored local file (recorder.observers_file, relative to BENCH): the observer's
        # Minecraft name stays out of every committed file. Merged after the inline list; a missing file = none.
        of = (n.get("recorder") or {}).get("observers_file") if isinstance(n.get("recorder"), dict) else None
        if isinstance(of, str) and of and not of.startswith("/"):
            ofp = (BENCH / of).resolve()
            names, oerr = campaign.load_observers_file(ofp)
            errs += [f"recorder.observers_file: {e}" for e in oerr]
            n["_observers_file"] = {"path": of, "exists": ofp.exists(), "n": len(names)}
            if not ofp.exists():
                (self.log or print)(f"NOTE: recorder.observers_file {of} does not exist: no hidden observer in this "
                                    f"campaign (copy {Path(of).name}.example to {Path(of).name} and put your Minecraft "
                                    "name in it)")
            n["recorder"]["observers"] = list(dict.fromkeys([*(n["recorder"].get("observers") or []), *names]))
        nm = raw.get("names") if isinstance(raw.get("names"), dict) else None
        if nm and isinstance(nm.get("file"), str):
            nf = (BENCH / nm["file"]).resolve()
            n["_names_src"] = str(nf)
            try:
                entries, _ = agent_names.load(nf)
                obs = list((n.get("recorder") or {}).get("observers") or [])
                left = agent_names.usable(entries, obs)
                if isinstance(n.get("k"), int) and len(left) < n["k"]:
                    errs.append(f"names: {nf} has {len(left)} names besides the observers; k is {n['k']}")
                clash = sorted({o for o in obs if o.lower() in {e["name"].lower() for e in entries}})
                if clash:
                    (self.log or print)(f"NOTE: names: observer(s) {clash} are in {nf}; a draw that contains one is "
                                        "drawn again")
            except (OSError, ValueError) as e:
                errs.append(f"names: {nf}: {type(e).__name__}: {e}")
        return n, errs + verrs

    @staticmethod
    def campaign_identity(n: dict) -> str:
        """sha256 of the campaign without its budget (a --resume may raise or lower the budget, nothing else), its
        halt thresholds and the names source path. Cycle mode also leaves out the pool's world list (the pool may grow
        between batches), max_worlds and disk. Observers from recorder.observers_file are left out (only the file's
        path counts), and parallel {"worlds": 1} is the same as no parallel key; W > 1 is part of the identity."""
        skip = {"budget", "_file", "_pool_dir", "_comment", "description", "halt", "_names_src", "_observers_file"}
        if campaign.is_cycle(n):
            skip |= {"_worlds", "max_worlds", "disk"}
        core = {k: v for k, v in n.items() if k not in skip}
        # who watches is not part of the campaign when it comes from the local observers file (the name may change)
        rec = core.get("recorder")
        if isinstance(rec, dict) and rec.get("observers_file"):
            core["recorder"] = {k: v for k, v in rec.items() if k != "observers"}
        if campaign.parallel_worlds(n) == 1:   # parallel {"worlds": 1} is the same campaign as no parallel key
            core.pop("parallel", None)
        return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:16]

    def campaign_steps(self, n: dict) -> list[Step]:
        if campaign.is_cycle(n):   # only the next world is known (the ledger decides)
            recs = campaign.ledger_read(self.out / "campaign_ledger.jsonl")
            cs = campaign.cycle_state(n, recs, n.get("_worlds"))
            if not cs["world"]:
                return []
            est, _ = campaign.project_world_usd(n, cs["length_days"], recs)
            cells = [campaign.cycle_cell(n, cs["world"], cs["slot"], cs["length_days"], est)]
        else:
            cells = campaign.plan_cells(n)
        return [Step("cell", c["cell"], 60 + 90 + c["max_wall_s"], model=n["model"], k=c["k"], arm="on", cell=c, n=c["n"])
                for c in cells]

    def print_cycle_plan(self, n: dict, errs: list[str]) -> None:
        log = self.log or print
        b = n.get("budget") or {}
        cap = float(b.get("max_usd_total") or 0)
        recs = campaign.ledger_read(self.out / "campaign_ledger.jsonl") if self.out.exists() else []
        dlf = campaign.campaign_day_factor(n) if not errs else 1.0
        lines = [f"campaign '{n.get('campaign_id')}' ({n.get('_file')}){' (MOCK)' if self.mock else ''} -> {self.out}",
                 f"  CYCLE MODE: model {n.get('model')}, K={n.get('k')}, condition "
                 f"{[c.get('name') for c in n.get('conditions') or []]}; world lengths {n.get('lengths_cycle')} in-game "
                 f"days in turn, until the budget" + (f" or {n.get('max_worlds')} finished worlds" if n.get("max_worlds") else ""),
                 f"  pool {n.get('pool')} ({n.get('_pool_dir')}): {len(n.get('_worlds') or [])} accepted worlds, taken in "
                 f"order; a world that does not end ok is excluded (kept, marked) and the campaign halts",
                 f"  budget ${cap:.2f} in all; before each world the spend so far + its projection at the high estimate "
                 f"must fit; prior {b.get('decisions_per_agent_hour_prior')} decisions/agent-hour x "
                 f"${b.get('usd_per_decision_prior')}/decision, then the measured USD per world-hour x "
                 f"{b.get('measured_margin')}",
                 f"  stop: day time advanced N x 24000 ticks since the agents started; max wall "
                 f"{(n.get('stop') or {}).get('max_wall_factor')} x N x {campaign.min_per_game_day(dlf):g} min",
                 (f"  day clock: vanilla (one in-game day = 20 min at 20 TPS)" if dlf == 1.0 else
                  f"  day clock: day_length_factor {dlf:g}: one in-game day = {campaign.min_per_game_day(dlf):g} min at 20 TPS "
                  f"(the recorder advances the day time one tick per {dlf:g} server ticks; Paper's tick rate, mobs and "
                  f"physics stay normal; about {campaign.min_per_game_day(dlf) * 60 / 6:.0f} decisions per agent per "
                  f"in-game day at ~6 s a decision)"),
                 f"  worlds at once: {campaign.parallel_worlds(n)}"
                 + ("" if campaign.parallel_worlds(n) == 1 else
                    " (each in its own runner slot: Paper copy, tree copy, Minecraft and MindServer port; one "
                    "BENCH/.paper_lock for all; before a world starts, spend + what every running world may still spend "
                    "at its projection + the new world's projection must fit; any error stops all running worlds, the "
                    "others are marked stopped_by_halt and excluded as interrupted)"),
                 f"  observers: {(n.get('recorder') or {}).get('observers') or 'none'}"
                 + (f" (from {n['_observers_file']['path']}" + ("" if n['_observers_file']['exists'] else ", MISSING")
                    + ")" if n.get("_observers_file") else ""),
                 f"  halt thresholds: {json.dumps(halt_watch.config((n.get('halt') or {})))}",
                 f"  agent names: {n.get('_names_src') or 'agent_NN (no names file)'}",
                 f"  Mindcraft settings: arm on (+ the model's on_settings) + "
                 f"{json.dumps(campaign.cell_settings(n, (n.get('conditions') or [{}])[0])) if not errs else '?'}"]
        if not errs:
            for d in sorted(set(n["lengths_cycle"]), key=float):
                u, src = campaign.project_world_usd(n, d, [])
                lines.append(f"  a {d:g}-day world: {campaign.world_hours(d, dlf):.2f} h (max wall "
                             f"{dur(campaign.max_wall_s_for(d, (n.get('stop') or {}).get('max_wall_factor', 1.5), dlf))}), "
                             f"~${u:.2f} at the prior ({src})")
            sim = campaign.simulate_cycle(n)
            if sim:
                hours = sum(campaign.world_hours(d, dlf) for d, _ in sim)
                by = {}
                for d, _ in sim:
                    by[d] = by.get(d, 0) + 1
                lines.append(f"  at the prior, ${cap:.2f} buys {len(sim)} world(s) ({', '.join(f'{v} x {k:g} d' for k, v in by.items())}), "
                             f"{hours:.1f} h of machine time, ${sum(u for _, u in sim):.2f}")
            cs = campaign.cycle_state(n, recs, n.get("_worlds"))
            if recs:
                lines.append(f"  so far: {len(cs['done'])} finished, {len(cs['excluded'])} excluded, worlds used "
                             f"{cs['used']}")
            u, src = campaign.project_world_usd(n, cs["length_days"], recs)
            lines.append(f"  next: slot {cs['slot'] + 1} = {cs['length_days']:g} days on "
                         f"{cs['world'] or 'NO POOL WORLD LEFT'} (~${u:.2f}, {src})")
        if errs:
            lines.append("  CAMPAIGN FILE PROBLEMS:\n    - " + "\n    - ".join(errs))
        log("\n".join(lines))

    def print_campaign_plan(self, n: dict, errs: list[str]) -> None:
        if campaign.is_cycle(n):
            return self.print_cycle_plan(n, errs)
        log = self.log or print
        rate = float(n.get("budget", {}).get("usd_per_decision_prior") or 0.00056)
        cap = float(n.get("budget", {}).get("max_usd_total") or 0)
        lines = [f"campaign '{n.get('campaign_id')}' ({n.get('_file')}){' (MOCK)' if self.mock else ''} -> {self.out}",
                 f"  model {n.get('model')}, K={n.get('k')}, "
                 + (f"stop after {n['stop']['game_days']:g} in-game days (day_length_factor "
                    f"{campaign.campaign_day_factor(n) if not errs else '?'}: {campaign.min_per_game_day(campaign.campaign_day_factor(n)) if not errs else '?'} min per day) "
                    if (n.get('stop') or {}).get('game_days') else
                    f"stop at {n.get('stop', {}).get('decisions_per_agent')} decisions per agent "
                    f"({n.get('stop', {}).get('count')}, all agents) ")
                 + f"or the max wall time; pool {n.get('pool')} ({n.get('_pool_dir')}), worlds {n.get('_worlds')}",
                 f"  budget ${cap:.2f} in all (all batches), prior ${rate:.5f} per decision; a block is skipped whole when "
                 "spend + K x N x USD/decision for its cells does not fit",
                 f"  Mindcraft settings: arm on (+ the model's on_settings) + base_settings {json.dumps(n.get('base_settings'))} "
                 f"+ the condition's; forced {json.dumps(campaign.FORCED_SETTINGS)}",
                 "  cell                               block    K     N   est. max     est. $"]
        spent, ok_blocks = 0.0, []
        for blk in campaign.blocks(campaign.plan_cells(n)) if not errs else []:
            go, need, _ = campaign.block_decision(spent, blk, rate, cap)
            if go:
                spent += need
            for c in blk:
                nn = f"{c['game_days']:g}d" if c.get("game_days") else c["n"]
                lines.append(f"  {c['cell']:<34}{c['block']:>6}{c['k']:>5}{nn:>6}{dur(c['max_wall_s']):>11}"
                             f"   ~${campaign.project_cell_usd(c, rate):7.3f}" + ("" if go else "  (budget at this estimate: skip)"))
            ok_blocks.append(go)
        for cd in n.get("conditions") or []:
            lines.append(f"  condition {cd.get('name')}: settings {json.dumps(campaign.cell_settings(n, cd))}; world_setup "
                         f"{json.dumps(campaign.cell_setup(n, cd))}")
        if errs:
            lines.append("  CAMPAIGN FILE PROBLEMS:\n    - " + "\n    - ".join(errs))
        log("\n".join(lines))

    def session_guard(self) -> str | None:
        """One kit session per campaign folder: refuse to start while the session recorded in kit_session.json is
        still alive (an overnight.py process), so a --resume can never run next to the session it resumes."""
        import psutil
        p = self.out / "kit_session.json"
        try:
            prev = json.loads(p.read_text())
        except (OSError, ValueError):
            prev = None
        if prev and prev.get("pid") != os.getpid():
            try:
                cmd = " ".join(psutil.Process(int(prev["pid"])).cmdline())
            except (psutil.Error, ValueError, TypeError, KeyError):
                cmd = ""
            if "overnight.py" in cmd:
                return (f"another kit session (pid {prev['pid']}, started {prev.get('started_iso')}) is still running on "
                        f"{self.out}; stop it first (Ctrl-C, or kill -INT {prev['pid']})")
        p.write_text(json.dumps(relpaths.relativize({"pid": os.getpid(), "started": now(),
                                                      "started_iso": time.strftime("%F %T"), "argv": sys.argv[1:]}),
                                indent=1))
        return None

    def kill_orphans(self) -> None:
        """A --resume after the kit was killed: its cell process (bench_wrappers.py with this folder's config) may still
        run Paper and Mindcraft. SIGINT lets it shut down cleanly (Paper saves, the run folder is archived); SIGTERM /
        SIGKILL after 4 min."""
        import psutil
        mine = []
        for p in psutil.process_iter(["pid", "cmdline"]):
            try:
                cmd = " ".join(p.info["cmdline"] or [])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if p.pid != os.getpid() and "bench_wrappers.py" in cmd and str(self.out) in cmd:
                mine.append(p)
        if not mine:
            return
        self.log(f"resume: {len(mine)} cell process(es) of an earlier session still run ({[p.pid for p in mine]}); "
                 "stopping them cleanly (SIGINT)")
        for p in mine:
            try:
                p.send_signal(signal.SIGINT)
            except psutil.NoSuchProcess:
                pass
        gone, alive = psutil.wait_procs(mine, timeout=240)
        for p in alive:
            try:
                p.terminate()
            except psutil.NoSuchProcess:
                pass
        gone, alive = psutil.wait_procs(alive, timeout=30)
        for p in alive:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass

    def campaign_jars(self, n: dict) -> tuple[Path | None, Path | None]:
        """Pin the recorder (and Flashback) jar in <out>/jars/ when the campaign starts, and install the pinned copies
        into server_work/plugins/. A resume uses the pinned copies: it refuses an explicit --recorder-jar /
        --flashback-jar that differs, and warns when the default build changed since. Returns (recorder jar,
        flashback jar) as pinned (None = not used)."""
        def sha(p: Path) -> str:
            return hashlib.sha256(p.read_bytes()).hexdigest()

        jars = self.out / "jars"
        jars.mkdir(exist_ok=True)
        st = self.state.setdefault("campaign", {}).setdefault("jars", {})
        plugin_dirs = [Path(sl["server_dir"]) / "plugins" for sl in (self.slots or [self.default_slot()])]
        for pd in plugin_dirs:
            pd.mkdir(parents=True, exist_ok=True)

        def install(pinned: Path, name: str) -> None:   # into every runner slot's Paper copy
            for pd in plugin_dirs:
                dst = pd / name
                if not dst.exists() or sha(dst) != sha(pinned):
                    if dst.exists():
                        shutil.move(str(dst), str(self.out / "_set_aside" /
                                                  f"{pd.parent.parent.name}_{name}.replaced_{time.strftime('%Y%m%d-%H%M%S')}"))
                    shutil.copy2(pinned, dst)

        (self.out / "_set_aside").mkdir(exist_ok=True)
        rec = fb = None
        if not self.a.no_recorder:
            default = BENCH / "recorder" / "build" / "McRec.jar"
            src = Path(self.a.recorder_jar).resolve() if self.a.recorder_jar else default
            pinned = jars / "McRec.jar"
            if pinned.exists():
                have = sha(pinned)
                if st.get("mcrec") and st["mcrec"] != have:
                    raise RuntimeError(f"{pinned} changed since the campaign pinned it ({st['mcrec'][:12]} -> {have[:12]})")
                if self.a.recorder_jar and (not src.exists() or sha(src) != have):
                    raise RuntimeError(f"this campaign runs McRec.jar {have[:12]} (pinned in {pinned}); --recorder-jar "
                                       f"{src} is {'missing' if not src.exists() else sha(src)[:12]}. A campaign keeps one "
                                       "recorder build: resume without --recorder-jar, or start a new campaign folder")
                if not self.a.recorder_jar and default.exists() and sha(default) != have:
                    self.warn(f"{default} ({sha(default)[:12]}) differs from the jar this campaign pinned ({have[:12]}); "
                              "the campaign keeps its pinned copy")
            else:
                if not src.exists():
                    raise RuntimeError(f"recorder jar {src} not found (build it: recorder/build.sh)")
                shutil.copy2(src, pinned)
                self.log(f"campaign: pinned {src} -> {pinned} ({sha(pinned)[:12]})")
            rec = pinned
            st["mcrec"] = sha(pinned)
            st.setdefault("mcrec_source", str(src))
            install(pinned, "McRec.jar")
        if (n.get("flashback") or {}).get("enabled"):
            cands = [Path(self.a.flashback_jar).resolve()] if self.a.flashback_jar else \
                sorted((BENCH / "recorder" / "third_party" / "flashback").glob("*.jar"))
            pinned_fb = sorted(jars.glob("Flashback*.jar"))
            if pinned_fb:
                fb = pinned_fb[0]
                have = sha(fb)
                if st.get("flashback") and st["flashback"] != have:
                    raise RuntimeError(f"{fb} changed since the campaign pinned it")
                if self.a.flashback_jar and (not cands[0].exists() or sha(cands[0]) != have):
                    raise RuntimeError(f"this campaign runs Flashback jar {have[:12]}; --flashback-jar {cands[0]} differs")
            elif len(cands) == 1 and cands[0].exists():
                fb = jars / (cands[0].name if cands[0].name.startswith("Flashback") else f"Flashback-{cands[0].name}")
                shutil.copy2(cands[0], fb)
            else:
                self.warn("the campaign enables Flashback, but there is not exactly one plugin jar in BENCH/recorder/"
                          "third_party/flashback/ (see SOURCE.md there): the cells run without 3D replay "
                          "(run_meta flashback.enabled false)")
            if fb:
                st["flashback"] = sha(fb)
                install(fb, fb.name)
        self.save_state()
        return rec, fb

    # ---------------------------------------------------------------- parallel worlds: runner slots, lock, halt
    # A campaign with parallel.worlds W (cycle mode) and the capacity ramp run up to W worlds at once. Runner slot 1 is
    # the campaign's own server_work/ and tree/ (so W = 1 is exactly the old layout); slot s >= 2 has
    # slots/s<s>/server_work/ (a Paper copy from --server-src) and slots/s<s>/tree/ (a copy of the frozen tree, checked
    # by content hash; node_modules stays the same link). Each slot gets its own Minecraft and MindServer port
    # (campaign.allocate_ports: free, distinct, never LM Studio's or a mock server's). Every world has its own run
    # folder (recorder output, observer config, names, logs). One BENCH/.paper_lock covers all running worlds: it is
    # taken when the first world starts and given back when the last one ends (lock_enter / lock_exit).
    def default_slot(self) -> dict:
        return {"slot": 1, "mc_port": int(self.a.mc_port), "mindserver_port": int(self.a.mindserver_port),
                "server_dir": self.server_dir, "tree": self.tree}

    def reserved_ports(self) -> set[int]:
        out = set()
        for u in (self.base_url, self.mock_anthropic):
            m = re.search(r":(\d+)(?:/|$)", u or "")
            if m:
                out.add(int(m.group(1)))
        return out

    def copy_tree(self, dst: Path) -> None:
        """A parallel slot's copy of the frozen tree (bots/ only its templates; node_modules the same link), equal to
        the frozen tree by content hash (conditions.tree_hash over CODE_PATHS). Agents keep their memory in
        <tree>/bots/<name>/, so worlds that run at once never share a tree (two worlds may draw the same name)."""
        want = conditions.tree_hash(self.tree, conditions.CODE_PATHS).get("sha256_16")
        if (dst / "main.js").exists():
            have = conditions.tree_hash(dst, conditions.CODE_PATHS).get("sha256_16")
            if have == want:
                self.log(f"tree: reusing {dst} (same content as tree/, {want})")
                return
            aside = self.out / "_set_aside" / f"{dst.parent.name}_tree_{time.strftime('%Y%m%d-%H%M%S')}"
            aside.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(aside))
            self.warn(f"{dst} differed from the frozen tree ({have} vs {want}); moved to {aside.name}, copied again")
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsync", "-a", "--include=/bots/", "--include=/bots/*Template.js", "--exclude=/bots/*",
                        f"{self.tree}/", f"{dst}/"], check=True)
        have = conditions.tree_hash(dst, conditions.CODE_PATHS).get("sha256_16")
        if have != want:
            raise RuntimeError(f"the tree copy {dst} differs from the frozen tree ({have} vs {want})")
        self.log(f"tree: copied tree/ -> {dst} ({want})")

    def prepare_slots(self, w: int) -> list[dict]:
        """Runner slots 1..w: ports (allocated now, free and distinct), a Paper working copy and a tree each."""
        alloc = campaign.allocate_ports(w, int(self.a.mc_port), int(self.a.mindserver_port), port_free,
                                        self.reserved_ports())
        slots = []
        for al in alloc:
            if al["slot"] == 1:
                sd, tr = self.server_dir, self.tree
            else:
                base = self.out / "slots" / f"s{al['slot']}"
                sd, tr = base / "server_work", base / "tree"
            slots.append({**al, "server_dir": sd, "tree": tr})
        if (slots[0]["mc_port"], slots[0]["mindserver_port"]) != (int(self.a.mc_port), int(self.a.mindserver_port)):
            self.warn(f"port {self.a.mc_port} or {self.a.mindserver_port} is busy: slot 1 uses Minecraft "
                      f"{slots[0]['mc_port']} and MindServer {slots[0]['mindserver_port']}")
        for sl in slots:
            if sl["slot"] > 1:
                self.copy_tree(sl["tree"])
            self.prepare_server(sl["server_dir"], sl["mc_port"])
        self.slots = slots
        rows = [{"slot": sl["slot"], "mc_port": sl["mc_port"], "mindserver_port": sl["mindserver_port"],
                 "server_dir": relpaths.rec_path(sl["server_dir"]), "tree": relpaths.rec_path(sl["tree"])} for sl in slots]
        self.state["slots"] = rows
        (self.out / "slots.json").write_text(json.dumps({"worlds_at_once": w, "slots": rows,
                                                         "observer": "join 127.0.0.1:<mc_port> of the world you want "
                                                                     "to watch (each world's recorder config lists "
                                                                     "the observers)"}, indent=1))
        self.save_state()
        if w > 1 or len(slots) > 1:
            self.log("runner slots: " + "; ".join(f"slot {sl['slot']}: Minecraft 127.0.0.1:{sl['mc_port']}, MindServer "
                                                  f"{sl['mindserver_port']}" for sl in slots))
        return slots

    def lock_enter(self) -> bool:
        """Take BENCH/.paper_lock for a world that starts (only the first of the running worlds really takes it; the
        others share it). False if the kit was stopped or the campaign halted while waiting."""
        if not getattr(self.a, "paper_lock", None):
            return True
        with self._lock_mutex:
            if self._lock_refs == 0:
                lk = PaperLock(Path(self.a.paper_lock), self.a.lock_owner, log=self.log)
                if not lk.acquire(should_stop=lambda: self.stop_requested or bool(self.halt_active()) or
                                  bool(self.cap_stop)):
                    return False
                self._lock_obj = lk
            self._lock_refs += 1
            return True

    def lock_exit(self) -> None:
        if not getattr(self.a, "paper_lock", None):
            return
        with self._lock_mutex:
            self._lock_refs = max(0, self._lock_refs - 1)
            if self._lock_refs == 0 and self._lock_obj is not None:
                self._lock_obj.release()
                self._lock_obj = None

    def halt_active(self, cell_name: str | None = None) -> str | None:
        """Why the campaign is halting, unless that came from cell_name itself (its own error): the key scan, a
        world's error (final, or announced by its HALT_TRIP line while it shuts down), an API error no retry fixes."""
        if self.halt_all:
            return f"key scan: {self.halt_all}"
        for r in (getattr(self, "camp_halt", None), self.api_halt):
            if r and (cell_name is None or self.halt_origin != cell_name):
                return r
        hp = self.halt_pending
        if hp and (cell_name is None or hp.get("cell") != cell_name):
            return f"{hp['cell']}: {hp['why']}"
        return None

    def set_halt(self, why: str, cell_name: str | None) -> bool:
        """The first error of the campaign (camp_halt; its world is halt_origin). Later errors of other worlds go to
        camp_errors. True when this call set it."""
        with self._halt_lock:
            if getattr(self, "camp_halt", None):
                if why and why != self.camp_halt:
                    self.camp_errors.append(why)
                return False
            self.camp_halt = why
            if self.halt_origin is None:
                self.halt_origin = cell_name
            return True

    def trip_hook(self, cell: dict):
        """The step-log hook of a cycle-mode world: its HALT_TRIP line (run_world prints it the moment a detector
        trips) announces the halt at once, so the monitors of the other running worlds stop them within seconds
        instead of after this world's whole shutdown."""
        def hook(line: str) -> None:
            if not line.startswith("HALT_TRIP "):
                return
            with self._halt_lock:
                if self.halt_pending is None and not getattr(self, "camp_halt", None):
                    self.halt_pending = {"cell": cell["cell"], "why": line[len("HALT_TRIP "):].strip()[:300]}
                    self.halt_origin = cell["cell"]
        return hook

    def spend_by_dir(self) -> dict[str, float]:
        """USD so far per run folder name (the API ledger)."""
        return {r["dir"]: float(r["usd"]) for r in self.api_ledger()}

    def campaign_cap(self, n: dict) -> float:
        """The hard cap a running world is checked against: the campaign budget; the ramp's --max-usd."""
        if self.a.plan == "capacity":
            return float(self.max_usd)
        return float(n["budget"]["max_usd_total"])

    def campaign_spend(self) -> float:
        return sum(r["usd"] for r in self.api_ledger())

    def campaign_rate(self, n: dict, records: list[dict]) -> tuple[float, str]:
        """USD per decision: measured over the campaign once there are enough decisions, else the prior."""
        spent = self.campaign_spend()
        dec = sum(int(r.get("decisions") or 0) for r in records if r.get("event") == "end")
        return campaign.usd_per_decision(float(n["budget"]["usd_per_decision_prior"]), spent, dec)

    def campaign_scan(self, run_dir: Path, when: str) -> bool:
        """The key scan after a cell: the cell's folder plus everything shared that a cell writes to (logs, configs,
        profiles, server_work logs and plugins, the frozen tree, state, kit log, ledger). A full scan of the output
        folder runs after setup and at the end."""
        if not self.api_key:
            return True
        t0 = now()
        paths = [run_dir, self.out / "logs", self.out / "configs", self.out / "profiles", self.server_dir / "logs",
                 self.server_dir / "plugins", self.tree, self.out / "state.json", self.out / "kit_log.txt",
                 self.out / "campaign_ledger.jsonl"]
        hits = campaign.scan_paths(paths, self.api_key, api_kit.scan_for_secret)
        took = now() - t0
        self.state.setdefault("key_scans", []).append({"when": when, "t": now(), "files_with_key": len(hits),
                                                      "took_s": round(took, 1)})
        if not hits:
            self.log(f"  key scan ({when}): the API key is in no file of the cell or the shared folders ({took:.0f} s)")
            self.save_state()
            return True
        rel = [str(Path(h).relative_to(self.out)) if str(h).startswith(str(self.out)) else str(h) for h in hits]
        self.halt_all = f"the API key was found in {len(hits)} file(s) ({when})"
        self.state["key_leak"] = {"when": when, "files": rel[:200]}
        self.save_state()
        bar = "#" * 110
        self.log(bar)
        self.log(f"### API KEY FOUND ON DISK ({when}): {len(hits)} file(s) contain the API key:")
        for h in rel[:50]:
            self.log(f"###   {h}")
        self.log("### Stopping the campaign now: no further cell runs, nothing is compressed. Nothing was deleted or "
                 "changed. Treat the key as exposed: redact these files yourself and rotate the key.")
        self.log(bar)
        return False

    def campaign_monitor(self, n: dict, cell: dict, run_dir: Path):
        """While a cell runs: every 15 s, an API error that no retry fixes; every --guard-every-s, the budget (spend
        of the whole campaign + the rest of this cell + a margin vs max_usd_total). Either writes STOP_REQUEST into the
        run folder (run_world.py stops cleanly, status "stopped: <reason>"); if the cell has not stopped 180 s later,
        the monitor returns a reason and run_proc sends SIGINT."""
        st = {"err": 0.0, "cost": now(), "stop_t": None, "sd": 0, "sd_note": 0.0}
        every = float(getattr(self.a, "guard_every_s", 60))
        tail = DecisionTailer(run_dir / "mindcraft", cell["count"])
        cap = self.campaign_cap(n)

        def request_stop(why: str) -> None:
            if st["stop_t"] is None:
                (run_dir / "STOP_REQUEST").write_text(why + "\n")
                st["stop_t"] = now()
                self.log(f"  -> STOP_REQUEST ({why}) written for {cell['cell']}; SIGINT if it has not stopped in 180 s")

        def _mon() -> str | None:
            t = now()
            if st["stop_t"] is not None:
                return "STOP_REQUEST not honoured within 180 s" if t - st["stop_t"] > 180 else None
            if self.stop_requested:
                return None   # run_proc sends SIGINT itself
            # parallel worlds: campaign-wide stops reach every running world at once (2 s poll)
            if cell.get("game_days") and self.camp_budget_stop:
                request_stop("budget_cap_exceeded")
                return None
            if cell.get("kind") == "capacity" and self.cap_stop:
                request_stop("capacity_limit")
                return None
            other = self.halt_active(cell["cell"])
            if other and run_dir.is_dir():
                with self._halt_lock:
                    self.stopped_by_halt.setdefault(cell["cell"], other)
                self.log(f"  -> {cell['cell']} is stopped because the campaign halts: {other[:200]}")
                request_stop("stopped_by_halt")
                return None
            if t - st["err"] < 15 or not run_dir.is_dir():
                return None
            st["err"] = t
            self.sandbox_alert(n, cell, run_dir, st)
            fatal = api_kit.fatal_api_error(api_kit.read_llm_calls(run_dir), cell["kind"] == "smoke")
            if fatal:
                with self._halt_lock:
                    if not self.api_halt:
                        self.api_halt = f"{cell['cell']}: {fatal}"
                        if self.halt_origin is None:
                            self.halt_origin = cell["cell"]
                self.log(f"  !! {cell['cell']}: {fatal}")
                request_stop("api_error")
                return None
            if t - st["cost"] < every:
                return None
            st["cost"] = t
            spent = self.campaign_spend()
            tail.poll()
            # a game-day world has no N (cell n is None): count every decision (before 2026-11-28 min(None, v) raised
            # here on every guard pass, so the hard-cap check never ran inside a game-day world)
            done = sum(v if cell.get("n") is None else min(cell["n"], v) for v in tail.counts.values())
            over, rest = campaign.in_cell_over(spent, cell, done, self.camp_rate, cap)
            if cell.get("game_days"):   # a game-day world is never cut short by a projection; only spend > cap stops it
                self.log(f"  budget guard: ${spent:.4f} spent by the campaign (hard cap ${cap:.2f}); {done} decisions "
                         f"so far in {cell['cell']}")
                if over:
                    with self._halt_lock:
                        if not self.camp_budget_stop:
                            self.camp_budget_stop = (f"budget: ${spent:.4f} spent > max_usd_total ${cap:.2f} during "
                                                     f"{cell['cell']}")
                    self.log(f"  !! {self.camp_budget_stop}")
                    request_stop("budget_cap_exceeded")
                return None
            self.log(f"  budget guard: ${spent:.4f} spent by the campaign; {done}/{cell['k'] * cell['n']} decisions of "
                     f"{cell['cell']}, rest ~${rest:.4f}; cap ${cap:.2f} (${self.camp_rate:.6f}/decision, {self.camp_rate_src})")
            if over:
                self.camp_budget_stop = f"budget: ${spent:.4f} spent + ~${rest:.4f} for the rest of {cell['cell']} > ${cap:.2f}"
                self.log(f"  !! {self.camp_budget_stop}")
                request_stop("budget")
            return None
        return _mon

    def sandbox_alert(self, n: dict, cell: dict, run_dir: Path, st: dict) -> None:
        """Agent code hit a sandbox wall (Q76): `sandbox_denied` records in the agents' logs or requests the API relay
        refused. Logged in the kit log and state.json, with a macOS notification (at most one per world every 5 min;
        campaign halt.notify false turns it off). Never a stop: a blocked attempt is not a crash or an error."""
        try:
            sd = api_kit.count_sandbox_denied(run_dir)
        except Exception:  # noqa: BLE001  (an alert must never disturb the run)
            return
        if sd["total"] <= st["sd"]:
            return
        new, st["sd"] = sd["total"] - st["sd"], sd["total"]
        with self._halt_lock:
            self.state.setdefault("sandbox_denied", {})[cell["cell"]] = sd
        who = ", ".join(f"{a} {c}" for a, c in sorted(sd["by_agent"].items()))
        self.log(f"  ! {cell['cell']}: {new} new sandbox wall hit(s) by agent code ({sd['agent_records']} sandbox_denied "
                 f"record(s), {sd['relay_refusals']} relay refusal(s) so far: {who}); not an error, the world goes on")
        if (n.get("halt") or {}).get("notify", True) and now() - st["sd_note"] >= 300:
            st["sd_note"] = now()
            ok = self.notify(f"Sandbox wall hit: {cell['cell']}", f"{sd['total']} blocked attempt(s) so far ({who}); the "
                             "world goes on. See the kit log.")
            self.log(f"  sandbox notification {'shown' if ok else 'NOT shown (osascript failed)'}")

    def run_cell(self, n: dict, cell: dict, attempt: int, batch: int, ledger: Path, rec_jar: Path | None,
                 fb_jar: Path | None) -> str:
        """One cell (one world x one condition). Returns its ledger status (cycle mode: done | excluded |
        stopped_by_halt | halt; the ledger status of a stopped_by_halt world is excluded). cell["_slot"] is the runner
        slot of a parallel world (default: slot 1 = server_work/ and tree/); cell kind "capacity" is a ramp world
        (detectors record only, nothing excluded or set aside)."""
        a = self.a
        cap_mode = cell.get("kind") == "capacity"
        cyc = campaign.is_cycle(n) and not cap_mode
        slot = cell.get("_slot") or (self.slots[0] if self.slots else self.default_slot())
        par = cell.get("_parallel") or {}
        run_dir = self.out / "worlds" / cell["cell"]
        if run_dir.exists():
            self.set_aside(run_dir, f"before_attempt{attempt}")
        free = shutil.disk_usage(self.out).free / 1e9
        if free < float(n["disk"]["min_free_gb"]):
            self.set_halt(f"disk: {free:.1f} GB free < disk.min_free_gb {n['disk']['min_free_gb']}", cell["cell"])
            return "halt"
        pool = Path(n["_pool_dir"])
        wdir = pool / cell["world"]
        wmeta = worldpool.read_world_meta(wdir)
        model = n["model"]
        with self._prep_lock:   # parallel worlds: LM Studio (if any) and the shared API profiles once, not per world
            if self.slots and len(self.slots) > 1 and model in self._api_ready:
                ident = self._api_ready[model]
            else:
                ident = self.prepare_api(model)
                self._api_ready[model] = ident
            prof = self.api_profiles_dir(model, ident)
        name = f"{cell['cell']}__a{attempt}"
        cmeta = {"campaign_id": n["campaign_id"], "condition": cell["condition"], "batch": batch, "attempt": attempt,
                 "cell": cell["cell"], "kind": cell["kind"], "block": cell["block"], "world_id": cell["world"],
                 "pool_id": n["pool"], "campaign_file_sha16": self.campaign_identity(n),
                 "runner_slot": slot["slot"], "mc_port": slot["mc_port"], "mindserver_port": slot["mindserver_port"],
                 "parallel_worlds": par.get("worlds", campaign.parallel_worlds(n)),
                 "running_at_start": par.get("running_at_start", 0)}
        cfgp = self.write_cfg(name, model, "on", None, ident, extra_settings=cell["settings"], server_seed=wmeta.get("seed"),
                              extra_kit={"campaign": cmeta}, slot=slot)
        cdir = self.out / "configs"
        (cdir / f"{name}.setup.json").write_text(json.dumps(cell["world_setup"], indent=1))
        (cdir / f"{name}.recorder.json").write_text(json.dumps(campaign.recorder_overrides(n), indent=1))
        (cdir / f"{name}.campaign.json").write_text(json.dumps(cmeta, indent=1))
        halt_cfg = dict(n.get("halt") or {})
        halt_cfg.pop("notify", None)
        halt_cfg["min_free_gb"] = float(n["disk"]["min_free_gb"])
        (cdir / f"{name}.halt.json").write_text(json.dumps(halt_watch.config(halt_cfg), indent=1))
        cmd = [sys.executable, HERE / "bench_wrappers.py", "world", "--cfg", cfgp, "--out-root", self.out,
               "--server-dir", slot["server_dir"], "--profiles-dir", prof, "--lms-bin", self.lms, "--key-stdin"]
        if a.allow_battery:
            cmd += ["--allow-battery"]
        stop_args = (["--stop-game-days", repr(float(cell["game_days"]))] if cell.get("game_days")
                     else ["--stop-decisions", str(cell["n"])])
        cmd += ["--", "--model", model, "--k", str(cell["k"]), "--world", wdir, "--label", cell["condition"],
                "--cell", cell["cell"], "--setup", cdir / f"{name}.setup.json",
                "--recorder-config", cdir / f"{name}.recorder.json", *stop_args,
                "--count", cell["count"], "--max-wall-s", str(int(math.ceil(cell["max_wall_s"]))),
                "--campaign-meta", cdir / f"{name}.campaign.json", "--halt", cdir / f"{name}.halt.json"]
        if cyc:
            cmd += ["--halt-on-error"]
        if getattr(self, "names_file", None):
            cmd += ["--names-file", self.names_file]
        cmd += ["--recorder-jar", rec_jar] if rec_jar else ["--no-recorder"]
        if fb_jar:
            cmd += ["--flashback-jar", fb_jar, "--flashback-segment-min", str(n["flashback"].get("segment_min", 15))]
        if cyc:
            extra = {"slot": cell.get("slot"), "length_days": cell.get("game_days"), "est_usd": cell.get("est_usd"),
                     "day_length_factor": cell.get("day_length_factor", 1.0)}
        elif cap_mode:
            extra = {"w": cell.get("block"), "slot": cell.get("slot"), "length_days": cell.get("game_days"),
                     "est_usd": cell.get("est_usd"), "day_length_factor": cell.get("day_length_factor", 1.0)}
        else:
            extra = ({"game_days": cell.get("game_days"), "day_length_factor": cell.get("day_length_factor", 1.0)}
                     if cell.get("game_days") else {})
        extra.update({"runner_slot": slot["slot"], "mc_port": slot["mc_port"], "mindserver_port": slot["mindserver_port"]})
        if par:
            extra.update({"parallel_worlds": par.get("worlds"), "running_at_start": par.get("running_at_start")})
        start = campaign.ledger_append(ledger, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"],
                                                "seed": worldpool.seed_str(wmeta.get("seed")), "condition": cell["condition"],
                                                "attempt": attempt, "event": "start", "status": None, "stop_reason": None,
                                                "run_dir": str(run_dir.relative_to(self.out)), "kind": cell["kind"],
                                                "k": cell["k"], "n": cell["n"], **extra})
        t0 = now()
        usd0 = self.campaign_spend()
        rc = None
        locked = False
        try:
            locked = self.lock_enter()
            if not locked:
                rc = "no lock"
            else:
                rc = self.run_proc(cmd, self.out / "logs" / f"{name}.log", cell["max_wall_s"] + 1500, HERE, self.api_env(),
                                   monitor=self.campaign_monitor(n, cell, run_dir), stdin_data=(self.api_key or "") + "\n",
                                   line_hook=self.trip_hook(cell) if cyc else None)
        finally:
            if locked:
                self.lock_exit()
            self.cleanup_processes(f"after {cell['cell']}", slots=[slot])
        try:
            meta = json.loads((run_dir / "run_meta.json").read_text())
        except (OSError, ValueError):
            meta = None
        status, reason = campaign.cell_status(meta)
        why = None   # cycle mode: why the world is excluded
        if status != "done":
            ms = str((meta or {}).get("status") or "no run_meta.json")
            why = ms[len("error: "):] if ms.startswith("error: ") else ms
        # parallel worlds: stopped because another world (or the campaign) halted, not by an error of its own
        halted_by = None
        if status != "done" and (reason == "stopped_by_halt" or (rc == "no lock" and self.halt_active(cell["cell"]))):
            halted_by = self.stopped_by_halt.get(cell["cell"]) or self.halt_active(cell["cell"]) or "the campaign halted"
        if rc == "no lock" and not halted_by:
            status, reason = "failed", "stopped while waiting for the Paper lock"
            why = "stopped while waiting for the Paper lock (the world never started)"
        hrc, hmsg = run_health.check(run_dir) if run_dir.exists() else (2, "missing")
        if status == "done" and hrc != 0:
            status, reason = "failed", f"health: {hmsg}"
            why = reason
        if cyc and status == "done":   # every detector must have stayed quiet, and the recorder lost nothing
            trips = campaign.tripped(meta)
            ctr = ((meta or {}).get("recorder") or {}).get("counters") or {}
            if trips:
                v = ((meta.get("halt") or {}).get("verdicts") or {}).get(trips[0]) or {}
                status, reason = "failed", f"detector {trips[0]}"
                why = f"{trips[0]}: {v.get('detail')}" + (f" (also {trips[1:]})" if len(trips) > 1 else "")
            elif int(ctr.get("dropped") or 0) > 0 or int(ctr.get("errors") or 0) > 0:
                status, reason = "failed", "recorder_dropped"
                why = f"recorder_dropped: recorder_status.json dropped {ctr.get('dropped')}, errors {ctr.get('errors')}"
        if cell["kind"] == "smoke" and run_dir.exists():
            arc, amsg = self.api_health(run_dir, True)
            if arc != 0 and not self.api_halt:
                self.api_halt = f"the campaign's smoke cell failed the API check ({amsg}); no further cell was started"
        usd_cell = 0.0
        sandbox = None
        if run_dir.exists():
            calls = api_kit.read_llm_calls(run_dir)
            usd_cell = api_kit.run_usd(run_dir, calls, self.api, api_kit.run_write_ttl(meta))["usd"]
            sandbox = api_kit.count_sandbox_denied(run_dir)
        decisions = sum(((meta or {}).get("stop") or {}).get("decisions_at_stop", {}).values()) if meta and \
            isinstance((meta.get("stop") or {}).get("decisions_at_stop"), dict) else 0
        wall = ((meta or {}).get("t_stop_begin") or now()) - ((meta or {}).get("t_mindcraft_start") or t0) if meta else now() - t0
        step = {"cell": {k: v for k, v in cell.items() if k != "_slot"}, "runner_slot": slot["slot"], "attempt": attempt,
                "batch": batch, "rc": rc, "status": status, "stop_reason": reason, "health": hmsg, "usd": usd_cell,
                "decisions": decisions, "t_start": t0, "t_end": now(), "config": relpaths.rec_path(cfgp),
                "campaign_spend_before": usd0, "mock": self.mock, "sandbox_denied": sandbox}
        scan_ok = self.campaign_scan(run_dir, f"after {cell['cell']} attempt {attempt}") if run_dir.exists() else True
        if cyc and not scan_ok:
            status, reason = "failed", "key_scan"
            why = f"key_scan: {self.halt_all}"
            halted_by = None
        if scan_ok and run_dir.exists() and a.gzip_logs != "off":
            step["gzip"] = [campaign.gzip_file(p, a.gzip_logs) for p in campaign.gzip_targets(run_dir)]
            self.log(f"  gzip ({a.gzip_logs}): {len(step['gzip'])} file(s) of {cell['cell']} after the key scan")
        final_dir = run_dir
        extra = {}
        ret = status
        if cyc:   # never set aside, never run again: a world that is not ok stays in worlds/, marked excluded
            agents = [x.get("name") for x in ((meta or {}).get("agents") or [])]
            extra = {"slot": cell.get("slot"), "length_days": cell.get("game_days"), "agents": agents,
                     "days_elapsed": ((meta or {}).get("stop") or {}).get("days_elapsed"),
                     "day_length_factor": cell.get("day_length_factor", 1.0), "runner_slot": slot["slot"]}
            if status != "done":
                status = "excluded"
                if halted_by:   # interrupted, not an error of its own (STOPPED_BY_HALT_POLICY)
                    why = f"stopped_by_halt: interrupted because the campaign halted ({halted_by[:240]})"
                    reason = "stopped_by_halt"
                    extra.update({"stopped_by_halt": True, "halted_by": halted_by[:300],
                                  "exclusion_policy": campaign.STOPPED_BY_HALT_POLICY})
                    ret = "stopped_by_halt"
                extra["exclude_reason"] = why
                step.update({"status": status, "exclude_reason": why, "stopped_by_halt": bool(halted_by)})
                mk = campaign.mark_excluded(run_dir, why, {"batch": batch, "slot": cell.get("slot"),
                                                           "length_days": cell.get("game_days"), "kit_rc": rc,
                                                           "stopped_by_halt": bool(halted_by),
                                                           **({"halted_by": halted_by[:300],
                                                               "exclusion_policy": campaign.STOPPED_BY_HALT_POLICY}
                                                              if halted_by else {})})
                if not halted_by:
                    self.set_halt(f"{cell['cell']} (slot {cell.get('slot', 0) + 1}, a {cell.get('game_days'):g}-day "
                                  f"world) did not end ok and is excluded: {why}", cell["cell"])
                    ret = "excluded"
                self.log(f"  marked excluded: {mk.get('marker') or '(no folder)'}"
                         + ("; run_meta.json excluded true" if mk.get("run_meta") else "")
                         + (" (stopped_by_halt: not an error of its own)" if halted_by else ""))
        elif cap_mode:
            agents = [x.get("name") for x in ((meta or {}).get("agents") or [])]
            extra = {"w": cell.get("block"), "slot": cell.get("slot"), "length_days": cell.get("game_days"),
                     "agents": agents, "days_elapsed": ((meta or {}).get("stop") or {}).get("days_elapsed"),
                     "day_length_factor": cell.get("day_length_factor", 1.0),
                     "trips": campaign.tripped(meta), "runner_slot": slot["slot"]}
        if run_dir.exists():
            (run_dir / "kit_step.json").write_text(json.dumps(relpaths.relativize(step), indent=1, default=str))
            keep = status == "done" or (status == "partial" and reason in campaign.KEEP_PARTIAL)
            if not cyc and not cap_mode and not keep:
                dest = self.out / "_set_aside" / f"{cell['cell']}__a{attempt}_{status}_{time.strftime('%Y%m%d-%H%M%S')}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(run_dir), str(dest))
                final_dir = dest
                self.log(f"  set aside {cell['cell']} -> {dest.relative_to(self.out)}")
        campaign.ledger_append(ledger, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"],
                                        "seed": start["seed"], "condition": cell["condition"], "attempt": attempt,
                                        "event": "end", "status": status, "stop_reason": reason,
                                        "run_dir": str(final_dir.relative_to(self.out)), "usd": round(usd_cell, 6),
                                        "decisions": decisions, "wall_s": round(wall, 1), "kind": cell["kind"],
                                        "sandbox_denied": sandbox["total"] if sandbox else None, **extra})
        self.log(f"### {'DONE' if status == 'done' else status.upper()} {cell['cell']} (attempt {attempt}) - "
                 f"{why if status == 'excluded' else reason}; {decisions} decisions, ${usd_cell:.4f}, {dur(wall)}; {hmsg}")
        return ret

    # ---------------------------------------------------------------- cycle mode (lengths_cycle)
    def campaign_names(self, n: dict) -> Path | None:
        """Pin the agents' names list (campaign `names.file`) in <out>/names.json when the campaign starts; every world
        draws from the pinned copy. A resume keeps it and warns when the source has changed since."""
        src = n.get("_names_src")
        if not src:
            return None

        def sha(p: Path) -> str:
            return hashlib.sha256(Path(p).read_bytes()).hexdigest()
        pinned = self.out / "names.json"
        st = self.state.setdefault("campaign", {})
        if pinned.exists():
            have = sha(pinned)
            if st.get("names_sha256") and st["names_sha256"] != have:
                raise RuntimeError(f"{pinned} changed since the campaign pinned it ({st['names_sha256'][:12]} -> {have[:12]})")
            if Path(src).exists() and sha(Path(src)) != have:
                self.warn(f"{src} differs from the names list this campaign pinned ({have[:12]}); the campaign keeps "
                          "its pinned copy")
        else:
            shutil.copy2(src, pinned)
            self.log(f"campaign: pinned the names list {src} -> {pinned} ({sha(pinned)[:12]})")
        st["names_sha256"] = sha(pinned)
        st.setdefault("names_source", str(src))
        self.save_state()
        return pinned

    def resume_command(self) -> str:
        """The command that resumes this campaign folder (this session's options, --resume instead of --campaign/--out)."""
        argv, out, skip = sys.argv[1:], [], False
        drop = {"--campaign", "--out", "--resume"}
        for x in argv:
            if skip:
                skip = False
                continue
            if x in drop:
                skip = True
                continue
            if x == "--dry-run" or any(x.startswith(d + "=") for d in drop):
                continue
            out.append(x)
        res = str(self.out)
        try:
            res = str(self.out.relative_to(HERE))   # runs/<x>, relative to the kit folder the command cd's into
        except ValueError:
            pass
        args = " ".join(self.shell_path(x) for x in [*out, "--resume", res])
        return f"cd {self.shell_path(HERE)} && ./run_all.sh {args}"

    @staticmethod
    def shell_path(p) -> str:
        """A path for a printed command: the home folder as ~ (unquoted, so the shell expands it), the rest quoted."""
        s = str(p)
        h = str(Path.home())
        if s == h or s.startswith(h + "/"):
            rest = s[len(h):].lstrip("/")
            return "~/" + shlex.quote(rest) if rest else "~"
        return shlex.quote(s)

    def notify(self, title: str, msg: str) -> bool:
        """A macOS notification (osascript); never raises."""
        if sys.platform != "darwin" or not shutil.which("osascript"):
            return False

        def esc(x: str) -> str:
            return x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
        try:
            r = subprocess.run(["osascript", "-e", f'display notification "{esc(msg[:220])}" with title "{esc(title[:80])}"'],
                               capture_output=True, text=True, timeout=15)
            return r.returncode == 0
        except Exception:  # noqa: BLE001
            return False

    def run_cycle(self, n: dict, ledger: Path, batch: int, rec_jar: Path | None, fb_jar: Path | None,
                  counts: dict) -> dict:
        """Cycle mode: the next worlds of the cycle, up to parallel.worlds (W) at once, until the budget, max_worlds,
        the pool's end, or a halt. Returns {reason, code, detail}: code 0 = ended normally (budget, max_worlds, STOP
        file), 4 = no pool world left, 5 = halted (a world was excluded or the campaign could not go on).
        With W > 1: each world runs in its own thread and runner slot; the next world takes the lowest free slot of
        the length cycle (cycle_state in_flight) and starts only if the spend so far + the reservations of the
        running worlds + its projection fit (reserve_decision); a world that does not fit waits for running worlds to
        end. A halt (any error) stops every other running world (its monitor writes STOP_REQUEST stopped_by_halt);
        the campaign ends once they have all stopped."""
        cap = float(n["budget"]["max_usd_total"])
        W = campaign.parallel_worlds(n)
        if not self.slots:
            self.slots = [self.default_slot()]
        if len(self.slots) < W:
            self.warn(f"parallel.worlds {W} but only {len(self.slots)} runner slot(s) were prepared; running "
                      f"{len(self.slots)} at once")
            W = len(self.slots)
        self.camp_rate, self.camp_rate_src = float(n["budget"]["usd_per_decision_prior"]), "prior"
        if not getattr(self, "camp_halt", None):   # a new session (or a test that cleared the last halt)
            self.halt_pending, self.halt_origin, self.camp_errors = None, None, []
        recs = campaign.ledger_read(ledger)
        # a world whose attempt has a start and no end (the kit was killed): excluded, kept in place, marked; its
        # length slot goes to the next pool world
        st = campaign.replay([r for r in recs if r.get("kind") == "cell"])
        for cell_name, s in st.items():
            if not s.get("open"):
                continue
            start = [r for r in recs if r.get("cell") == cell_name and r.get("event") == "start"][-1]
            d = self.out / (start.get("run_dir") or f"worlds/{cell_name}")
            why = "crashed (no end record; found on resume): the kit was killed or the Mac restarted during this world"
            mk = campaign.mark_excluded(d, why, {"batch": batch, "attempt": s["open"], "found_on_resume": True})
            campaign.ledger_append(ledger, {"batch": batch, "cell": cell_name, "world_id": start.get("world_id"),
                                            "seed": start.get("seed"), "condition": start.get("condition"),
                                            "attempt": s["open"], "event": "end", "status": "excluded",
                                            "stop_reason": "crashed", "exclude_reason": why,
                                            "run_dir": start.get("run_dir") if d.exists() else None, "usd": None,
                                            "decisions": None, "wall_s": None, "kind": "cell", "slot": start.get("slot"),
                                            "length_days": start.get("length_days")})
            counts["excluded"] = counts.get("excluded", 0) + 1
            self.log(f"resume: {cell_name} has no end record; excluded and marked ({mk.get('marker') or 'no folder'}); "
                     f"its slot ({start.get('length_days')} days) goes to the next pool world")

        running: dict[int, dict] = {}   # runner slot -> {"cell", "thread"}
        done_q: queue.Queue = queue.Queue()
        note = {"msg": None}

        def end(reason: str, code: int, detail: str, record: bool = True) -> dict:
            if record:
                r = campaign.ledger_read(ledger)
                cs = campaign.cycle_state(n, r, n.get("_worlds"))
                rec = {"batch": batch, "event": "campaign_end" if code in (0, 4) else "halt", "reason": reason,
                       "detail": detail, "spent_usd": round(self.campaign_spend(), 6), "max_usd_total": cap,
                       "done": len(cs["done"]), "excluded": len(cs["excluded"]), "next_slot": cs["slot"],
                       "next_length_days": cs["length_days"], "parallel_worlds": W}
                sbh = [x.get("cell") for x in r if x.get("event") == "end" and x.get("batch") == batch
                       and x.get("stopped_by_halt")]
                if sbh or code == 5:
                    rec.update({"halted_by": self.halt_origin, "errors": [x for x in [getattr(self, "camp_halt", None)]
                                                                         + self.camp_errors if x],
                                "stopped_by_halt": sbh, "stopped_by_halt_policy": campaign.STOPPED_BY_HALT_POLICY})
                campaign.ledger_append(ledger, rec)
            self.log(f"### CYCLE END: {reason} - {detail}")
            return {"reason": reason, "code": code, "detail": detail}

        def worker(slot: dict, cell: dict) -> None:
            status = None
            try:
                status = self.run_cell(n, cell, 1, batch, ledger, rec_jar, fb_jar)
            except Exception as e:  # noqa: BLE001  (the world may have started: exclude it and halt)
                status = self.cycle_kit_error(n, cell, e, batch, ledger)
            finally:
                done_q.put((slot["slot"], cell, status))

        def reap(timeout: float) -> int:
            """Collect worlds that ended (waits up to timeout for the first one)."""
            got = 0
            while running:
                try:
                    s_, cell_, status_ = done_q.get(timeout=timeout if not got else 0)
                except queue.Empty:
                    break
                running.pop(s_, None)
                counts[status_ or "halt"] = counts.get(status_ or "halt", 0) + 1
                got += 1
            return got

        def halt_reason() -> tuple[str, int, str] | None:
            if self.halt_all:
                return ("key_scan", 5, self.halt_all)
            if getattr(self, "camp_halt", None) or self.api_halt:
                return ("error", 5, self.camp_halt or self.api_halt)
            if self.halt_pending:
                return ("error", 5, f"{self.halt_pending['cell']}: {self.halt_pending['why']}")
            return None

        while True:
            reap(0)
            stop = halt_reason()
            if not stop and self.stop_requested:
                stop = ("stop_requested", 1, "stop requested (Ctrl-C / signal) between worlds")
            if not stop and (self.out / "STOP").exists():
                stop = ("stop_file", 0, f"{self.out / 'STOP'} found; the campaign stops between worlds")
            if stop:
                if running:   # the monitors stop them (halt) or they finish (STOP file); wait for every one
                    if note["msg"] != stop[2]:
                        note["msg"] = stop[2]
                        self.log(f"  waiting for {len(running)} running world(s) to stop: {stop[2][:200]}")
                    reap(5)
                    continue
                final = halt_reason() or stop   # a halt announced by HALT_TRIP is final once its world has ended
                return end(*final)
            if len(running) >= W:
                reap(5)
                continue
            recs = campaign.ledger_read(ledger)
            in_flight = [{"world": r["cell"]["world"], "slot": r["cell"]["slot"]} for r in running.values()]
            cs = campaign.cycle_state(n, recs, n.get("_worlds"), in_flight)
            if n.get("max_worlds") and len(cs["done"]) + len(running) >= int(n["max_worlds"]):
                if running:
                    reap(5)
                    continue
                return end("max_worlds", 0, f"{len(cs['done'])} finished worlds (max_worlds {n['max_worlds']})")
            if not cs["world"]:
                if running:
                    reap(5)
                    continue
                return end("pool_exhausted", 4, f"every accepted world of pool {n['pool']} has been used "
                           f"({len(cs['used'])}); make more (setup/make_world_pool.py --pool-id {n['pool']} --n <more>) "
                           "and resume")
            days = cs["length_days"]
            proj, src = campaign.project_world_usd(n, days, recs)
            spent = self.campaign_spend()
            if running:
                by_dir = self.spend_by_dir()
                reservations = [float(r["cell"].get("est_usd") or 0) - by_dir.get(r["cell"]["cell"], 0.0)
                                for r in running.values()]
                go, _res, msg = campaign.reserve_decision(spent, reservations, proj, cap)
            else:
                go, msg = campaign.world_budget_decision(spent, proj, cap)
            line = f"  slot {cs['slot'] + 1}: a {days:g}-day world on {cs['world']}; {msg} ({src})"
            if not go:
                if running:   # what the running worlds really spend may leave room: check again when one ends
                    key = ("budget", cs["world"], cs["slot"], len(running))
                    if note.get("wait") != key:   # once per waiting world (a long world may hold it for hours)
                        note["wait"] = key
                        self.log(line + f"; waiting for {len(running)} running world(s)")
                    reap(60)
                    continue
                self.log(line)
                return end("budget", 0, msg)
            note["msg"] = None
            note["wait"] = None
            self.log(line)
            free_slots = [sl for sl in self.slots[:W] if sl["slot"] not in running]
            slot = free_slots[0]
            cell = campaign.cycle_cell(n, cs["world"], cs["slot"], days, proj)
            cell["_slot"] = slot
            cell["_parallel"] = {"worlds": W, "running_at_start": len(running)}
            where = f" in runner slot {slot['slot']} (Minecraft 127.0.0.1:{slot['mc_port']})" if W > 1 else ""
            self.log(f"### START {cell['cell']} (slot {cs['slot'] + 1}: {days:g} in-game days, ~{dur(campaign.world_hours(days, campaign.campaign_day_factor(n)) * 3600)}; "
                     f"{len(cs['done'])} finished, {len(cs['excluded'])} excluded, {len(running)} running so far){where} "
                     f"{time.strftime('%F %T')}")
            th = threading.Thread(target=worker, args=(slot, cell), daemon=True, name=f"world-{cell['cell']}")
            running[slot["slot"]] = {"cell": cell, "thread": th}
            th.start()
            if W > 1:   # the next world's pick reads the ledger: give this one's start record a moment (in_flight
                time.sleep(1.0)   # covers it anyway); also spreads the Paper starts a little

    def cycle_kit_error(self, n: dict, cell: dict, e: Exception, batch: int, ledger: Path) -> str:
        """A kit exception while a cycle world ran: exclude it if it started, and halt."""
        why = f"kit error: {type(e).__name__}: {e}"[:300]
        self.log(f"### FAILED {cell['cell']} - {why}")
        rd = self.out / "worlds" / cell["cell"]
        recs = campaign.ledger_read(ledger)
        started = any(r.get("cell") == cell["cell"] and r.get("event") == "start" for r in recs)
        ended = any(r.get("cell") == cell["cell"] and r.get("event") == "end" and r.get("batch") == batch for r in recs)
        if started and not ended:
            campaign.mark_excluded(rd, why, {"batch": batch, "slot": cell["slot"]})
            campaign.ledger_append(ledger, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"],
                                            "seed": None, "condition": cell["condition"], "attempt": 1,
                                            "event": "end", "status": "excluded", "stop_reason": "kit_error",
                                            "exclude_reason": why, "run_dir": f"worlds/{cell['cell']}"
                                            if rd.exists() else None, "usd": None, "decisions": None,
                                            "wall_s": None, "kind": "cell", "slot": cell["slot"],
                                            "length_days": cell.get("game_days")})
        self.set_halt(f"{cell['cell']}: {why}", cell["cell"])
        return "excluded" if started else "halt"

    def campaign_summary_cycle(self, n: dict) -> None:
        """campaign_summary.json / .md for a cycle campaign: one row per world in ledger order."""
        recs = campaign.ledger_read(self.out / "campaign_ledger.jsonl")
        cs = campaign.cycle_state(n, recs, n.get("_worlds"))
        rows = []
        for r in recs:
            if r.get("event") == "end" and r.get("kind") == "cell":
                rows.append({k: r.get(k) for k in ("cell", "world_id", "seed", "slot", "length_days", "status",
                                                    "stop_reason", "exclude_reason", "usd", "decisions", "wall_s",
                                                    "days_elapsed", "agents", "run_dir", "batch", "stopped_by_halt",
                                                    "runner_slot")})
        ends = [r for r in recs if r.get("event") in ("campaign_end", "halt")]
        spent = self.campaign_spend()
        summ = {"campaign_id": n.get("campaign_id"), "mode": "cycle", "lengths_cycle": n.get("lengths_cycle"),
                "spent_usd": round(spent, 6), "max_usd_total": n["budget"]["max_usd_total"],
                "finished": len(cs["done"]), "excluded": len(cs["excluded"]),
                "stopped_by_halt": sum(1 for r in rows if r.get("stopped_by_halt")),
                "stopped_by_halt_policy": campaign.STOPPED_BY_HALT_POLICY,
                "parallel_worlds": campaign.parallel_worlds(n), "next_slot": cs["slot"] + 1,
                "next_length_days": cs["length_days"], "next_world": cs["world"], "last_end": ends[-1] if ends else None,
                "batches": sorted({r.get("batch") for r in recs if r.get("batch")}), "worlds": rows}
        (self.out / "campaign_summary.json").write_text(json.dumps(summ, indent=1, default=str))
        L = [f"# Campaign {n.get('campaign_id')} (cycle {n.get('lengths_cycle')} in-game days)", "",
             f"Spend ${spent:.4f} of ${n['budget']['max_usd_total']:.2f}; {len(cs['done'])} finished, "
             f"{len(cs['excluded'])} excluded ({summ['stopped_by_halt']} of them stopped_by_halt: interrupted when "
             f"another world failed, not errors themselves); up to {summ['parallel_worlds']} world(s) at once; next: "
             f"slot {cs['slot'] + 1} ({cs['length_days']:g} days) on "
             f"{cs['world'] or 'no pool world left'}; last end: {(ends[-1] or {}).get('reason') if ends else '-'}.", "",
             "| world | slot | days | status | reason | $ | wall | agents |", "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            money = "" if r["usd"] is None else f"{r['usd']:.4f}"
            L.append(f"| {r['cell']} | {'' if r['slot'] is None else r['slot'] + 1} | {r['length_days'] or ''} | "
                     f"{r['status'] + (' (stopped_by_halt)' if r.get('stopped_by_halt') else '')} | "
                     f"{(r['exclude_reason'] or r['stop_reason'] or '')[:120]} | {money} | "
                     f"{dur(r['wall_s']) if r['wall_s'] else ''} | {', '.join(r['agents'] or [])} |")
        (self.out / "campaign_summary.md").write_text("\n".join(L) + "\n")

    def run_campaign(self) -> int:
        a = self.a
        n, errs = self.campaign_load(self.rules_root())
        if a.dry_run:
            self.log = lambda msg="": print(relpaths.scrub_text(str(msg)), flush=True)
            self.log(f"### OVERNIGHT KIT campaign dry run {'(MOCK)' if self.mock else ''}")
            self.print_campaign_plan(n, errs)
            if not errs:
                err = self.load_api_key()
                self.log(f"  API key: {'found in ' + self.api_key_source if not err else 'MISSING - ' + err}")
                self.api_key = None
            self.log("(dry run: nothing started, nothing loaded, no request sent, no folder created)")
            return 2 if errs else 0
        if errs:
            print("### NOT STARTED: campaign file problems:\n  - " + "\n  - ".join(errs), flush=True)
            return 2
        err = self.load_api_key()
        if err:
            print(f"### NOT STARTED: {err}. Nothing was created or started.", flush=True)
            return 2
        prev = self.state.get("campaign") or {}
        if prev.get("identity") and prev["identity"] != self.campaign_identity(n):
            print(f"### NOT STARTED: {self.out} holds campaign {prev.get('campaign_id')} ({prev['identity']}); "
                  f"{n['_file']} differs in more than its budget ({self.campaign_identity(n)}). Use a new --out.", flush=True)
            return 2
        self.out.mkdir(parents=True, exist_ok=True)
        busy = self.session_guard()
        if busy:
            print(f"### NOT STARTED: {busy}", flush=True)
            return 2
        self.log = Log(self.out / "kit_log.txt")
        self.state.setdefault("started", self.t_start)
        self.state["args"] = vars(a)
        self.state["mock"] = self.mock
        self.state.setdefault("campaign", {}).update({"file": n["_file"], "campaign_id": n["campaign_id"],
                                                     "identity": self.campaign_identity(n), "budget": n["budget"]})
        shutil.copy2(n["_file"], self.out / f"campaign_{time.strftime('%Y%m%d-%H%M%S')}.json")
        self.max_usd = float(n["budget"]["max_usd_total"])
        self.a.models = n["model"]
        self.plan = self.campaign_steps(n)
        self.camp_halt: str | None = None
        self.camp_budget_stop: str | None = None
        self.cycle_end: dict | None = None
        self.names_file: Path | None = None
        cyc = campaign.is_cycle(n)
        ledger = self.out / "campaign_ledger.jsonl"
        records = campaign.ledger_read(ledger)
        batch = campaign.next_batch(records)
        self.log(f"### OVERNIGHT KIT campaign {n['campaign_id']} batch {batch} {time.strftime('%F %T')} "
                 f"{'(MOCK - not real measurements)' if self.mock else ''}")
        self.print_campaign_plan(n, [])
        self.save_state()
        caff = None
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            caff = subprocess.Popen(["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())])
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGHUP, self._on_signal)
        setup_error = None
        counts: dict = {}
        try:
            try:
                self.kill_orphans()
                self.cleanup_processes("campaign start")
                self.freeze_tree()
                n2, errs2 = self.campaign_load(self.tree)   # the frozen tree's settings.js decides
                if errs2:
                    raise RuntimeError("campaign file vs the frozen tree: " + "; ".join(errs2))
                n = n2
                self.prepare_slots(campaign.parallel_worlds(n))   # slot 1 = server_work/ + tree/; more for W > 1
                rec_jar, fb_jar = self.campaign_jars(n)
                self.state["campaign"]["jars_used"] = {"mcrec": str(rec_jar) if rec_jar else None,
                                                       "flashback": str(fb_jar) if fb_jar else None}
                self.names_file = self.campaign_names(n)
                if campaign.is_cycle(n):   # the next world is known only now (the ledger), for the preflight
                    self.plan = self.campaign_steps(n)
                if not self.preflight() and not a.force:
                    setup_error = "preflight has [FAIL] items (see above; or pass --force)"
            except Exception as e:  # noqa: BLE001
                setup_error = f"{type(e).__name__}: {e}"
            if not setup_error and not self.scan_key("after setup, before any cell"):
                setup_error = self.halt_all
            if setup_error:
                self.log(f"### SETUP FAILED - {setup_error}. Nothing was run.")
                self.state["setup_error"] = setup_error
                return 2
            if cyc:
                self.cycle_end = self.run_cycle(n, ledger, batch, rec_jar, fb_jar, counts)
            cells = campaign.plan_cells(n)   # cycle mode: [] (the legacy loops below do nothing)
            state = campaign.replay(records)
            # crashed attempts of an earlier session: an end record, the folder set aside; the cell runs again
            for c in cells:
                act, att, why = campaign.next_action(state.get(c["cell"]), a.cell_max_attempts)
                s = state.get(c["cell"]) or {}
                if s.get("open"):
                    d = self.out / "worlds" / c["cell"]
                    dest = None
                    if d.exists():
                        dest = self.out / "_set_aside" / f"{c['cell']}__a{s['open']}_crashed_{time.strftime('%Y%m%d-%H%M%S')}"
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(d), str(dest))
                    campaign.ledger_append(ledger, {"batch": batch, "cell": c["cell"], "world_id": c["world"],
                                                    "seed": None, "condition": c["condition"], "attempt": s["open"],
                                                    "event": "end", "status": "failed",
                                                    "stop_reason": "crashed (no end record; found on resume)",
                                                    "run_dir": str(dest.relative_to(self.out)) if dest else None,
                                                    "usd": None, "decisions": None, "wall_s": None, "kind": c["kind"]})
                    self.log(f"resume: {c['cell']} attempt {s['open']} has no end record (crash); set aside "
                             f"{dest.relative_to(self.out) if dest else '(no folder)'}; it runs again")
            records = campaign.ledger_read(ledger)
            for blk in campaign.blocks(cells):
                state = campaign.replay(campaign.ledger_read(ledger))
                todo = []
                for c in blk:
                    act, att, why = campaign.next_action(state.get(c["cell"]), a.cell_max_attempts)
                    if act == "skip":
                        self.log(f"### SKIPPED {c['cell']} ({why})")
                        counts["kept"] = counts.get("kept", 0) + 1
                    else:
                        todo.append((c, att, why))
                if not todo:
                    continue
                stop = ("STOP file" if (self.out / "STOP").exists() else "stop requested (Ctrl-C)" if self.stop_requested
                        else self.halt_all or self.api_halt or self.camp_halt)
                if stop:
                    self.log(f"### NOT RUN block {blk[0]['block']} ({', '.join(c['cell'] for c, _, _ in todo)}): {stop}")
                    counts["not_run"] = counts.get("not_run", 0) + len(todo)
                    continue
                self.camp_rate, self.camp_rate_src = self.campaign_rate(n, campaign.ledger_read(ledger))
                spent = self.campaign_spend()
                go, need, msg = campaign.block_decision(spent, [c for c, _, _ in todo], self.camp_rate,
                                                        float(n["budget"]["max_usd_total"]))
                self.log(f"  block {blk[0]['block']} ({blk[0]['world']}): {msg} (${self.camp_rate:.6f}/decision, "
                         f"{self.camp_rate_src})")
                if not go:
                    for c, att, _ in todo:
                        campaign.ledger_append(ledger, {"batch": batch, "cell": c["cell"], "world_id": c["world"],
                                                        "seed": None, "condition": c["condition"], "attempt": 0,
                                                        "event": "end", "status": "skipped", "stop_reason": msg,
                                                        "run_dir": None, "usd": 0, "decisions": 0, "wall_s": 0,
                                                        "kind": c["kind"]})
                        self.log(f"### SKIPPED {c['cell']} ({msg})")
                    counts["skipped"] = counts.get("skipped", 0) + len(todo)
                    continue
                for c, att, why in todo:
                    stop = ("STOP file" if (self.out / "STOP").exists() else "stop requested (Ctrl-C)" if self.stop_requested
                            else self.halt_all or self.api_halt or self.camp_halt)
                    if stop:
                        self.log(f"### NOT RUN {c['cell']} ({stop})")
                        counts["not_run"] = counts.get("not_run", 0) + 1
                        continue
                    retries_left = int(a.retries)
                    while True:
                        self.log(f"### START {c['cell']} (block {c['block']}, attempt {att}: {why}) {time.strftime('%F %T')}")
                        try:
                            st = self.run_cell(n, c, att, batch, ledger, rec_jar, fb_jar)
                        except Exception as e:  # noqa: BLE001  (one failed cell must not end the campaign)
                            self.log(f"### FAILED {c['cell']} - {type(e).__name__}: {e}")
                            campaign.ledger_append(ledger, {"batch": batch, "cell": c["cell"], "world_id": c["world"],
                                                            "seed": None, "condition": c["condition"], "attempt": att,
                                                            "event": "end", "status": "failed",
                                                            "stop_reason": f"kit error: {type(e).__name__}: {e}"[:300],
                                                            "run_dir": None, "usd": None, "decisions": None,
                                                            "wall_s": None, "kind": c["kind"]})
                            st = "failed"
                        counts[st] = counts.get(st, 0) + 1
                        if st == "failed" and att < a.cell_max_attempts and retries_left > 0 and not (
                                self.stop_requested or self.halt_all or self.api_halt or self.camp_halt):
                            retries_left -= 1
                            att += 1
                            why = "retry after a failure"
                            continue
                        break
        finally:
            self.log("### WRAP-UP: stopping leftovers, the campaign summary")
            self.cleanup_processes("wrap-up")
            if self.api_key and not self.halt_all and not setup_error:
                self.scan_key("wrap-up (the whole output folder)")
            try:
                (self.campaign_summary_cycle if cyc else self.campaign_summary)(n)
            except Exception as e:  # noqa: BLE001
                self.log(f"  summary failed: {type(e).__name__}: {e}")
            if (self.out / "STOP").exists():
                (self.out / "STOP").rename(self.out / f"STOP.used_{time.strftime('%Y%m%d-%H%M%S')}")
            self.state["ended"] = now()
            self.state.setdefault("campaign", {})["batches"] = sorted(set(
                [*(self.state["campaign"].get("batches") or []), batch]))
            self.state["campaign"]["last_counts"] = counts
            for why in (self.api_halt, self.camp_halt, self.camp_budget_stop):
                if why:
                    self.log(f"### campaign stopped early: {why}")
            self.save_state()
            self.log(f"### CAMPAIGN BATCH {batch} ENDED after {dur(now() - self.t_start)}: {json.dumps(counts)}; "
                     f"spend ${self.campaign_spend():.4f} of ${self.max_usd:.2f}. Ledger: {ledger}")
            if self.halt_all:
                self.log(f"### STOPPED: {self.halt_all}. See the ### API KEY FOUND ON DISK lines above.")
            if cyc and not setup_error:
                ce = self.cycle_end or {"reason": "error", "code": 5,
                                        "detail": self.camp_halt or self.halt_all or "the cycle loop ended unexpectedly"}
                self.cycle_end = ce
                self.state["campaign"]["cycle_end"] = ce
                self.save_state()
                notify = (n.get("halt") or {}).get("notify", True)
                if ce["code"] in (3, 5) or self.halt_all:
                    line = campaign.halt_line(ce["detail"], self.resume_command())
                    self.log("#" * 110)
                    self.log(line)
                    self.log("#" * 110)
                    print(line, flush=True)
                    if notify:
                        ok = self.notify(f"Campaign {n['campaign_id']} HALTED", ce["detail"])
                        self.log(f"  macOS notification {'shown' if ok else 'NOT shown (osascript failed)'}")
                elif ce["code"] == 4:
                    line = f"CAMPAIGN PAUSED: {ce['detail']}; resume with {self.resume_command()}"
                    self.log(line)
                    print(line, flush=True)
                    if notify:
                        self.notify(f"Campaign {n['campaign_id']} paused", ce["detail"])
                else:
                    line = f"CAMPAIGN ENDED ({ce['reason']}): {ce['detail']}"
                    self.log(line)
                    print(line, flush=True)
                    if notify and ce["reason"] in ("budget", "max_worlds"):
                        self.notify(f"Campaign {n['campaign_id']} finished", ce["detail"])
            if caff:
                caff.terminate()
        if self.halt_all:
            return 3
        if cyc:
            return int((self.cycle_end or {}).get("code", 5))
        return 0 if not (set(counts) - {"done", "kept"}) else 1

    def campaign_summary(self, n: dict) -> None:
        """campaign_summary.json / .md: the latest end record of every cell, spend, the batches."""
        recs = campaign.ledger_read(self.out / "campaign_ledger.jsonl")
        st = campaign.replay(recs)
        rows = []
        for c in campaign.plan_cells(n):
            e = (st.get(c["cell"]) or {}).get("last_end") or {}
            rows.append({"cell": c["cell"], "block": c["block"], "world": c["world"], "condition": c["condition"],
                         "attempts": (st.get(c["cell"]) or {}).get("attempts", 0), "status": e.get("status") or "not run",
                         "stop_reason": e.get("stop_reason"), "decisions": e.get("decisions"), "usd": e.get("usd"),
                         "wall_s": e.get("wall_s"), "seed": e.get("seed"), "run_dir": e.get("run_dir")})
        spent = self.campaign_spend()
        summ = {"campaign_id": n.get("campaign_id"), "spent_usd": round(spent, 6), "max_usd_total": n["budget"]["max_usd_total"],
                "batches": sorted({r.get("batch") for r in recs if r.get("batch")}), "cells": rows}
        (self.out / "campaign_summary.json").write_text(json.dumps(summ, indent=1))
        L = [f"# Campaign {n.get('campaign_id')}", "", f"Spend ${spent:.4f} of ${n['budget']['max_usd_total']:.2f}; "
             f"batches {summ['batches']}.", "", "| cell | block | status | stop | decisions | $ | wall | attempts |",
             "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            money = "" if r["usd"] is None else f"{r['usd']:.4f}"
            wall = dur(r["wall_s"]) if r["wall_s"] else ""
            L.append(f"| {r['cell']} | {r['block']} | {r['status']} | {r['stop_reason'] or ''} | {r['decisions'] or ''} | "
                     f"{money} | {wall} | {r['attempts']} |")
        (self.out / "campaign_summary.md").write_text("\n".join(L) + "\n")

    # ================================================================ capacity ramp (--plan capacity)
    # QUESTIONS.md Q37 (2026-11-28): how many worlds the Mac runs at once. Step W runs the first W pool worlds of the
    # campaign file's pool at once, each for --ramp-days (1) in-game days, with the campaign's model, K, settings,
    # world setup, names, recorder and Flashback; steps W = 1, 2, ... until the first step where a stop rule holds
    # (campaign.CAPACITY_RULES, campaign.capacity_verdict). The detectors only record (no --halt-on-error: the ramp
    # measures; agent restarts are counted, not a stop), worlds are never excluded or set aside. A kit thread samples
    # the machine every 5 s (common/sysmon.py; <out>/capacity/W<W>_machine.csv) and stops a step's worlds at once on
    # critical memory pressure or swap growth (live rules). Budget: --max-usd; before a step, spend so far + W x the
    # per-world estimate (the prior, then the measured cost per world-hour x 1.25) must fit.
    def capacity_setup(self) -> tuple[dict, list[str], dict, int, float]:
        a = self.a
        n, errs = self.campaign_load(self.rules_root())
        try:
            over = json.loads(a.ramp_rules) if getattr(a, "ramp_rules", None) else None
        except ValueError as e:
            over, errs = None, errs + [f"--ramp-rules: not JSON ({e})"]
        rules, rerrs = campaign.capacity_rules(over)
        errs = list(errs) + rerrs
        ramp_max, days = int(a.ramp_max), float(a.ramp_days)
        if not 1 <= ramp_max <= campaign.MAX_PARALLEL:
            errs.append(f"--ramp-max must be 1..{campaign.MAX_PARALLEL}")
        if not days > 0:
            errs.append("--ramp-days must be > 0")
        if n and not errs and len(n.get("_worlds") or []) < ramp_max:
            errs.append(f"pool {n.get('pool')} has {len(n.get('_worlds') or [])} accepted world(s); --ramp-max "
                        f"{ramp_max} needs {ramp_max} (step W uses the first W)")
        return n, errs, rules, ramp_max, days

    def print_capacity_plan(self, n: dict, errs: list[str], rules: dict, ramp_max: int, days: float) -> None:
        log = self.log or print
        lines = [f"capacity ramp from campaign '{n.get('campaign_id')}' ({n.get('_file')}){' (MOCK)' if self.mock else ''}"
                 f" -> {self.out}"]
        if n.get("k"):
            cost = campaign.capacity_cost(n, ramp_max, days)
            ws = (n.get("_worlds") or [])[:ramp_max]
            dlf = cost["day_length_factor"]
            lines += [f"  model {n.get('model')}, K={n.get('k')}, {days:g} in-game day(s) per world "
                      f"(~{dur(campaign.world_hours(days, dlf) * 3600)} at 20 TPS"
                      + ("" if dlf == 1.0 else f", day_length_factor {dlf:g}: {campaign.min_per_game_day(dlf):g} min per in-game day")
                      + f"); steps W = 1..{ramp_max}; step W runs "
                      f"pool worlds {ws[:1]}..{ws[-1:] if ws else []} (the first W) at once",
                      f"  settings: arm on + {json.dumps(campaign.cell_settings(n, (n.get('conditions') or [{}])[0])) if not errs else '?'}",
                      "  COST ESTIMATE (dry run; high estimate at the campaign's priors):",
                      f"    per world: {days:g} d x 20/60 h{'' if dlf == 1.0 else f' x {dlf:g}'} x {cost['k']} agents x {cost['dpah_prior']:g} decisions/agent-hour x "
                      f"${cost['usd_per_decision_prior']:g}/decision = ${cost['per_world_usd']:.2f}",
                      "    " + "; ".join(f"W={x['w']}: ${x['est_usd']:.2f} (cumulative ${x['cum_usd']:.2f})" for x in cost["steps"]),
                      f"    {cost['formula']}",
                      f"    (the 20-min tests of 2026-11-27 measured 224-263 decisions per agent-hour at about $0.0005 "
                      f"per decision: about ${campaign.world_hours(days, dlf) * cost['k'] * 245 * 0.00049:.2f} per world, "
                      f"${campaign.world_hours(days, dlf) * cost['k'] * 245 * 0.00049 * cost['worlds']:.2f} for the whole ramp)",
                      f"  budget: --max-usd ${self.max_usd:.2f}; a step starts only if spend so far + W x the per-world "
                      "estimate fits (the measured cost per world-hour x 1.25 once a world has finished)",
                      "  stop the ramp at the first step where: "
                      f"a world's TPS over its day < {rules['tps_min']:g}; the mean decisions per agent-hour more than "
                      f"{rules['dpah_drop'] * 100:g}% below W=1's; memory pressure level in {rules['pressure_levels']} "
                      f"(2 warn, 4 critical) in >= {rules['pressure_min_samples']} sample(s); swap growth > "
                      f"{rules['swap_growth_gb']:g} GB; 429/529 on > {rules['api_error_share'] * 100:g}% of calls; any "
                      f"halt detector except {rules['detectors_ignored']} (restarts are recorded, not a stop); a world "
                      "that does not finish its day",
                      f"  live (every 5 s): memory pressure level in {rules['live_pressure_levels']} or swap growth > "
                      f"{rules['live_swap_growth_gb']:g} GB stops the step's worlds at once"]
        if errs:
            lines.append("  PROBLEMS:\n    - " + "\n    - ".join(errs))
        log("\n".join(lines))

    def run_capacity(self) -> int:
        a = self.a
        n, errs, rules, ramp_max, days = self.capacity_setup()
        if a.dry_run:
            self.log = lambda msg="": print(relpaths.scrub_text(str(msg)), flush=True)
            self.log(f"### OVERNIGHT KIT capacity ramp dry run {'(MOCK)' if self.mock else ''}")
            self.print_capacity_plan(n, errs, rules, ramp_max, days)
            if not errs:
                err = self.load_api_key()
                self.log(f"  API key: {'found in ' + self.api_key_source if not err else 'MISSING - ' + err}")
                self.api_key = None
            self.log("(dry run: nothing started, nothing loaded, no request sent, no folder created)")
            return 2 if errs else 0
        print("### capacity ramp: the cost estimate before anything starts", flush=True)
        self.print_capacity_plan(n, errs, rules, ramp_max, days)
        if errs:
            print("### NOT STARTED: problems:\n  - " + "\n  - ".join(errs), flush=True)
            return 2
        err = self.load_api_key()
        if err:
            print(f"### NOT STARTED: {err}. Nothing was created or started.", flush=True)
            return 2
        ident = {"campaign": self.campaign_identity(n), "ramp_days": days, "rules": rules}
        prev = self.state.get("capacity") or {}
        if prev.get("identity") and prev["identity"] != ident:
            print(f"### NOT STARTED: {self.out} holds a capacity ramp with other settings; use a new --out", flush=True)
            return 2
        self.out.mkdir(parents=True, exist_ok=True)
        busy = self.session_guard()
        if busy:
            print(f"### NOT STARTED: {busy}", flush=True)
            return 2
        self.log = Log(self.out / "kit_log.txt")
        self.state.setdefault("started", self.t_start)
        self.state["args"] = vars(a)
        self.state["mock"] = self.mock
        self.state["capacity"] = {"identity": ident, "ramp_max": ramp_max, "days": days, "rules": rules}
        self.state.setdefault("campaign", {}).update({"file": n["_file"], "campaign_id": n["campaign_id"]})
        shutil.copy2(n["_file"], self.out / f"campaign_{time.strftime('%Y%m%d-%H%M%S')}.json")
        self.a.models = n["model"]
        self.plan = [Step("cell", c["cell"], 60 + 90 + c["max_wall_s"], model=n["model"], k=c["k"], arm="on", cell=c, n=None)
                     for c in campaign.capacity_plan(n, 1, days)[0]["cells"]]
        self.camp_halt = None
        self.camp_budget_stop = None
        # the in-world budget guard reads the campaign's $/decision rate (set by run_campaign there; before
        # 2026-11-29 the ramp never set it, so every guard pass raised AttributeError and 3 in a row stopped the step)
        self.camp_rate, self.camp_rate_src = float(n["budget"]["usd_per_decision_prior"]), "prior"
        self.names_file = None
        ledger = self.out / "campaign_ledger.jsonl"
        records = campaign.ledger_read(ledger)
        batch = campaign.next_batch(records)
        self.log(f"### OVERNIGHT KIT capacity ramp batch {batch} {time.strftime('%F %T')} "
                 f"{'(MOCK - not real measurements)' if self.mock else ''}")
        self.print_capacity_plan(n, [], rules, ramp_max, days)
        self.save_state()
        caff = None
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            caff = subprocess.Popen(["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())])
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGHUP, self._on_signal)
        setup_error = None
        result: dict = {"reason": "not run", "recommended_w": None}
        steps_out: list[dict] = []
        try:
            try:
                self.kill_orphans()
                self.cleanup_processes("capacity start")
                self.freeze_tree()
                n2, errs2 = self.campaign_load(self.tree)
                if errs2:
                    raise RuntimeError("campaign file vs the frozen tree: " + "; ".join(errs2))
                n = n2
                self.prepare_slots(ramp_max)
                rec_jar, fb_jar = self.campaign_jars(n)
                self.names_file = self.campaign_names(n)
                if not self.preflight() and not a.force:
                    setup_error = "preflight has [FAIL] items (see above; or pass --force)"
            except Exception as e:  # noqa: BLE001
                setup_error = f"{type(e).__name__}: {e}"
            if not setup_error and not self.scan_key("after setup, before any world"):
                setup_error = self.halt_all
            if setup_error:
                self.log(f"### SETUP FAILED - {setup_error}. Nothing was run.")
                self.state["setup_error"] = setup_error
                return 2
            done_steps = {int(r["w"]): r for r in campaign.ledger_read(ledger) if r.get("event") == "capacity_step"}
            base = done_steps.get(1)
            for step in campaign.capacity_plan(n, ramp_max, days):
                w = step["w"]
                if w in done_steps:
                    rec = done_steps[w]
                    steps_out.append(rec)
                    self.log(f"### step W={w} was measured in batch {rec.get('batch')}: "
                             f"{'; '.join(rec.get('stop_reasons') or []) or 'pass'}")
                    if rec.get("stop_reasons"):
                        result = {"reason": "limit", "w": w, "recommended_w": w - 1 if w > 1 else 0}
                        break
                    continue
                stop = ("STOP file" if (self.out / "STOP").exists() else "stop requested (Ctrl-C)" if self.stop_requested
                        else self.halt_all or self.api_halt)
                if stop:
                    result = {"reason": "stopped", "detail": stop, "w": w,
                              "recommended_w": max([s["w"] for s in steps_out if not s.get("stop_reasons")], default=None)}
                    break
                recs = campaign.ledger_read(ledger)
                m, why = campaign.measured_world_hour_usd(recs, kind="capacity")
                per = (m * campaign.world_hours(days, campaign.campaign_day_factor(n))
                       * float(n["budget"].get("measured_margin", 1.25)) if m is not None
                       else campaign.capacity_world_usd(n, days))
                spent = self.campaign_spend()
                need = w * per
                if spent + need > self.max_usd:
                    result = {"reason": "budget", "w": w, "detail": f"${spent:.4f} spent + ${need:.4f} for step W={w} > "
                              f"--max-usd ${self.max_usd:.2f}",
                              "recommended_w": max([s["w"] for s in steps_out if not s.get("stop_reasons")], default=None)}
                    self.log(f"### capacity: budget stop before W={w}: {result['detail']}")
                    break
                self.log(f"### STEP W={w}: {w} world(s) at once, {days:g} in-game day(s) each; budget ${spent:.4f} spent + "
                         f"${need:.4f} (~${per:.4f}/world, {'measured ' + why if m is not None else 'prior'}) <= "
                         f"${self.max_usd:.2f} {time.strftime('%F %T')}")
                for c in step["cells"]:
                    c["est_usd"] = per
                rec = self.run_capacity_step(n, w, step["cells"], batch, ledger, rec_jar, fb_jar, rules, base)
                steps_out.append(rec)
                if w == 1:
                    base = rec
                self.capacity_summary(n, rules, ramp_max, days, steps_out, None)
                if rec.get("stop_reasons"):
                    result = {"reason": "limit", "w": w, "recommended_w": w - 1}
                    self.log(f"### RAMP STOPS at W={w}: " + "; ".join(rec["stop_reasons"]))
                    break
                if self.api_halt or self.halt_all:
                    result = {"reason": "stopped", "detail": self.api_halt or self.halt_all, "w": w,
                              "recommended_w": None}
                    break
            else:
                result = {"reason": "ramp_max", "w": ramp_max, "recommended_w": ramp_max}
        finally:
            self.log("### WRAP-UP: stopping leftovers, the capacity summary")
            self.cleanup_processes("wrap-up")
            if self.api_key and not self.halt_all and not setup_error:
                self.scan_key("wrap-up (the whole output folder)")
            if not setup_error:
                campaign.ledger_append(ledger, {"batch": batch, "event": "capacity_end", **result,
                                                "spent_usd": round(self.campaign_spend(), 6), "max_usd": self.max_usd,
                                                "rules": rules, "ramp_max": ramp_max, "days": days})
                try:
                    self.capacity_summary(n, rules, ramp_max, days, steps_out, result)
                except Exception as e:  # noqa: BLE001
                    self.log(f"  summary failed: {type(e).__name__}: {e}")
            if (self.out / "STOP").exists():
                (self.out / "STOP").rename(self.out / f"STOP.used_{time.strftime('%Y%m%d-%H%M%S')}")
            self.state["ended"] = now()
            self.state["capacity"]["result"] = result
            self.save_state()
            line = (f"CAPACITY RAMP ENDED ({result.get('reason')}): recommended worlds at once: "
                    f"{result.get('recommended_w')}" + (f"; {result.get('detail')}" if result.get("detail") else "")
                    + f"; spend ${self.campaign_spend():.4f}; table: {relpaths.rec_path(self.out / 'capacity_summary.md')}")
            self.log(line)
            if caff:
                caff.terminate()
        if self.halt_all:
            return 3
        return 0 if result.get("reason") in ("limit", "ramp_max", "budget") else 1

    def run_capacity_step(self, n: dict, w: int, cells: list[dict], batch: int, ledger: Path, rec_jar: Path | None,
                          fb_jar: Path | None, rules: dict, base: dict | None) -> dict:
        """One ramp step: its W worlds at once (threads, runner slots 1..W), the machine sampler with the live stop,
        then the step's metrics and verdict (a capacity_step ledger record)."""
        import csv
        import psutil
        import sysmon
        capdir = self.out / "capacity"
        capdir.mkdir(exist_ok=True)
        csv_path = capdir / f"W{w}_machine.csv"
        swap0 = psutil.swap_memory().used / sysmon.GB
        rows: list[dict] = []
        stop_ev = threading.Event()
        self.cap_stop = None
        campaign.ledger_append(ledger, {"batch": batch, "event": "capacity_step_start", "w": w,
                                        "cells": [c["cell"] for c in cells], "swap_start_gb": round(swap0, 3),
                                        "rules": rules})

        def sampler() -> None:
            psutil.cpu_percent(interval=None)
            with open(csv_path, "a", newline="") as f:
                wr = csv.DictWriter(f, fieldnames=sysmon.FIELDS)
                if f.tell() == 0:
                    wr.writeheader()
                while not stop_ev.is_set():
                    try:
                        r = sysmon.sample()
                        rows.append(r)
                        wr.writerow(r)
                        f.flush()
                        why = campaign.capacity_live_stop(r, swap0, rules)
                        if why and not self.cap_stop:
                            self.cap_stop = why
                            self.log(f"  !! capacity live stop at W={w}: {why}; stopping the step's worlds")
                    except Exception as e:  # noqa: BLE001
                        self.log(f"  machine sample failed: {type(e).__name__}: {e}")
                    stop_ev.wait(5)
        th_s = threading.Thread(target=sampler, daemon=True, name=f"capacity-sampler-W{w}")
        th_s.start()
        results: dict[str, str] = {}

        def worker(c: dict) -> None:
            try:
                results[c["cell"]] = self.run_cell(n, c, 1, batch, ledger, rec_jar, fb_jar)
            except Exception as e:  # noqa: BLE001
                results[c["cell"]] = f"kit error: {type(e).__name__}: {e}"
                self.log(f"### FAILED {c['cell']} - {results[c['cell']]}")
        threads = []
        for i, c in enumerate(cells):
            c["_slot"] = self.slots[i]
            c["_parallel"] = {"worlds": w, "running_at_start": i}
            self.log(f"### START {c['cell']} (W={w}, world {i + 1}/{w}, runner slot {i + 1}: Minecraft "
                     f"127.0.0.1:{self.slots[i]['mc_port']}) {time.strftime('%F %T')}")
            th = threading.Thread(target=worker, args=(c,), daemon=True, name=f"cap-{c['cell']}")
            threads.append(th)
            th.start()
            time.sleep(1.0)
        for th in threads:
            th.join()
        stop_ev.set()
        th_s.join(timeout=15)
        worlds = []
        for i, c in enumerate(cells):
            rd = self.out / "worlds" / c["cell"]
            try:
                meta = json.loads((rd / "run_meta.json").read_text())
            except (OSError, ValueError):
                meta = None
            calls = api_kit.read_llm_calls(rd) if rd.is_dir() else []
            usd = api_kit.run_usd(rd, calls, self.api, api_kit.run_write_ttl(meta))["usd"] if rd.is_dir() else 0.0
            wm = campaign.world_capacity_metrics(meta, calls, usd)
            wm.update({"cell": c["cell"], "world": c["world"], "runner_slot": i + 1, "run_dir": f"worlds/{c['cell']}",
                       "kit_result": results.get(c["cell"])})
            worlds.append(wm)
        rec = campaign.capacity_step(w, worlds, campaign.machine_metrics(rows, swap0))
        rec["live_stop"] = self.cap_stop
        rec["stop_reasons"] = campaign.capacity_verdict(rec, base, rules)
        rec["rules"] = rules
        rec["machine_csv"] = str(csv_path.relative_to(self.out))
        self.cap_stop = None
        campaign.ledger_append(ledger, {"batch": batch, "event": "capacity_step", **rec})
        def f2(v, fmt=".2f"):
            return "?" if v is None else format(v, fmt)
        mach = rec.get("machine") or {}
        self.log(f"### STEP W={w} measured: TPS min {f2(rec['tps_min'])}, decisions/agent-hour mean {f2(rec['dpah_mean'], '.0f')}, "
                 f"swap growth {f2(mach.get('swap_growth_gb'))} GB, pressure samples {mach.get('pressure_counts')}, "
                 f"429/529 {rec['calls_429_529']}/{rec['calls']}, ${rec['usd']:.4f}, restarts {rec['restarts']}: "
                 + ("; ".join(rec["stop_reasons"]) or "pass"))
        return rec

    def capacity_summary(self, n: dict, rules: dict, ramp_max: int, days: float, steps: list[dict],
                         result: dict | None) -> None:
        """capacity_summary.json / .md: one row per step (campaign.capacity_table), the rules and the result."""
        summ = {"campaign_id": n.get("campaign_id"), "model": n.get("model"), "k": n.get("k"), "days_per_world": days,
                "ramp_max": ramp_max, "rules": rules, "result": result, "spent_usd": round(self.campaign_spend(), 6),
                "max_usd": self.max_usd, "cost_estimate": campaign.capacity_cost(n, ramp_max, days), "steps": steps,
                "mock": self.mock}
        (self.out / "capacity_summary.json").write_text(json.dumps(relpaths.relativize(summ), indent=1, default=str))
        L = [f"# Capacity ramp ({n.get('campaign_id')}, {n.get('model')}, K={n.get('k')}, {days:g} in-game day(s) per world)"
             + (" - MOCK, not real measurements" if self.mock else ""), "",
             f"Result: {(result or {}).get('reason', 'running')}; recommended worlds at once: "
             f"{(result or {}).get('recommended_w')}. Spend ${summ['spent_usd']:.4f} (cap ${self.max_usd:.2f}).", "",
             *campaign.capacity_table(steps), "",
             f"Stop rules: {json.dumps(rules)}", "",
             "TPS = game ticks / wall seconds between the console clock readings at the agents' start and at the stop; "
             "decisions per agent-hour = decisions (count rule) / (K x wall hours); 429/529 = calls with a 429 or a "
             "529 (overloaded) on any attempt; swap growth = highest swap during the step - swap at its start; "
             "pressure samples = the kit's 5 s samples per macOS memory pressure level (1 normal, 2 warn, 4 critical)."]
        (self.out / "capacity_summary.md").write_text("\n".join(L) + "\n")

    def _on_signal(self, signum, frame) -> None:  # noqa: ANN001
        if not self.stop_requested:
            self.stop_requested = True
            self.log(f"signal {signum}: finishing the current step cleanly, then wrap-up (again = harder stop)")
        else:
            self.hard_stop = True
            self.log(f"signal {signum} again: stopping the current step now")


class _ScrubbedStream:
    """stdout / stderr with the home folder shown as ~ (relpaths.scrub_text): the kit's output is often captured into
    files of the output folder (overnight_stdout.txt), which are records too."""

    def __init__(self, stream):
        self._s = stream

    def write(self, x):
        return self._s.write(relpaths.scrub_text(x) if isinstance(x, str) else x)

    def flush(self):
        return self._s.flush()

    def __getattr__(self, k):
        return getattr(self._s, k)


def main() -> int:
    sys.stdout = _ScrubbedStream(sys.stdout)
    sys.stderr = _ScrubbedStream(sys.stderr)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", choices=["full", "core", "latency", "quick", "variants", "api", "campaign", "capacity"],
                    default="full",
                    help="full = live trials + latency scripts; core = live trials only; latency = latency scripts only; "
                         "quick = full with shorter windows; variants = only the --variants steps; api = the Anthropic "
                         f"API plan: a 1-agent smoke trial, then the live trials of the API model (default "
                         f"{DEFAULT_API_MODEL}); campaign = conditions x pool worlds from --campaign <file.json> "
                         "(stage_w/run_world.py per cell; see README.md 'Campaign mode'); capacity = the parallel-worlds "
                         "ramp test: 1 in-game day per world with W = 1, 2, ... worlds at a time until a stop rule "
                         "(--campaign gives model, K, settings, world setup and pool; README.md 'Capacity ramp')")
    ap.add_argument("--models", default=None, help=f"comma list; default qwen36,andy42 (plan api: {DEFAULT_API_MODEL}). "
                    "API models come from api_models.json")
    ap.add_argument("--campaign", default=None, help="campaign file (plan campaign; recorder/INTERFACES.md section 8)")
    ap.add_argument("--pool-root", default=None, help="world pools folder (default BENCH/server/world_pool)")
    ap.add_argument("--recorder-jar", default=None, help="McRec plugin jar for a new campaign (default "
                    "BENCH/recorder/build/McRec.jar); a resumed campaign keeps its own copy and refuses another jar")
    ap.add_argument("--no-recorder", action="store_true", help="campaign testing only: cells run without McRec")
    ap.add_argument("--flashback-jar", default=None, help="Flashback Server jar (default: the one jar in "
                    "BENCH/recorder/third_party/flashback/, if the campaign enables flashback)")
    ap.add_argument("--gzip-logs", choices=["off", "keep", "replace"], default="off", help="campaign: compress "
                    "events.jsonl, map_tiles.jsonl and the agent logs after each cell's key scan; keep = .gz next to "
                    "the file, replace = the original is removed once the .gz reads back identical (default off)")
    ap.add_argument("--paper-lock", default=None, help="campaign: hold this lock folder (mkdir; e.g. BENCH/.paper_lock) "
                    "only while a cell's Paper runs")
    ap.add_argument("--lock-owner", default="overnight-campaign", help="owner tag written into the lock folder")
    ap.add_argument("--cell-max-attempts", type=int, default=3, help="campaign: attempts per cell across batches")
    ap.add_argument("--ramp-max", type=int, default=campaign.CAPACITY_DEFAULTS["ramp_max"], help="capacity: the "
                    "largest number of worlds at once (step W runs the first W pool worlds)")
    ap.add_argument("--ramp-days", type=float, default=campaign.CAPACITY_DEFAULTS["days"], help="capacity: in-game "
                    "days per world (1 = 20 min at 20 TPS x the campaign's world_setup.day_length_factor)")
    ap.add_argument("--ramp-rules", default=None, help="capacity: JSON overriding stop rules "
                    "(campaign.CAPACITY_RULES; recorded in the ledger and the summary)")
    ap.add_argument("--ks", default="3,10", help="agent counts for the live trials")
    ap.add_argument("--arms", default="on,off", help="on = new setup (extended_commands true); off = pure baseline "
                    "(extended_commands and every sub-setting off); off_fixes = old setup + the fix switches")
    ap.add_argument("--off-fixes", action="store_true", help="run the 'old setup + fixes' arm (off_fixes) instead of the "
                    "pure baseline (off). QUESTIONS.md Q58 is open, so this is not the default")
    ap.add_argument("--off-fixes-switches", default=None, help="comma list of switches turned on in the off_fixes arm "
                    f"(default {','.join(conditions.FIX_SWITCHES)})")
    ap.add_argument("--measure-min", type=float, default=None, help="live trial measured window (default: bench stage_b.measure_s)")
    ap.add_argument("--warmup-min", type=float, default=None, help="live trial warm-up (default: bench stage_b.warmup_s)")
    ap.add_argument("--sim-min", type=float, default=None, help="latency sim length per run, minutes incl. warm-up (default 12)")
    ap.add_argument("--sim-warmup-min", type=float, default=None, help="default 3")
    ap.add_argument("--latency-ks", default="1 10", help="sim agent counts (run_overnight.sh K_VALUES)")
    ap.add_argument("--latency-configs", default="A B C", help="A = flag off, B = Tier 1 snapshot, C = optimized")
    ap.add_argument("--latency-a-root", default=None, help="tree for config A (default: the frozen tree, flag off)")
    ap.add_argument("--probe-rounds", type=int, default=3)
    ap.add_argument("--cooldown-s", type=int, default=60, help="pause after loading, before each live trial (bench uses 60)")
    ap.add_argument("--deadline", default=None, help="HH:MM; skip steps that would end later")
    ap.add_argument("--variants", default="", help="comma list from variants.json (optional, not run by default)")
    ap.add_argument("--draft-model", default=None, help="lms key of a draft model, for the speculative-decoding variant")
    ap.add_argument("--only", default=None, help="comma list of step names to run (others are dropped)")
    ap.add_argument("--settings-json", default=None, help="extra Mindcraft settings for BOTH arms (changes the baseline!)")
    ap.add_argument("--on-settings-json", default=None, help="extra Mindcraft settings for the ON arm only (e.g. '{\"summary_chunk_size\": 10, \"max_messages\": 20}')")
    ap.add_argument("--tree", default=None, help="Mindcraft tree to freeze (default: the live repo mindcraft-ce)")
    ap.add_argument("--out", default=None, help="output folder (default: overnight/runs/<stamp>_<plan>)")
    ap.add_argument("--resume", default=None, help="continue in this output folder; finished steps are skipped")
    ap.add_argument("--label", default=None, help="name tag for the output folder")
    ap.add_argument("--mc-port", type=int, default=DEFAULT_MC_PORT)
    ap.add_argument("--mindserver-port", type=int, default=None)
    ap.add_argument("--server-src", default=None, help="where to copy Paper files from (default BENCH/server/live, read only)")
    ap.add_argument("--clean-world", default=None, help="seeded world to copy per run (default BENCH/server/clean_world)")
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--skip-lms-check", action="store_true", help="skip common/lmstudio_check.py after the first load of a model")
    ap.add_argument("--run-tests", action="store_true", help="run the unit tests in the frozen tree during preflight")
    ap.add_argument("--lms-bin", default=None)
    ap.add_argument("--mock", default=None, help="URL of mock/mock_lmstudio.mjs (validation only; uses mock/fake_lms)")
    ap.add_argument("--mock-anthropic", default=None, help="URL of mock/mock_anthropic.mjs, the fake Anthropic API "
                    "(validation only, with --mock; never api.anthropic.com)")
    ap.add_argument("--max-usd", type=float, default=15.0, help="cost guard for API models: stop cleanly when the "
                    "night's API spend plus the projected cost of the remaining API steps would exceed this (default 15)")
    ap.add_argument("--guard-every-s", type=float, default=60, help="cost guard check interval during API trials (s)")
    ap.add_argument("--smoke-warmup-s", type=int, default=60, help="API smoke trial warm-up (s)")
    ap.add_argument("--smoke-measure-s", type=int, default=120, help="API smoke trial measured window (s)")
    ap.add_argument("--smoke-retry-wait-s", type=float, default=60, help="wait before the API smoke trial runs once "
                    "more after a failure that no fatal API error explains (429/529/5xx only)")
    ap.add_argument("--cost-prior-usd-per-agent-hour", type=float, default=None, help=argparse.SUPPRESS)  # validation
    ap.add_argument("--allow-battery", action="store_true", help="validation only")
    ap.add_argument("--force", action="store_true", help="run even if preflight has [FAIL] items")
    ap.add_argument("--fail-step", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-variants", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    a.models = a.models or DEFAULT_MODELS.get(a.plan, LOCAL_DEFAULT_MODELS)
    cfg = load_config()
    if a.list_variants:
        v = json.loads((HERE / "variants.json").read_text())
        for group, items in (("LM Studio settings (optional)", v["lmstudio"]), ("Mindcraft request settings, sim only (optional)", v["mindcraft_sim"])):
            print(f"\n{group}:")
            for k, s in items.items():
                print(f"  {k:<30} {s.get('what', '')}\n  {'':<30} source: {s.get('source', '')}")
        return 0
    for k, v in (QUICK if a.plan == "quick" else {"sim_min": 12, "sim_warmup_min": 3}).items():
        if getattr(a, k) is None:
            setattr(a, k, v)
    a.measure_min = a.measure_min if a.measure_min is not None else cfg["stage_b"]["measure_s"] / 60
    a.warmup_min = a.warmup_min if a.warmup_min is not None else cfg["stage_b"]["warmup_s"] / 60
    a.mindserver_port = a.mindserver_port or int(cfg["mindcraft"]["mindserver_port"])
    if a.plan == "variants" and not a.variants:
        ap.error("--plan variants needs --variants")
    if a.plan in ("campaign", "capacity") and not a.campaign and not a.resume:
        ap.error(f"--plan {a.plan} needs --campaign <file.json> (a --resume reuses the file the campaign started with)")
    return Kit(a).run()


if __name__ == "__main__":
    sys.exit(main())
