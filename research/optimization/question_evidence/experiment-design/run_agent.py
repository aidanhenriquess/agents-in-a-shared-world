# Starts a probe listener (port 18653, deliberately NOT in the agent's allowed ports), runs Mindcraft (this scratch
# copy) with one stub-model agent under code_sandbox, for at most LIMIT seconds, then stops it (SIGINT to the group).
import json, os, signal, socket, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); CODE = os.path.abspath(os.path.join(HERE, '..', '..'))
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 120
hits = []
def listener():
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', 18653)); s.listen(5); s.settimeout(1)
    t_end = time.time() + LIMIT + 5
    while time.time() < t_end:
        try: c, a = s.accept(); hits.append(time.time()); c.close()
        except socket.timeout: pass
    s.close()
threading.Thread(target=listener, daemon=True).start()
logdir = os.path.join(HERE, sys.argv[2] if len(sys.argv) > 2 else 'logs'); os.makedirs(logdir, exist_ok=True)
settings = {"minecraft_version": "1.21.11", "host": "127.0.0.1", "port": 25651, "auth": "offline", "mindserver_port": 18651,
            "base_profile": "assistant", "load_memory": False, "init_message": "", "allow_insecure_coding": True,
            "code_timeout_mins": 0.5, "auto_open_ui": False, "speak": False, "render_bot_view": False, "blocked_actions": [],
            "code_sandbox": {"enabled": True, "heartbeat_timeout_s": 8, "max_old_space_mb": 768}}
env = dict(os.environ, SETTINGS_JSON=json.dumps(settings), PROFILES=json.dumps([os.path.join(HERE, 'stub_profile.json')]),
           BENCH_LOG_DIR=logdir, BENCH_SELF_PROMPT="You are a player in this Minecraft world. Play the game.",
           BENCH_KEEP_ALIVE="1", MINDCRAFT_BIND_HOST="127.0.0.1", STUB_PROBE_PORT="18653")
out = open(os.path.join(logdir, 'console.log'), 'w')
p = subprocess.Popen(['node', 'main.js'], cwd=CODE, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
t0 = time.time(); done = False
while time.time() - t0 < LIMIT and p.poll() is None:
    time.sleep(2)
    try:
        txt = open(os.path.join(logdir, 'sbx_agent.jsonl')).read()
        if '"watchdog_kill"' in open(os.path.join(logdir, 'mindcraft_main.jsonl')).read() and txt.count('"agent_start"') >= 2 and '"!stats"' in txt:
            done = True; break
    except FileNotFoundError: pass
try: os.killpg(p.pid, signal.SIGINT)
except ProcessLookupError: pass
try: p.wait(timeout=20)
except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait()
print(f"ran {time.time()-t0:.0f} s; completed sequence: {done}; probe listener accepted {len(hits)} connections")
