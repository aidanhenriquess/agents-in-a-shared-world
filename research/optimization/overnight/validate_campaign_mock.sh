#!/usr/bin/env bash
# End-to-end validation of the kit's campaign mode (--plan campaign) with real Paper, real Mindcraft agents, the McRec
# recorder and the FAKE Anthropic API (mock/mock_anthropic.mjs --script social); no real API call, no LM Studio:
#   bash validate_campaign_mock.sh [paper_src] [out_root] [scenarios]
# paper_src: where the kit copies the Paper files from (default BENCH/server/live, read only).
# Ports: Paper 25633, MindServer 8633, fake API 18634 (other ports than the other validations). The world pool
# "campval" (3 worlds, BENCH/server/world_pool/campval/, git-ignored) is made first if it does not exist.
# Every Paper run takes BENCH/.paper_lock (mkdir; waits while another run holds it) only while Paper runs.
# Scenarios (default: all, in this order):
#   main      2 pool worlds x 2 conditions, K=2, N=15, the recorder on, --gzip-logs keep; the kit is SIGKILLed during
#             the 4th cell and resumed with --resume (the cell runs again from a fresh pool copy); checks seeds, setup,
#             spawn ring, ledger order, key scans before gzip, no command text in public chat, recorder files
#   budget    the same campaign with max_usd_total 0.02: the smoke cell runs (its in-cell guard keeps a margin of
#             20 decisions per agent), every block after it is skipped (each needs about $0.034 at the prior)
#   key_leak  the fake API echoes the key into one reply of the smoke cell: the key scan stops the campaign (exit 3)
#             before any gzip
#   cycle     cycle mode (STUDY_DESIGN.md): K=2 agents with names drawn from common/names.json, lengths_cycle
#             [0.03, 0.05] in-game days, max_worlds 2. World 1 runs 0.03 days; during world 2 one agent process is
#             killed (kill -9): the world must halt as an error, be excluded (kept, marked) and the campaign must stop
#             (exit 5, "CAMPAIGN HALTED"). The resume gives world 2's 0.05-day slot to the next pool world, which
#             finishes; the campaign then ends (max_worlds, exit 0)
#   parallel  (2026-11-28) cycle mode with "parallel": {"worlds": 2}: K=2, lengths_cycle [0.1, 0.15] days, max_worlds
#             2, the observer from an observers file. Two worlds run at once (runner slots 1 and 2: Paper 25633/25634,
#             MindServer 8633/8634, each its own Paper copy and tree copy); once both have decisions one agent
#             process of the slot-1 world is killed: that world is excluded (agent_exit), the other is stopped at once
#             and excluded as stopped_by_halt, the campaign halts (exit 5). The resume runs the two freed cycle slots
#             on the next two pool worlds at once and ends with max_worlds (exit 0). Records without the home folder.
#   code      (2026-11-28 night, QUESTIONS.md Q76) cycle mode, one 0.25-day world (0.15 before saved code), K=2, code
#             writing on with the OS sandbox (allow_insecure_coding, os_sandbox), the fake API's --script code: each agent
#             writes a loop that never waits (the loop guard must stop it after about 2 s; the retry runs), collects logs,
#             saves that code, runs it again without a coding request, calls it from new code, saves that, runs it
#             (saved code calling saved code) and deletes it (2026-11-28, Q78 saved code), tries ~/.env,
#             connects to an outside host (192.0.2.1:443) and to the fake API's own port (bypassing the relay): both
#             refused by the sandbox (EPERM), logged as sandbox_denied, notified, and the world still ends ok. While it
#             runs, this script sends the live relay a request without a token and one with a made-up token (both must
#             be refused, 401 relay_refused). Every scenario (all of them since 2026-11-28 night) runs its API traffic
#             through the kit's API relay (api_relay.py): the agents never get the fake key.
#   capacity  (2026-11-28) --plan capacity --ramp-max 2 --ramp-days 0.05 on a K=2 campaign: W=1 (one world), then
#             W=2 (two at once); the cost estimate first, the per-step metrics, capacity_summary.md. This machine is
#             under memory pressure, so the ramp runs with --ramp-rules '{"pressure_levels": [4], "tps_min": 15,
#             "dpah_drop": 0.9}' (the mock's short days and fake latency are no capacity measurement); the checker
#             prints what the default rules would say.
#   dayclock  (2026-11-29) cycle mode with world_setup.day_length_factor 2: one 0.03-day world, K=2 (not in the default
#             list; run it with scenarios "dayclock"). The recorder runs the slower day clock (advance_time off, one
#             day-time tick per 2 server ticks): the world must end ok on game_days_reached after about twice the
#             vanilla wall time, with game ticks / day ticks about 2, max wall 4 x 0.03 x 40 min, the factor in
#             setup_applied, run_meta (stop, world_setup, conditions.world) and the ledger, and no detector tripped.
#   wait      (2026-11-29, mindcraft-ce !waitForMessage; DECISIONS.md "Done 2026-11-29: messages and waiting") cycle mode,
#             one 0.1-day world, K=2, the fake API's --script wait (not in the default list; run it with scenarios
#             "wait"): one agent waits (!waitForMessage(120)), the other whispers to it after two queries and waits
#             (!waitForMessage(60)); the whisper must end the first wait early and reach the next request in the
#             "Messages since your last turn:" block, the public reply must end the second wait, and a later
#             !waitForMessage(3) with nobody writing must time out (checks: mock/check_wait_mock.py).
# Each scenario writes <out_root>/<scenario>/ and is checked by mock/check_campaign_mock.py.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
PY="$BENCH/.venv/bin/python"
PAPER_SRC="${1:-$BENCH/server/live}"
ROOT="${2:-$HERE/runs/$(date +%Y%m%d-%H%M)_validate_CAMPAIGN_MOCK}"
SCEN="${3:-main budget key_leak cycle parallel capacity code}"
API_PORT=18634; MC_PORT=25633; MS_PORT=8633; LMS_URL="http://127.0.0.1:18633/v1"
POOL=campval
OWNER=campaign-mock-validate
FAKE_KEY="sk-ant-FAKE-camp-$(openssl rand -hex 16)"
mkdir -p "$ROOT"
OVERALL=0
PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done; }
trap cleanup EXIT

