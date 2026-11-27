import json, os, subprocess, time
from pathlib import Path
BENCH = Path("<BENCH>")
ME = Path("<SCRATCH>/opt/playtest-pre")
LOGS = BENCH / "research/optimization/playtest/pre"
cfg = json.loads((BENCH / "bench.config.json").read_text())
mc = cfg["mindcraft"]
settings = dict(mc["settings_overrides"])
settings.update({"port": 25620, "host": "127.0.0.1", "mindserver_port": 8120, "extended_commands": True})
env = dict(os.environ)
env.update({
    "SETTINGS_JSON": json.dumps(settings),
    "PROFILES": json.dumps([str(ME / "agent_01_stub.json")]),
    "BENCH_LOG_DIR": str(LOGS / "mindcraft_logs"),
    "BENCH_SELF_PROMPT": mc["self_prompt"],
    "BENCH_KEEP_ALIVE": "1" if mc["keep_alive"] else "0",
    "BENCH_CAPTURE_PROMPTS": "0",
    "STUB_DIR": str(ME / "stub_io"),
    "MINDCRAFT_BIND_HOST": "127.0.0.1",
})
meta = {"settings_json": settings, "profile": str(ME / "agent_01_stub.json"), "self_prompt": mc["self_prompt"], "t_start": time.time(),
        "note": "stub model provider (src/models/stub.js in scratch copy); replies typed by Claude acting as the model; embeddings unavailable -> word-overlap example selection"}
log = open(LOGS / "mindcraft_console.log", "a")
p = subprocess.Popen(["node", "main.js"], cwd=ME / "mindcraft", env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
meta["pid"] = p.pid
(LOGS / "run_meta.json").write_text(json.dumps(meta, indent=2))
print(p.pid)
