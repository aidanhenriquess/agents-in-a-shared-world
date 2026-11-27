#!/usr/bin/env python3
"""Footprint experiment: Paper (port 25633) + Mindcraft copy with stub model; per-process CPU time / RSS sampling.

usage: run_fp.py NAME N_AGENTS MEASURE_S [--warmup S] [--env K=V ...] [--prop K=V ...] [--ext] [--paper-world K=V ...]
Never deletes anything: old worlds and bots/ folders are moved into the run folder.
"""
import argparse, csv, json, os, shutil, signal, subprocess, sys, threading, time
from pathlib import Path

O = Path(__file__).resolve().parent
BENCH = Path("<BENCH>")
sys.path.insert(0, str(BENCH / "common"))
from paper import PaperServer, TpsSampler  # noqa: E402  (read-only import)

SERVER = O / "server"
MC = O / "mc"
CLEAN = BENCH / "server" / "clean_world"
JAVA = "/opt/homebrew/opt/openjdk@21/bin/java"
JCMD = "/opt/homebrew/opt/openjdk@21/bin/jcmd"
WORLD_DIRS = ("world", "world_nether", "world_the_end")


def cputime_s(s):
    # ps TIME: [[dd-]hh:]mm:ss.cc
    d = 0
    if "-" in s:
        dd, s = s.split("-", 1); d = int(dd)
    parts = [float(p) for p in s.split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return d * 86400 + sec


def proc_table():
    out = subprocess.run(["ps", "-Ao", "pid=,ppid=,time=,rss=,command="], capture_output=True, text=True).stdout
    rows = {}
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        pid, ppid, t, rss, cmd = parts
        rows[int(pid)] = (int(ppid), cputime_s(t), int(rss) * 1024, cmd)
    return rows


class Sampler(threading.Thread):
    def __init__(self, out, java_pid, mind_pid, interval=5):
        super().__init__(daemon=True)
        self.out, self.java_pid, self.mind_pid, self.interval = out, java_pid, mind_pid, interval
        self.halt = threading.Event()

    def run(self):
        with open(self.out, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t", "pid", "role", "name", "cpu_s", "rss_b"])
            while not self.halt.is_set():
                t = time.time()
                rows = proc_table()
                if self.java_pid in rows:
                    r = rows[self.java_pid]
                    w.writerow([round(t, 2), self.java_pid, "paper", "paper", r[1], r[2]])
                if self.mind_pid and self.mind_pid in rows:
                    r = rows[self.mind_pid]
                    w.writerow([round(t, 2), self.mind_pid, "mindserver", "main", r[1], r[2]])
                    for pid, (ppid, cpu, rss, cmd) in rows.items():
                        if ppid == self.mind_pid and "init_agent.js" in cmd:
                            nm = cmd.split("init_agent.js", 1)[1].split()[0]
                            w.writerow([round(t, 2), pid, "agent", nm, cpu, rss])
                f.flush()
                self.halt.wait(self.interval)


def heap_info(pid):
    try:
        return subprocess.run([JCMD, str(pid), "GC.heap_info"], capture_output=True, text=True, timeout=20).stdout
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


def set_props(path, kv):
    lines = path.read_text().splitlines()
    keys = dict(kv)
    out = []
    for ln in lines:
        k = ln.split("=", 1)[0]
        if k in keys:
            out.append(f"{k}={keys.pop(k)}")
        else:
            out.append(ln)
    out += [f"{k}={v}" for k, v in keys.items()]
    path.write_text("\n".join(out) + "\n")


def yaml_set(path, dotted, value):
    """minimal in-place setter for simple nested YAML keys (indent 2), used for paper-world-defaults.yml"""
    lines = path.read_text().splitlines()
    keys = dotted.split(".")
    depth, start = 0, 0
    for i in range(start, len(lines)):
        ln = lines[i]
        ind = len(ln) - len(ln.lstrip(" "))
        if ln.strip().startswith(keys[depth] + ":") and ind == depth * 2:
            if depth == len(keys) - 1:
                lines[i] = " " * ind + f"{keys[depth]}: {value}"
                path.write_text("\n".join(lines) + "\n")
                return True
            depth += 1
    raise KeyError(dotted)


def stop_mind(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGINT)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=20); return
    except subprocess.TimeoutExpired:
        pass
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL); proc.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name"); ap.add_argument("n", type=int); ap.add_argument("measure", type=int)
    ap.add_argument("--warmup", type=int, default=90)
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--prop", action="append", default=[])
    ap.add_argument("--paper-world", action="append", default=[])
    ap.add_argument("--setting", action="append", default=[], help="mindcraft settings key=json")
    ap.add_argument("--ext", action="store_true")
    ap.add_argument("--no-agents", action="store_true")
    ap.add_argument("--mc", default="mc")
    a = ap.parse_args()
    global MC
    MC = O / a.mc

    run = O / "runs" / a.name
    if run.exists():
        run = O / "runs" / f"{a.name}__{time.strftime('%H%M%S')}"
    run.mkdir(parents=True)
    # move leftovers aside (never delete)
    for d in WORLD_DIRS:
        if (SERVER / d).exists():
            dest = O / "used_worlds" / f"{run.name}_prev" / d
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(SERVER / d), str(dest))
    if (MC / "bots").exists():
        dest = O / "used_bots" / f"{run.name}_prev"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(MC / "bots"), str(dest))
    for d in WORLD_DIRS:
        shutil.copytree(CLEAN / d, SERVER / d)
    # server config for this run (restore baseline copies first)
    base = O / "server_baseline"
    if not base.exists():
        base.mkdir()
        shutil.copy(SERVER / "server.properties", base / "server.properties")
        shutil.copy(SERVER / "config" / "paper-world-defaults.yml", base / "paper-world-defaults.yml")
        shutil.copy(SERVER / "spigot.yml", base / "spigot.yml")
    shutil.copy(base / "server.properties", SERVER / "server.properties")
    shutil.copy(base / "paper-world-defaults.yml", SERVER / "config" / "paper-world-defaults.yml")
    shutil.copy(base / "spigot.yml", SERVER / "spigot.yml")
    if a.prop:
        set_props(SERVER / "server.properties", [p.split("=", 1) for p in a.prop])
    for pw in a.paper_world:
        k, v = pw.split("=", 1)
        if k.startswith("spigot:"):
            yaml_set(SERVER / "spigot.yml", k[len("spigot:"):], v)
        else:
            yaml_set(SERVER / "config" / "paper-world-defaults.yml", k, v)

    meta = {"name": a.name, "n": a.n, "measure": a.measure, "warmup": a.warmup, "env": a.env, "prop": a.prop,
            "paper_world": a.paper_world, "ext": a.ext, "mc": a.mc, "setting": a.setting, "started": time.time()}
    (run / "meta.json").write_text(json.dumps(meta, indent=2))

    server = PaperServer(SERVER, JAVA, "paper-1.21.11-132.jar", "4G", "4G", run / "server_console.log")
    mind = None
    sampler = None
    tps = None
    try:
        t_srv = time.time()
        server.start()
        if not server.wait_ready(300):
            raise RuntimeError("paper not ready")
        meta["server_ready_s"] = time.time() - t_srv
        print(f"server ready in {meta['server_ready_s']:.1f}s", flush=True)
        tps = TpsSampler(server, run / "server_tps.csv", 5)
        tps.start()
        settings = {
            "minecraft_version": "1.21.11", "host": "127.0.0.1", "port": 25633, "auth": "offline",
            "base_profile": "assistant", "load_memory": False, "init_message": "", "only_chat_with": [],
            "allow_insecure_coding": False, "allow_vision": False, "speak": False, "render_bot_view": False,
            "auto_open_ui": False, "log_all_prompts": False, "mindserver_port": 18633,
            "extended_commands": bool(a.ext),
        }
        for s in a.setting:
            k, v = s.split("=", 1)
            settings[k] = json.loads(v)
        profiles = [str(O / "profiles" / f"agent_{i:02d}.json") for i in range(1, a.n + 1)]
        env = dict(os.environ)
        env.update({
            "SETTINGS_JSON": json.dumps(settings), "PROFILES": json.dumps(profiles),
            "BENCH_LOG_DIR": str(run / "mindcraft"), "BENCH_SELF_PROMPT": "You are a player in this Minecraft world. Play the game.",
            "BENCH_KEEP_ALIVE": "1", "BENCH_CAPTURE_PROMPTS": "0", "BENCH_CONTEXT_TOKENS": "16384",
            "BENCH_CHARS_PER_TOKEN_FLOOR": "3.0", "MINDCRAFT_BIND_HOST": "127.0.0.1",
            "FOOTPRINT_DIR": str(run / "fp"),
        })
        for e in a.env:
            k, v = e.split("=", 1)
            env[k] = v
        java_pid = server.proc.pid
        if not a.no_agents:
            mc_log = open(run / "mindcraft_console.log", "a")
            mind = subprocess.Popen(["node", "main.js"], cwd=MC, env=env, stdout=mc_log, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        meta["t_mind_start"] = time.time()
        sampler = Sampler(run / "proc.csv", java_pid, mind.pid if mind else None, 5)
        sampler.start()
        t_end = time.time() + a.warmup + a.measure
        meta["t_measure_start"] = meta["t_mind_start"] + a.warmup
        meta["t_measure_end"] = t_end
        (run / "meta.json").write_text(json.dumps(meta, indent=2))
        heaps = []
        last_heap = 0
        while time.time() < t_end:
            time.sleep(2)
            if mind is not None and mind.poll() is not None:
                meta["status"] = f"mindcraft exited {mind.returncode}"; break
            if not server.alive():
                meta["status"] = "server exited"; break
            if time.time() - last_heap > 30:
                last_heap = time.time()
                heaps.append({"t": time.time(), "out": heap_info(java_pid)})
        (run / "heap_info.json").write_text(json.dumps(heaps, indent=1))
        meta.setdefault("status", "ok")
    except KeyboardInterrupt:
        meta["status"] = "interrupted"
    except Exception as e:  # noqa: BLE001
        meta["status"] = f"error {e}"
    finally:
        if sampler:
            sampler.halt.set(); sampler.join(10)
        if mind is not None:
            stop_mind(mind)
        if tps:
            tps.stop()
        meta["server_rc"] = server.save_and_stop(120) if server.proc else None
        for d in WORLD_DIRS:
            if (SERVER / d).exists():
                (run / "world_final").mkdir(exist_ok=True)
                shutil.move(str(SERVER / d), str(run / "world_final" / d))
        if (MC / "bots").exists():
            shutil.move(str(MC / "bots"), str(run / "bots"))
        meta["ended"] = time.time()
        (run / "meta.json").write_text(json.dumps(meta, indent=2))
        print("done", meta.get("status"), run, flush=True)


if __name__ == "__main__":
    main()
