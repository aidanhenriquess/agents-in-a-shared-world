#!/usr/bin/env python3
"""Run one chat-dynamics condition: stub model server + scripted human + N mindcraft agents on the test server.
usage: run_one.py LABEL ROUTING WAKE_INTERVAL_S [--secs 360] [--agents 8] [--echo full|none] [--narrate 0|1] [--stub KEY=VAL ...]
"""
import argparse, json, os, signal, subprocess, sys, time, resource
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE / 'code'
ap = argparse.ArgumentParser()
ap.add_argument('label'); ap.add_argument('routing'); ap.add_argument('wake_interval', type=float)
ap.add_argument('--secs', type=int, default=360)
ap.add_argument('--agents', type=int, default=8)
ap.add_argument('--echo', default='none')
ap.add_argument('--narrate', type=int, default=0)
ap.add_argument('--stub', nargs='*', default=[])
ap.add_argument('--human-interval', type=float, default=20)
ap.add_argument('--flush-each-call', type=int, default=1)
ap.add_argument('--code', default='code')
a = ap.parse_args()
CODE = HERE / a.code

run = HERE / 'runs' / a.label
run.mkdir(parents=True, exist_ok=True)
(run / 'mc').mkdir(exist_ok=True)
stub_env = dict(os.environ, STUB_PORT='18632', STUB_LOG=str(run / 'stub.jsonl'), AGENTS=str(a.agents), SEED='chat1')
for kv in a.stub:
    k, v = kv.split('=', 1); stub_env[k] = v
settings = {
    'minecraft_version': '1.21.11', 'host': '127.0.0.1', 'port': 25632, 'auth': 'offline',
    'mindserver_port': 8095, 'base_profile': 'assistant', 'load_memory': False, 'init_message': '',
    'only_chat_with': [], 'allow_insecure_coding': False, 'allow_vision': False, 'speak': False,
    'render_bot_view': False, 'auto_open_ui': False, 'log_all_prompts': False,
    'extended_commands': True, 'chat_routing': a.routing, 'chat_wake_min_interval_s': a.wake_interval,
    'show_command_syntax': a.echo, 'narrate_behavior': bool(a.narrate),
    'peer_flush_each_call': bool(a.flush_each_call),
}
if a.code != 'code':
    settings['chat_routing'] = a.routing  # proposed copy uses its own names: queue | mention | players
profiles = [str(HERE / 'profiles' / f'agent_{i:02d}.json') for i in range(1, a.agents + 1)]
meta = {'label': a.label, 'routing': a.routing, 'wake_interval': a.wake_interval, 'secs': a.secs, 'agents': a.agents,
        'echo': a.echo, 'narrate': a.narrate, 'stub': a.stub, 'human_interval': a.human_interval, 'settings': settings, 't0': time.time()}
mc_env = dict(os.environ, SETTINGS_JSON=json.dumps(settings), PROFILES=json.dumps(profiles), BENCH_LOG_DIR=str(run / 'mc'),
              BENCH_SELF_PROMPT='You are a player in this Minecraft world. Play the game.', BENCH_KEEP_ALIVE='1',
              BENCH_CONTEXT_TOKENS='16384', BENCH_CHARS_PER_TOKEN_FLOOR='3.0', MINDCRAFT_BIND_HOST='127.0.0.1')
hum_env = dict(os.environ, MC_PORT='25632', HUMAN='Steve', HUMAN_LOG=str(run / 'human.jsonl'), H_START_S='60',
               H_INTERVAL_S=str(a.human_interval), AGENTS=str(a.agents))
procs = []
def start(cmd, env, out, cwd):
    p = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=open(out, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    procs.append(p); return p
stub = start(['node', str(HERE / 'stub' / 'stub_server.mjs')], stub_env, run / 'stub_console.log', HERE)
time.sleep(1.0)
mind = start(['node', 'main.js'], mc_env, run / 'mindcraft_console.log', CODE)
time.sleep(3.0)
hum = start(['node', str(HERE / 'stub' / 'human.mjs')], hum_env, run / 'human_console.log', HERE)
meta['t_mind_start'] = time.time()
(run / 'meta.json').write_text(json.dumps(meta, indent=1))
print(f'[{a.label}] started; running {a.secs}s', flush=True)
try:
    end = time.time() + a.secs
    while time.time() < end:
        time.sleep(5)
        if mind.poll() is not None:
            print('mindcraft exited early', mind.returncode); break
finally:
    meta['t_end'] = time.time()
    # per-process CPU of all node processes in the mindcraft group (ps before kill)
    try:
        pg = os.getpgid(mind.pid)
        allp = subprocess.run(['ps', '-axo', 'pid=,pgid=,time=,rss=,command='], capture_output=True, text=True).stdout
        out = '\n'.join(l for l in allp.splitlines() if len(l.split()) > 1 and l.split()[1] in (str(pg), str(os.getpgid(stub.pid)), str(os.getpgid(hum.pid))))
    except Exception as e:
        out = str(e)
    (run / 'ps_end.txt').write_text(out)
    for p in (hum, mind, stub):
        try: os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        except Exception: pass
    time.sleep(4)
    for p in (hum, mind, stub):
        try: os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except Exception: pass
    (run / 'meta.json').write_text(json.dumps(meta, indent=1))
    print(f'[{a.label}] done', flush=True)
