"""Make a pool of fresh, screened worlds with random seeds (recorder/INTERFACES.md section 7).

  .venv/bin/python setup/make_world_pool.py --pool-id p1 --n 20                   # about 25 s per world
  .venv/bin/python setup/make_world_pool.py --pool-id p1 --n 20 --max-tries 60 --pregen-radius 96 \
      --criteria '{"min_land_frac_r64": 0.8, "min_trees_r64": 8}'
  .venv/bin/python setup/make_world_pool.py --pool-id p1 --n 25                   # resume: adds worlds until 25 pass

Per try: a seed from secrets.randbits(64) (a signed long) -> a new world in a scratch Paper folder
(server/world_pool/<pool>/_scratch/, a copy of server/live's jar, libraries, configs and bukkit.yml with the
connection throttle off; server/live itself is only read) -> pregenerate and screen it with the McRec plugin in tools
mode (`mcrec pregen <r>`, `mcrec screen 64`; no chunk stays force-loaded) -> read `Seed:` from Paper's `seed`
command -> save and stop -> move the world to server/world_pool/<pool>/wNNNN/ (passed) or _rejected/xNNNN/, each
with world_meta.json -> update index.json. Every world gets a new seed; a seed already in the pool is drawn again.
Nothing is deleted. Resumable: run it again with the same --pool-id (and the same criteria and radius) and it
continues numbering until --n worlds have passed (or --max-tries tries were made in this session).

Without the McRec jar (or with --console-fallback) the screen falls back to vanilla console commands:
`forceload add` around spawn (then `forceload remove all`) and `execute if biome ~ ~ ~ #minecraft:is_ocean`. That
checks only "no ocean at spawn"; land, trees and lava are then recorded as not screened.

Default criteria: no ocean at spawn; land_frac_r64 >= 0.75 (share of columns within 64 blocks that are not water,
lava or ice); trees_r64 >= 5 (tree trunks under canopy within 64 blocks); lava_r32 == 0 (no surface lava within 32).
Live Paper runs take BENCH/.paper_lock (mkdir; waits while another run holds it), only while Paper runs.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import LIVE_DIR, ROOT, WORLD_DIRS, load_config, resolve_java, sha256_file, write_json  # noqa: E402
from paper import PaperServer  # noqa: E402
from paperlock import PaperLock  # noqa: E402
import worldpool  # noqa: E402

DEFAULT_CRITERIA = {"ocean_at_spawn": False, "min_land_frac_r64": 0.75, "min_trees_r64": 5, "max_lava_r32": 0,
                    "screen_radius": 64}
SCRATCH_FILES = ["libraries", "cache", "versions", "config", "bukkit.yml", "spigot.yml", "commands.yml", "help.yml",
                 "permissions.yml", "eula.txt"]
DEFAULT_JAR = ROOT / "recorder" / "build" / "McRec.jar"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def evaluate(screen: dict, criteria: dict, method: str) -> tuple[bool, list[str]]:
    """(pass, reasons) of a SCREEN result against the criteria. Pure."""
    r = int(criteria.get("screen_radius", 64))
    reasons = []
    if criteria.get("ocean_at_spawn") is False and screen.get("ocean_at_spawn") is not False:
        reasons.append("ocean at spawn" if screen.get("ocean_at_spawn") else "ocean at spawn not screened")
    if method == "console_fallback":
        return not reasons, reasons
    lf = screen.get(f"land_frac_r{r}")
    if criteria.get(f"min_land_frac_r{r}") is not None and (lf is None or lf < criteria[f"min_land_frac_r{r}"]):
        reasons.append(f"land_frac_r{r} {lf} < {criteria[f'min_land_frac_r{r}']}")
    tr = screen.get(f"trees_r{r}")
    if criteria.get(f"min_trees_r{r}") is not None and (tr is None or tr < criteria[f"min_trees_r{r}"]):
        reasons.append(f"trees_r{r} {tr} < {criteria[f'min_trees_r{r}']}")
    lv = screen.get("lava_r32")
    if criteria.get("max_lava_r32") is not None and (lv is None or lv > criteria["max_lava_r32"]):
        reasons.append(f"lava_r32 {lv} > {criteria['max_lava_r32']}")
    return not reasons, reasons


class Pool:
    def __init__(self, a: argparse.Namespace):
        self.a = a
        self.cfg = load_config()
        self.dir = worldpool.pool_dir(ROOT, a.pool_id)
        self.scratch = self.dir / "_scratch"
        self.index_path = self.dir / "index.json"
        self.criteria = {**DEFAULT_CRITERIA, **(json.loads(a.criteria) if a.criteria else {})}
        self.src = Path(a.server_src).resolve() if a.server_src else LIVE_DIR
        self.jar = None if a.console_fallback else Path(a.recorder_jar).resolve()
        if self.jar is not None and not self.jar.exists():
            print(f"! recorder jar {self.jar} not found: using the console fallback (ocean check only)")
            self.jar = None
        self.method = "mcrec" if self.jar else "console_fallback"

    # ------------------------------------------------------------------ index
    def load_index(self) -> dict:
        if self.index_path.exists():
            idx = json.loads(self.index_path.read_text())
            if idx.get("criteria") != self.criteria or idx.get("pregen_radius") != self.a.pregen_radius:
                sys.exit(f"✗ {self.index_path} was made with criteria {idx.get('criteria')} and pregen radius "
                         f"{idx.get('pregen_radius')}; this run asks for {self.criteria} / {self.a.pregen_radius}. "
                         "Use the same settings to resume, or a new --pool-id.")
            return idx
        return {"pool_id": self.a.pool_id, "created": now_iso(), "criteria": self.criteria,
                "pregen_radius": self.a.pregen_radius, "screen_method": self.method, "tries": []}

    def save_index(self, idx: dict) -> None:
        idx["updated"] = now_iso()
        idx["passed"] = sum(1 for t in idx["tries"] if t.get("pass"))
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(idx, indent=1) + "\n")
        tmp.replace(self.index_path)

    # ------------------------------------------------------------------ scratch server
    def prepare_scratch(self) -> None:
        s = self.cfg["server"]
        jar = s["paper_jar"]
        if self.src.resolve() == self.scratch.resolve():
            sys.exit("✗ --server-src must not be the scratch folder")
        self.scratch.mkdir(parents=True, exist_ok=True)
        if not (self.scratch / jar).exists():
            print(f"scratch: copying Paper files from {self.src} -> {self.scratch} (read only; no worlds, no logs)")
            shutil.copy2(self.src / jar, self.scratch / jar)
        for f in SCRATCH_FILES:
            src, dst = self.src / f, self.scratch / f
            if dst.exists() or not src.exists():
                continue
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst)
        for f in ("ops.json", "whitelist.json", "banned-players.json", "banned-ips.json"):
            if not (self.scratch / f).exists():
                (self.scratch / f).write_text("[]\n")
        bk = self.scratch / "bukkit.yml"   # setup/prepare_server.py tune_bukkit(): no connection throttle
        if bk.exists():
            bk.write_text(re.sub(r"(connection-throttle:\s*)-?\d+", r"\g<1>-1", bk.read_text()))
        if not (self.scratch / "eula.txt").exists() or "eula=true" not in (self.scratch / "eula.txt").read_text():
            sys.exit(f"✗ {self.scratch}/eula.txt missing or not accepted (copy it from {self.src})")
        pl = self.scratch / "plugins"
        pl.mkdir(exist_ok=True)
        bst = pl / "bStats"
        bst.mkdir(exist_ok=True)
        if not (bst / "config.yml").exists():   # no usage metrics from a scratch server
            (bst / "config.yml").write_text("enabled: false\nlogFailedRequests: false\n")
        inst = pl / "McRec.jar"
        if self.jar:
            if not inst.exists() or sha256_file(inst) != sha256_file(self.jar):
                if inst.exists():
                    shutil.move(str(inst), str(self.dir / f"_McRec.jar.replaced_{time.strftime('%Y%m%d-%H%M%S')}"))
                shutil.copy2(self.jar, inst)
        elif inst.exists():  # fallback run: keep the plugin out of the way (moved, not deleted)
            shutil.move(str(inst), str(self.dir / f"_McRec.jar.unused_{time.strftime('%Y%m%d-%H%M%S')}"))
        for d in WORLD_DIRS:   # a crashed earlier try: move its world aside
            if (self.scratch / d).exists():
                dest = self.dir / "_rejected" / f"_crashed_{time.strftime('%Y%m%d-%H%M%S')}"
                dest.mkdir(parents=True, exist_ok=True)
                shutil.move(str(self.scratch / d), str(dest / d))
                print(f"scratch: moved leftover {d} -> {dest}")

    def write_properties(self, seed: int) -> None:
        s = self.cfg["server"]
        props = dict(s["properties"])
        props.update({"level-seed": str(seed), "level-name": "world", "server-port": str(self.a.port),
                      "server-ip": "127.0.0.1", "online-mode": "false", "enable-rcon": "false",
                      "enable-query": "false", "max-players": "1"})
        (self.scratch / "server.properties").write_text(
            "# written by mc-capacity-bench setup/make_world_pool.py (scratch server, LOCAL ONLY)\n"
            + "".join(f"{k}={v}\n" for k, v in props.items()))

    # ------------------------------------------------------------------ one try
    def one(self, idx: dict, java: str) -> dict:
        s = self.cfg["server"]
        seen = {t.get("seed") for t in idx["tries"]}
        seed = worldpool.new_seed()
        while worldpool.seed_str(seed) in seen:
            seed = worldpool.new_seed()
        n_try = len(idx["tries"]) + 1
        self.write_properties(seed)
        logs = self.dir / "_logs"
        logs.mkdir(exist_ok=True)
        extra = []
        if self.jar:
            tcfg = self.scratch / "mcrec_tools.json"
            tcfg.write_text(json.dumps({"enabled": True, "mode": "tools", "run_id": f"{self.a.pool_id}_t{n_try:04d}",
                                        "expect_seed": worldpool.seed_str(seed)}) + "\n")
            extra = [f"-Dmcrec.config={tcfg.resolve()}"]
        srv = PaperServer(self.scratch, java, s["paper_jar"], s["xms"], s["xmx"], logs / f"t{n_try:04d}_console.log",
                          extra_jvm=extra)
        got: dict = {}

        def on_line(line: str) -> None:
            p = worldpool.parse_mcrec(line)
            if p:
                got.setdefault(p[0], p[1])
            m = worldpool.SEED_REPLY_RE.search(line)
            if m and "[McRec]" not in line:
                got.setdefault("seed_reply", int(m.group(1)))
            if "Test passed" in line or "Test failed" in line:
                got.setdefault("biome_test", "passed" in line)
            if "No chunks were removed" in line or "Unmarked" in line or "removed from being force loaded" in line \
                    or "No chunks are force loaded" in line:
                got.setdefault("forceload_removed", line)

        def wait_for(key: str, timeout: float) -> bool:
            t_end = time.time() + timeout
            while time.time() < t_end:
                if key in got or "SETUP_ERROR" in got:
                    return key in got
                if not srv.alive():
                    return False
                time.sleep(0.2)
            return key in got

        srv.add_listener(on_line)
        t0 = time.time()
        rec: dict = {"world_id": None, "seed": worldpool.seed_str(seed), "try": n_try, "pass": False, "reasons": []}
        screen: dict = {}
        pregen: dict = {}
        err = None
        try:
            srv.start()
            if not srv.wait_ready(max(300, s["ready_timeout_s"])):
                raise RuntimeError("Paper did not report Done")
            if self.jar:
                if not wait_for("READY", 60):
                    raise RuntimeError(f"no McRec READY (SETUP_ERROR {got.get('SETUP_ERROR')})")
                srv.command(f"mcrec pregen {self.a.pregen_radius}")
                if not wait_for("PREGEN_DONE", 900):
                    raise RuntimeError("no PREGEN_DONE")
                pregen = got["PREGEN_DONE"]
                srv.command(f"mcrec screen {int(self.criteria.get('screen_radius', 64))}")
                if not wait_for("SCREEN", 300):
                    raise RuntimeError("no SCREEN")
                screen = dict(got["SCREEN"])
            else:
                r = self.a.pregen_radius
                srv.command(f"forceload add ~-{r} ~-{r} ~{r} ~{r}")
                time.sleep(max(5.0, r / 8))   # the tickets generate the chunks in the background
                srv.command("execute if biome ~ ~ ~ #minecraft:is_ocean")
                wait_for("biome_test", 30)
                srv.command("forceload remove all")
                wait_for("forceload_removed", 30)
                time.sleep(2)
                screen = {"radius": None, "ocean_at_spawn": got.get("biome_test"), "spawn_biome": None,
                          "note": "console fallback: only the ocean test ran; land, trees and lava not screened"}
                pregen = {"radius": r, "method": "forceload add / forceload remove all"}
            srv.command("seed")
            wait_for("seed_reply", 15)
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
        finally:
            rc = srv.save_and_stop(s["stop_timeout_s"]) if srv.proc else None
        reported = got.get("seed_reply")
        ok, reasons = (False, [f"error: {err}"]) if err else evaluate(screen, self.criteria, self.method)
        if not err and reported != seed:
            ok, reasons = False, reasons + [f"seed mismatch: asked {seed}, Paper reports {reported}"]
        if not err and self.jar and worldpool.seed_int(screen.get("seed")) != seed:
            ok, reasons = False, reasons + [f"seed mismatch: McRec screen reports {screen.get('seed')}"]
        if not (self.scratch / "world").is_dir():
            ok, reasons = False, reasons + ["no world folder after stop"]
        passed = [t for t in idx["tries"] if t.get("pass")]
        rejected = [t for t in idx["tries"] if not t.get("pass")]
        wid = f"w{len(passed) + 1:04d}" if ok else f"x{len(rejected) + 1:04d}"
        dest = (self.dir / wid) if ok else (self.dir / "_rejected" / wid)
        dest.mkdir(parents=True, exist_ok=False)
        for d in WORLD_DIRS:
            if (self.scratch / d).exists():
                shutil.move(str(self.scratch / d), str(dest / d))
        meta = {
            "world_id": wid, "pool_id": self.a.pool_id, "seed": worldpool.seed_str(seed),
            "seed_reported": worldpool.seed_str(reported), "paper_jar_sha256": sha256_file(self.scratch / s["paper_jar"]),
            "paper_version": s.get("paper_version"), "paper_build": s.get("paper_build"),
            "spawn": screen.get("spawn"), "pregen_radius": self.a.pregen_radius, "pregen": pregen,
            "tree_sha256": worldpool.tree_sha256(dest), "created": now_iso(), "try": n_try,
            "screen_method": self.method, "recorder_jar_sha256": sha256_file(self.jar) if self.jar else None,
            "criteria": self.criteria, "server_exit_code": rc, "took_s": round(time.time() - t0, 1),
            "screen": {"spawn_biome": screen.get("spawn_biome"), "ocean_at_spawn": screen.get("ocean_at_spawn"),
                       **{k: v for k, v in screen.items() if re.match(r"(land_frac|trees|y_range)_r\d+$", k)},
                       "lava_r32": screen.get("lava_r32"), "pass": ok, "reasons": reasons,
                       "raw": screen},
            "console_log": str((logs / f"t{n_try:04d}_console.log").relative_to(self.dir)),
        }
        write_json(dest / "world_meta.json", meta)
        rec.update({"world_id": wid, "pass": ok, "reasons": reasons, "seed_reported": meta["seed_reported"],
                    "took_s": meta["took_s"], "dir": str(dest.relative_to(self.dir))})
        return rec

    def run(self) -> int:
        a = self.a
        self.dir.mkdir(parents=True, exist_ok=True)
        idx = self.load_index()
        java = resolve_java(self.cfg)
        if not java:
            sys.exit(f"✗ no Java >= {self.cfg['server']['java_min']}")
        self.prepare_scratch()
        self.save_index(idx)
        tries = 0
        lock = None if a.no_lock else PaperLock(Path(a.paper_lock), a.lock_owner, log=print)
        while sum(1 for t in idx["tries"] if t.get("pass")) < a.n and tries < a.max_tries:
            tries += 1
            if lock:
                lock.acquire()
            try:
                rec = self.one(idx, java)
            finally:
                if lock:
                    lock.release()
            idx["tries"].append(rec)
            self.save_index(idx)
            have = sum(1 for t in idx["tries"] if t.get("pass"))
            print(f"[{time.strftime('%H:%M:%S')}] try {rec['try']}: seed {rec['seed']} -> "
                  f"{'PASS ' + rec['world_id'] if rec['pass'] else 'reject (' + '; '.join(rec['reasons']) + ')'} "
                  f"in {rec.get('took_s')} s; {have}/{a.n} passed")
        have = sum(1 for t in idx["tries"] if t.get("pass"))
        print(f"pool {a.pool_id}: {have} of {a.n} worlds passed ({len(idx['tries'])} tries in all) -> {self.dir}")
        return 0 if have >= a.n else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pool-id", required=True)
    ap.add_argument("--n", type=int, required=True, help="worlds that must pass")
    ap.add_argument("--max-tries", type=int, default=None, help="tries in this session (default 4 x n)")
    ap.add_argument("--pregen-radius", type=int, default=96)
    ap.add_argument("--criteria", default=None, help="JSON merged into the default criteria")
    ap.add_argument("--recorder-jar", default=str(DEFAULT_JAR))
    ap.add_argument("--console-fallback", action="store_true", help="screen without McRec (ocean check only)")
    ap.add_argument("--server-src", default=None, help="Paper files to copy (default server/live, read only)")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--paper-lock", default=str(ROOT / ".paper_lock"))
    ap.add_argument("--lock-owner", default="make_world_pool")
    ap.add_argument("--no-lock", action="store_true", help="the caller already holds BENCH/.paper_lock")
    a = ap.parse_args()
    if not re.match(r"^[A-Za-z0-9_-]+$", a.pool_id):
        ap.error("--pool-id: letters, digits, _ and - only")
    a.max_tries = a.max_tries if a.max_tries is not None else 4 * a.n
    return Pool(a).run()


if __name__ == "__main__":
    sys.exit(main())