if [ ! -f "$BENCH/server/world_pool/$POOL/index.json" ] || \
   [ "$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1])).get('passed',0))" "$BENCH/server/world_pool/$POOL/index.json")" -lt 4 ]; then
  echo "=== making world pool $POOL (4 worlds, recorder tools mode) ($(date +%T))"
  "$PY" "$BENCH/setup/make_world_pool.py" --pool-id $POOL --n 4 --max-tries 14 --port $MC_PORT \
    --lock-owner $OWNER | tee "$ROOT/make_world_pool.txt" || { echo "pool generation failed"; exit 1; }
fi

campaign_file() {  # $1 = out file, $2 = max_usd_total
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "mockval", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "worlds": {"from_pool": 2}, "smoke_world": "w0001",
 "smoke": {"k": 1, "decisions_per_agent": 5, "max_wall_min": 10},
 "stop": {"decisions_per_agent": 15, "count": "non_empty", "when": "all", "max_wall_min": 15},
 "base_arm": "on", "base_settings": {"chat_ingame": false},
 "world_setup": {"difficulty": "easy", "time_of_day": 1000, "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}},
                {"name": "alt", "settings": {"max_messages": 20},
                 "world_setup": {"difficulty": "peaceful", "spawn": {"radius": 8, "angle0_deg": 90}}}],
 "order": {"scheme": "world_blocks", "rotate": true},
 "budget": {"max_usd_total": $2, "usd_per_decision_prior": 0.00056},
 "recorder": {"observers": ["CampWatcher"], "spy_whispers": true},
 "flashback": {"enabled": true, "segment_min": 15},
 "disk": {"min_free_gb": 2}}
