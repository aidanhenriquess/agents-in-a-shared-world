#!/usr/bin/env python3
"""review-chat live check: Paper server (port 25671) + stub model server (18671) + 2 mindcraft agents from the REPO
(MindServer 8096, extended_commands on, bench settings) + scripted player Steve. Stops everything at the end.
usage: run_live.py RUN_LABEL [off]  ('off': extended_commands false, player_off.mjs)"""
import json, os, signal, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path('<BENCH>/mindcraft-ce')
JAVA = '/opt/homebrew/opt/openjdk@21/bin/java'
label = sys.argv[1] if len(sys.argv) > 1 else 'run1'
FLAG_OFF = len(sys.argv) > 2 and sys.argv[2] == 'off'
run = HERE / 'runs' / label
(run / 'bench').mkdir(parents=True, exist_ok=True)
(run / 'cwd').mkdir(exist_ok=True)
srv = HERE / 'server'
console_in = srv / 'console_in.txt'
console_in.write_text('')
server_log = srv / 'server_out.log'
if server_log.exists():
    server_log.rename(srv / f'server_out_{int(time.time())}.log')

procs = {}
def start(name, cmd, cwd, env=None, out=None, shell=False):
    f = open(out or (run / f'{name}.log'), 'a')
    p = subprocess.Popen(cmd, cwd=cwd, env=env or os.environ.copy(), stdout=f, stderr=subprocess.STDOUT,
                         start_new_session=True, shell=shell)
    procs[name] = p
    return p

def kill_group(p, sig):
    try: os.killpg(os.getpgid(p.pid), sig)
    except Exception: pass

try:
    start('server', f'tail -n 0 -f console_in.txt | {JAVA} -Xms1G -Xmx2G -Djava.awt.headless=true -jar paper-1.21.11-132.jar nogui',
          srv, out=server_log, shell=True)
    t0 = time.time()
    while time.time() - t0 < 300:
        if server_log.exists() and 'Done (' in server_log.read_text(errors='ignore'): break
        time.sleep(1)
    else:
        raise SystemExit('server did not start')
    print('server up', round(time.time() - t0), 's', flush=True)

    stub_env = dict(os.environ, STUB_PORT='18671', STUB_LOG=str(run / 'stub.jsonl'), STUB_LATENCY_MS='1000', STUB_DEFAULT='!stay(5)')
    start('stub', ['node', str(HERE / 'stub.mjs')], HERE, stub_env)
    time.sleep(1)

    settings = {
        'minecraft_version': '1.21.11', 'host': '127.0.0.1', 'port': 25671, 'auth': 'offline', 'mindserver_port': 8096,
        'base_profile': 'assistant', 'load_memory': False, 'init_message': '', 'only_chat_with': [],
        'allow_insecure_coding': False, 'allow_vision': False, 'speak': False, 'render_bot_view': False,
        'auto_open_ui': False, 'log_all_prompts': False, 'extended_commands': not FLAG_OFF, 'craft_fix': not FLAG_OFF,
    }
    profiles = [str(HERE / 'profiles' / 'agent_01.json'), str(HERE / 'profiles' / 'agent_02.json')]
    mc_env = dict(os.environ, SETTINGS_JSON=json.dumps(settings), PROFILES=json.dumps(profiles), BENCH_LOG_DIR=str(run / 'bench'),
                  BENCH_SELF_PROMPT='You are a player in this Minecraft world. Play the game.', BENCH_KEEP_ALIVE='1',
                  BENCH_CONTEXT_TOKENS='16384', BENCH_CHARS_PER_TOKEN_FLOOR='3.0', MINDCRAFT_BIND_HOST='127.0.0.1',
                  MINDCRAFT_CONTROL_TOKEN='review-chat-live-token')
    start('mindcraft', ['node', str(REPO / 'main.js')], run / 'cwd', mc_env)
    time.sleep(3)
    pl_env = dict(os.environ, MC_PORT='25671', STUB_URL='http://127.0.0.1:18671', MIND_URL='http://127.0.0.1:8096',
                  CONTROL_TOKEN='review-chat-live-token', PLAYER_LOG=str(run / 'player.jsonl'), SERVER_CONSOLE=str(console_in),
                  REPO=str(REPO))
    player = start('player', ['node', str(HERE / ('player_off.mjs' if FLAG_OFF else 'player.mjs'))], HERE, pl_env)
    t1 = time.time()
    while time.time() - t1 < 600 and player.poll() is None:
        time.sleep(2)
        if procs['mindcraft'].poll() is not None:
            print('mindcraft exited early', procs['mindcraft'].returncode, flush=True); break
    print('player done', player.poll(), round(time.time() - t1), 's', flush=True)
    import shutil; shutil.copy(server_log, run / 'server_out.log')
finally:
    for name in ('player', 'mindcraft', 'stub'):
        if name in procs: kill_group(procs[name], signal.SIGTERM)
    time.sleep(3)
    for name in ('player', 'mindcraft', 'stub'):
        if name in procs: kill_group(procs[name], signal.SIGKILL)
    if 'server' in procs:
        with open(console_in, 'a') as f: f.write('stop\n')
        t2 = time.time()
        while time.time() - t2 < 90:
            if 'All dimensions are saved' in server_log.read_text(errors='ignore') or procs['server'].poll() is not None: break
            time.sleep(1)
        time.sleep(3)
        kill_group(procs['server'], signal.SIGTERM)
        time.sleep(2)
        kill_group(procs['server'], signal.SIGKILL)
    print('stopped all', flush=True)