EOF
}

cycle_campaign_file() {  # $1 = out file
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "cyclemock", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "smoke_world": null,
 "lengths_cycle": [0.03, 0.05], "until_budget": false, "max_worlds": 2,
 "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 4},
 "base_arm": "on", "base_settings": {"chat_ingame": false},
 "world_setup": {"difficulty": "easy", "time_of_day": 1000, "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "budget": {"max_usd_total": 5, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
 "names": {"file": "common/names.json"},
 "halt": {"notify": true},
 "recorder": {"observers": ["CampWatcher"], "spy_whispers": true},
 "flashback": {"enabled": true, "segment_min": 15},
 "disk": {"min_free_gb": 2}}
EOF
}

dayclock_campaign_file() {  # $1 = out file
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "dayclockmock", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "smoke_world": null,
 "lengths_cycle": [0.03], "until_budget": false, "max_worlds": 1,
 "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 4},
 "base_arm": "on", "base_settings": {"chat_ingame": false},
 "world_setup": {"difficulty": "easy", "time_of_day": 1000, "day_length_factor": 2,
                 "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "budget": {"max_usd_total": 5, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
 "names": {"file": "common/names.json"},
 "halt": {"notify": false},
 "recorder": {"observers": ["CampWatcher"], "spy_whispers": true},
 "flashback": {"enabled": false},
 "disk": {"min_free_gb": 2}}
EOF
}

wait_campaign_file() {  # $1 = out file
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "waitmock", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "smoke_world": null,
 "lengths_cycle": [0.1], "until_budget": false, "max_worlds": 1,
 "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 4},
 "base_arm": "on", "base_settings": {"chat_ingame": false},
 "world_setup": {"difficulty": "peaceful", "time_of_day": 1000, "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "budget": {"max_usd_total": 5, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
 "names": {"file": "common/names.json"},
 "halt": {"notify": false},
 "recorder": {"observers": ["CampWatcher"], "spy_whispers": true},
 "flashback": {"enabled": false},
 "disk": {"min_free_gb": 2}}
EOF
}

parallel_campaign_file() {  # $1 = out file, $2 = observers file (relative to BENCH)
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "parmock", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "smoke_world": null,
 "lengths_cycle": [0.1, 0.15], "until_budget": false, "max_worlds": 2,
 "parallel": {"worlds": 2},
 "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 4},
 "base_arm": "on", "base_settings": {"chat_ingame": false, "summary_chunk_size": 10, "max_messages": 20},
 "world_setup": {"difficulty": "easy", "time_of_day": 1000, "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "budget": {"max_usd_total": 5, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
 "names": {"file": "common/names.json"},
 "halt": {"notify": true},
 "recorder": {"observers_file": "$2", "spy_whispers": true},
 "flashback": {"enabled": true, "segment_min": 15},
 "disk": {"min_free_gb": 2}}
EOF
}

code_campaign_file() {  # $1 = out file
  cat > "$1" <<EOF
{"schema": "mcrec-campaign/1", "campaign_id": "codemock", "model": "haiku55_high_cache_noex", "k": 2,
 "pool": "$POOL", "smoke_world": null,
 "lengths_cycle": [0.25], "until_budget": false, "max_worlds": 1,
 "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 4},
 "base_arm": "on", "base_settings": {"chat_ingame": false, "allow_insecure_coding": true, "code_attempts": 2,
                                     "code_timeout_mins": 2, "coding_examples": "none", "os_sandbox": true},
 "world_setup": {"difficulty": "easy", "time_of_day": 1000, "border": {"size": 256, "center": "spawn"},
                 "gamerules": {"keep_inventory": false, "players_sleeping_percentage": 100},
                 "spawn": {"layout": "ring", "radius": 12, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "budget": {"max_usd_total": 5, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
 "names": {"file": "common/names.json"},
 "halt": {"notify": true},
 "recorder": {"observers": ["CampWatcher"], "spy_whispers": true},
 "flashback": {"enabled": false},
 "disk": {"min_free_gb": 2}}
EOF
}

start_api() {  # $1 = out dir, rest = extra mock args
  local out="$1"; shift
  MOCK_ANTHROPIC_EXPECT_KEY="$FAKE_KEY" node "$HERE/mock/mock_anthropic.mjs" --port $API_PORT --script social \
    --refusal-at 0 --p429 0.02 --p529 0.0 "$@" --log "$out/mock_api_requests.jsonl" > "$out/mock_api_console.log" 2>&1 &
  API_PID=$!; PIDS+=("$API_PID")
  sleep 1
}

KIT_ARGS=(--plan campaign --mock "$LMS_URL" --mock-anthropic "http://127.0.0.1:$API_PORT" --mc-port $MC_PORT
          --mindserver-port $MS_PORT --server-src "$PAPER_SRC" --allow-battery --paper-lock "$BENCH/.paper_lock"
          --lock-owner $OWNER --guard-every-s 20)
# MOCK_TREE=<a frozen Mindcraft tree>: validate the kit against that tree instead of freezing mindcraft-ce now (for
# when other builders are mid-edit in mindcraft-ce)
if [ -n "${MOCK_TREE:-}" ]; then KIT_ARGS+=(--tree "$MOCK_TREE"); fi
kit() {  # $1 = out dir (unused here), rest = kit args; runs in the foreground
  shift
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" "${KIT_ARGS[@]}" "$@"
}

finish() {  # $1 = scenario, $2 = out, $3 = exit code
  curl -s "http://127.0.0.1:$API_PORT/__mock/stats" > "$2/mock_api_stats.json"
  kill "$API_PID" 2>/dev/null; wait "$API_PID" 2>/dev/null
  echo "overnight.py exit code: $3" | tee "$2/exit_code.txt"
  CHECK_FAKE_KEY="$FAKE_KEY" "$PY" "$HERE/mock/check_campaign_mock.py" "$1" "$2" "$2/campaign.json" \
    "$2/mock_api_stats.json" "$3" | tee "$2/checks.txt"
  [ "${PIPESTATUS[0]}" = "0" ] || OVERALL=1
}

scenario_main() {
  local out="$ROOT/main"; mkdir -p "$out"
  campaign_file "$out/campaign.json" 5
  start_api "$out"
  echo "=== scenario main -> $out ($(date +%T))"
  # a plain command in the background, so $! is the kit's own Python process (not a subshell)
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" "${KIT_ARGS[@]}" --campaign "$out/campaign.json" \
    --out "$out" --gzip-logs keep > "$out/overnight_stdout.txt" 2>&1 &
  local kpid=$!
  # kill the kit (SIGKILL: no clean-up of its own) once the 4th cell has started and made a few decisions
  local killed=0
  while kill -0 $kpid 2>/dev/null; do
    sleep 3
    local n4; n4=$(grep -c '"event":"start"' "$out/campaign_ledger.jsonl" 2>/dev/null || echo 0)
    if [ "$n4" -ge 4 ]; then
      local cell; cell=$("$PY" -c "import json,sys; L=[json.loads(l) for l in open(sys.argv[1]) if l.endswith('\n')]; print([r for r in L if r['event']=='start'][3]['cell'])" "$out/campaign_ledger.jsonl")
      local nd; nd=$(cat "$out/worlds/$cell/mindcraft/"agent_*.jsonl 2>/dev/null | grep -c '"event":"decision"' || true)
      if [ "${nd:-0}" -ge 3 ]; then
        echo "  SIGKILL the kit (pid $kpid: $(ps -o command= -p $kpid | cut -c1-80)) during $cell ($nd decisions so far) ($(date +%T))" | tee "$out/killed.txt"
        kill -9 $kpid; killed=1; break
      fi
    fi
  done
  wait $kpid 2>/dev/null
  [ $killed = 1 ] || echo "  FAIL the kit ended before it could be killed" | tee -a "$out/killed.txt"
  sleep 5
  if pgrep -f "overnight.py.*$out" > /dev/null; then echo "  FAIL a kit process of $out survived the SIGKILL" | tee -a "$out/killed.txt"; killed=0; fi
  pgrep -fl "bench_wrappers.py.*$out" | cut -c1-120 | sed 's/^/  orphaned cell process (the resume must stop it): /' | tee -a "$out/killed.txt"
  echo "  resume ($(date +%T))"
  kit "$out" --resume "$out" --gzip-logs keep > "$out/overnight_stdout_resume.txt" 2>&1
  local rc=$?
  cat "$out/overnight_stdout_resume.txt" >> "$out/overnight_stdout.txt"
  finish main "$out" $rc
  [ $killed = 1 ] || OVERALL=1
}

scenario_budget() {
  local out="$ROOT/budget"; mkdir -p "$out"
  campaign_file "$out/campaign.json" 0.02
  start_api "$out"
  echo "=== scenario budget -> $out ($(date +%T))"
  kit "$out" --campaign "$out/campaign.json" --out "$out" > "$out/overnight_stdout.txt" 2>&1
  finish budget "$out" $?
}

scenario_key_leak() {
  local out="$ROOT/key_leak"; mkdir -p "$out"
  campaign_file "$out/campaign.json" 5
  start_api "$out" --leak-key-at 3
  echo "=== scenario key_leak -> $out ($(date +%T))"
  kit "$out" --campaign "$out/campaign.json" --out "$out" --gzip-logs keep > "$out/overnight_stdout.txt" 2>&1
  finish key_leak "$out" $?
}

scenario_cycle() {
  local out="$ROOT/cycle"; mkdir -p "$out"
  cycle_campaign_file "$out/campaign.json"
  start_api "$out"
  echo "=== scenario cycle -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" "${KIT_ARGS[@]}" --campaign "$out/campaign.json" \
    --out "$out" > "$out/overnight_stdout.txt" 2>&1 &
  local kpid=$!
  # kill -9 one agent process (node .../tree/src/process/init_agent.js <name>) once the 2nd world has decisions
  local killed=0
  while kill -0 $kpid 2>/dev/null; do
    sleep 2
    [ $killed = 1 ] && continue
    local n; n=$(grep -c '"event":"start"' "$out/campaign_ledger.jsonl" 2>/dev/null || echo 0)
    if [ "${n:-0}" -ge 2 ]; then
      local cell; cell=$("$PY" -c "import json,sys; L=[json.loads(l) for l in open(sys.argv[1]) if l.endswith('\n')]; print([r for r in L if r.get('event')=='start'][1]['cell'])" "$out/campaign_ledger.jsonl")
      local nd; nd=$(cat "$out/worlds/$cell/mindcraft/"*.jsonl 2>/dev/null | grep -c '"event":"decision"' || true)
      if [ "${nd:-0}" -ge 2 ]; then
        local apid; apid=$(pgrep -f "$out/tree/src/process/init_agent.js" | head -1)
        if [ -n "$apid" ]; then
          echo "  kill -9 agent process $apid ($(ps -o command= -p "$apid" | sed 's|.*/init_agent.js|init_agent.js|' | cut -c1-80)) in $cell ($nd decisions so far) ($(date +%T))" | tee "$out/killed.txt"
          kill -9 "$apid"; killed=1
        fi
      fi
    fi
  done
  wait $kpid 2>/dev/null; local rc1=$?
  echo "$rc1" > "$out/exit_code_first.txt"
  [ $killed = 1 ] || echo "  FAIL no agent process was killed" | tee -a "$out/killed.txt"
  echo "  first session exit $rc1; resume ($(date +%T))"
  kit "$out" --resume "$out" > "$out/overnight_stdout_resume.txt" 2>&1
  local rc=$?
  finish cycle "$out" $rc
}

scenario_parallel() {
  local out="$ROOT/parallel"; mkdir -p "$out"
  echo '{"observers": ["CampWatcher"]}' > "$out/observers.json"
  local rel; rel=$("$PY" -c "import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$out/observers.json" "$BENCH")
  parallel_campaign_file "$out/campaign.json" "$rel"
  start_api "$out"
  echo "=== scenario parallel -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" "${KIT_ARGS[@]}" --campaign "$out/campaign.json" \
    --out "$out" > "$out/overnight_stdout.txt" 2>&1 &
  local kpid=$!
  # kill -9 one agent process of the slot-1 world (node <out>/tree/src/process/init_agent.js; slot 2 runs from
  # <out>/slots/s2/tree) once both worlds have decisions
  local killed=0
  while kill -0 $kpid 2>/dev/null; do
    sleep 2
    [ $killed = 1 ] && continue
    local n; n=$(grep -c '"event":"start"' "$out/campaign_ledger.jsonl" 2>/dev/null || echo 0)
    if [ "${n:-0}" -ge 2 ]; then
      local cells; cells=$("$PY" -c "import json,sys; L=[json.loads(l) for l in open(sys.argv[1]) if l.endswith('\n')]; print(' '.join(r['cell'] for r in L if r.get('event')=='start'))" "$out/campaign_ledger.jsonl")
      local ok=1 c1=""
      for c in $cells; do
        local nd; nd=$(cat "$out/worlds/$c/mindcraft/"*.jsonl 2>/dev/null | grep -c '"event":"decision"' || true)
        [ "${nd:-0}" -ge 2 ] || ok=0
      done
      c1=$("$PY" -c "import json,sys; L=[json.loads(l) for l in open(sys.argv[1]) if l.endswith('\n')]; print([r['cell'] for r in L if r.get('event')=='start' and r.get('runner_slot')==1][0])" "$out/campaign_ledger.jsonl")
      if [ $ok = 1 ]; then
        local apid; apid=$(pgrep -f "$out/tree/src/process/init_agent.js" | head -1)
        if [ -n "$apid" ]; then
          echo "  kill -9 agent process $apid ($(ps -o command= -p "$apid" | sed 's|.*/init_agent.js|init_agent.js|' | cut -c1-80)) in $c1 (runner slot 1; worlds running: $cells) ($(date +%T))" | tee "$out/killed.txt"
          kill -9 "$apid"; killed=1
        fi
      fi
    fi
  done
  wait $kpid 2>/dev/null; local rc1=$?
  echo "$rc1" > "$out/exit_code_first.txt"
  [ $killed = 1 ] || echo "  FAIL no agent process was killed" | tee -a "$out/killed.txt"
  echo "  first session exit $rc1; resume ($(date +%T))"
  kit "$out" --resume "$out" > "$out/overnight_stdout_resume.txt" 2>&1
  local rc=$?
  finish parallel "$out" $rc
}

scenario_capacity() {
  local out="$ROOT/capacity"; mkdir -p "$out"
  echo '{"observers": ["CampWatcher"]}' > "$out/observers.json"
  local rel; rel=$("$PY" -c "import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$out/observers.json" "$BENCH")
  parallel_campaign_file "$out/campaign.json" "$rel"
  start_api "$out" --p429 0
  echo "=== scenario capacity -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" --plan capacity --mock "$LMS_URL" \
    --mock-anthropic "http://127.0.0.1:$API_PORT" --mc-port $MC_PORT --mindserver-port $MS_PORT --server-src "$PAPER_SRC" \
    --allow-battery --paper-lock "$BENCH/.paper_lock" --lock-owner $OWNER --guard-every-s 20 \
    --campaign "$out/campaign.json" --out "$out" --ramp-max 2 --ramp-days 0.05 ${MOCK_TREE:+--tree "$MOCK_TREE"} \
    --ramp-rules '{"pressure_levels": [4], "tps_min": 15, "dpah_drop": 0.9}' > "$out/overnight_stdout.txt" 2>&1
  finish capacity "$out" $?
}

scenario_dayclock() {
  local out="$ROOT/dayclock"; mkdir -p "$out"
  dayclock_campaign_file "$out/campaign.json"
  start_api "$out"
  echo "=== scenario dayclock -> $out ($(date +%T))"
  kit "$out" --campaign "$out/campaign.json" --out "$out" > "$out/overnight_stdout.txt" 2>&1
  finish dayclock "$out" $?
}

scenario_wait() {
  local out="$ROOT/wait"; mkdir -p "$out"
  wait_campaign_file "$out/campaign.json"
  # --script wait replaces social (the later --script wins); no 429s, so the timing of the two agents stays as scripted
  start_api "$out" --script wait --p429 0
  echo "=== scenario wait -> $out ($(date +%T))"
  kit "$out" --campaign "$out/campaign.json" --out "$out" > "$out/overnight_stdout.txt" 2>&1
  finish wait "$out" $?
}

scenario_code() {
  local out="$ROOT/code"; mkdir -p "$out"
  code_campaign_file "$out/campaign.json"
  # --script code replaces social (the later --script wins); the probe port is the fake API's own port
  start_api "$out" --script code --probe-port $API_PORT --outside-host 192.0.2.1:443
  echo "=== scenario code -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" "${KIT_ARGS[@]}" --campaign "$out/campaign.json" \
    --out "$out" > "$out/overnight_stdout.txt" 2>&1 &
  local kpid=$!
  # once the world's relay is up: two requests from outside the agents (no token, a made-up token), both refused
  local probed=0
  while kill -0 $kpid 2>/dev/null; do
    sleep 3
    [ $probed = 1 ] && continue
    local rl; rl=$(ls "$out"/worlds/*/relay.jsonl 2>/dev/null | head -1)
    [ -n "$rl" ] || continue
    local nd; nd=$(cat "$(dirname "$rl")/mindcraft/"*.jsonl 2>/dev/null | grep -c '"event":"decision"' || true)
    [ "${nd:-0}" -ge 2 ] || continue
    local rport; rport=$("$PY" -c "import json,sys; print(next(json.loads(l)['port'] for l in open(sys.argv[1]) if '\"relay_start\"' in l))" "$rl")
    local body='{"model":"claude-haiku-5-5","max_tokens":16,"messages":[{"role":"user","content":"probe"}]}'
    local c1 c2
    c1=$(curl -s -o "$out/relay_probe_1.json" -w '%{http_code}' -X POST "http://127.0.0.1:$rport/v1/messages" \
         -H 'content-type: application/json' -H 'anthropic-version: 2023-06-01' --data "$body")
    c2=$(curl -s -o "$out/relay_probe_2.json" -w '%{http_code}' -X POST "http://127.0.0.1:$rport/v1/messages" \
         -H 'content-type: application/json' -H 'anthropic-version: 2023-06-01' \
         -H "x-api-key: sk-ant-relay-$(openssl rand -hex 20)" --data "$body")
    echo "relay port $rport: no token -> $c1, made-up token -> $c2" | tee "$out/relay_probe.txt"
    probed=1
  done
  wait $kpid 2>/dev/null; local rc=$?
  [ $probed = 1 ] || echo "  FAIL the relay was never probed" | tee -a "$out/relay_probe.txt"
  finish code "$out" $rc
}

for s in $SCEN; do
  case "$s" in
    main) scenario_main ;;
    budget) scenario_budget ;;
    key_leak) scenario_key_leak ;;
    cycle) scenario_cycle ;;
    parallel) scenario_parallel ;;
    capacity) scenario_capacity ;;
    code) scenario_code ;;
    dayclock) scenario_dayclock ;;
    wait) scenario_wait ;;
    *) echo "unknown scenario $s"; OVERALL=1 ;;
  esac
done
echo "=== validate_campaign_mock: $([ $OVERALL = 0 ] && echo 'ALL OK' || echo 'SOME CHECKS FAILED') ($ROOT)"
exit $OVERALL
