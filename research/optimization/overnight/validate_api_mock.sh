#!/usr/bin/env bash
# End-to-end validation of the kit's Anthropic API path (Claude Haiku 5.5) WITHOUT the real API and WITHOUT LM Studio:
#   bash validate_api_mock.sh <paper_src_dir> [out_root] [scenarios]
# Uses a FAKE key (generated here, never a real one), mock/mock_anthropic.mjs on 127.0.0.1:18624 (fake Messages API),
# mock/mock_lmstudio.mjs on 18623 (embedding model + fake_lms), a real Paper 1.21.11 on 25623 and MindServer 8623
# (other ports than validate_mock.sh, so both can run at the same time). Scenarios (default: all, in this order):
#   main            the API plan: smoke trial, then haiku55 K10/K3 ON/OFF (ABBA) with quick windows, analysis; the fake
#                   API sends 429s (retry-after), 529s and one refusal
#   guard_boundary  tiny --max-usd: after the smoke trial the cost guard projects the 4 trials and skips them all
#   guard_mid       only B-haiku55-K10-on, started (tiny prior) under a cap the trial itself exceeds: stopped mid-trial
#   key_leak        the fake API echoes the key into one reply: the kit's scan must find it and stop loudly (exit 3)
#   no_lmstudio     no mock LM Studio at all: the smoke trial runs without the embedding model, recorded as N/A
#   rate_limits     the fake API reports a 60 RPM limit: after the smoke trial the K10 pair is skipped (> 150%), the K3
#                   pair runs with a loud warning
#   smoke_transient the fake API answers every request with 529 until the kit retries the smoke trial: the second
#                   attempt passes and the API steps go on
#   bad_key         a fake key with a control character: refused before anything starts, the key not printed
#   pair_1_7x, pair_1_8x   the per-pair cost guard with the real kit loop and simulated trials (mock/sim_pairs.py; no
#                   Paper, exact costs at 1.7x and 1.8x of the estimate)
#   cache_layout    haiku55 and haiku55_cache (claude.js params.prompt_layout state_after_history), one K3 ON trial each:
#                   the fake API accepts the per-call system message, reads the history from its cache (20-block
#                   lookback), the two get different condition_ids and comparison.md pairs them
#   no_embedding    haiku55_high_cache_noex and haiku55_high_cache_fixedex (api_models.json embedding: null,
#                   conversation_examples none / fixed), one K2 ON trial each, with the mock LM Studio running: it must
#                   get no request at all; mock/port_watch.py also records any connection to 127.0.0.1:1234; the fake
#                   API sees no examples for _noex and the same two for _fixedex
# Each scenario writes <out_root>/<scenario>/ and is checked by mock/check_api_mock.py (or sim_pairs.py).
# The haiku55 scenarios name --models haiku55: since 2026-11-27 --plan api defaults to haiku55_high_cache_noex.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
PY="$BENCH/.venv/bin/python"
PAPER_SRC="${1:?paper source dir with jar, libraries/, cache/, eula.txt (not the bench server/live)}"
ROOT="${2:-$HERE/runs/$(date +%Y%m%d-%H%M)_validate_API_MOCK}"
SCEN="${3:-main guard_boundary guard_mid key_leak no_lmstudio rate_limits smoke_transient bad_key pair_1_7x pair_1_8x cache_layout no_embedding}"
LMS_PORT=18623; API_PORT=18624; MC_PORT=25623; MS_PORT=8623
FAKE_KEY="sk-ant-FAKE-mock-$(openssl rand -hex 16)"
mkdir -p "$ROOT"
OVERALL=0
PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done; }
trap cleanup EXIT

run_scenario() {
  local name="$1"; shift
  local out="$ROOT/$name"; mkdir -p "$out"
  local lms_pid="" api_pid=""
  if [ "$name" != "no_lmstudio" ]; then
    node "$HERE/mock/mock_lmstudio.mjs" --port $LMS_PORT --events "$out/mock_lms_events.jsonl" > "$out/mock_lms_console.log" 2>&1 &
    lms_pid=$!; PIDS+=("$lms_pid")
  fi
  local leak=0; [ "$name" = "key_leak" ] && leak=3
  local extra=(); [ "$name" = "rate_limits" ] && extra=(--rpm-limit 60); [ "$name" = "smoke_transient" ] && extra=(--outage)
  MOCK_ANTHROPIC_EXPECT_KEY="$FAKE_KEY" node "$HERE/mock/mock_anthropic.mjs" --port $API_PORT --leak-key-at $leak \
    --refusal-at 12 --p429 0.03 --p529 0.01 ${extra[@]+"${extra[@]}"} --log "$out/mock_api_requests.jsonl" > "$out/mock_api_console.log" 2>&1 &
  api_pid=$!; PIDS+=("$api_pid")
  local watch_pid=""
  if [ "$name" = "no_embedding" ]; then  # every connection to LM Studio's port during the scenario (expected: none)
    "$PY" "$HERE/mock/port_watch.py" "$out/port1234_watch.txt" 1234 &
    watch_pid=$!; PIDS+=("$watch_pid")
  fi
  sleep 1
  if [ "$name" = "smoke_transient" ]; then  # end the outage once the kit has decided to retry the smoke trial
    ( until grep -q "runs once more after" "$out/kit_log.txt" 2>/dev/null; do sleep 1; done
      curl -s -X POST "http://127.0.0.1:$API_PORT/__mock/outage_off" > "$out/outage_off.json" ) &
    PIDS+=("$!")
  fi
  echo "=== scenario $name -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$FAKE_KEY" "$PY" "$HERE/overnight.py" --mock "http://127.0.0.1:$LMS_PORT/v1" \
    --mock-anthropic "http://127.0.0.1:$API_PORT" --out "$out" --mc-port $MC_PORT --mindserver-port $MS_PORT \
    --server-src "$PAPER_SRC" --allow-battery --cooldown-s 5 --warmup-min 0.5 --measure-min 1.5 \
    --smoke-warmup-s 20 --smoke-measure-s 40 "$@" > "$out/overnight_stdout.txt" 2>&1
  local rc=$?
  echo "overnight.py exit code: $rc" | tee "$out/exit_code.txt"
  curl -s "http://127.0.0.1:$API_PORT/__mock/stats" > "$out/mock_api_stats.json"
  [ -n "$lms_pid" ] && curl -s "http://127.0.0.1:$LMS_PORT/stats" > "$out/mock_lms_stats.json"
  kill "$api_pid" 2>/dev/null; [ -n "$lms_pid" ] && kill "$lms_pid" 2>/dev/null; [ -n "$watch_pid" ] && kill "$watch_pid" 2>/dev/null
  wait "$api_pid" 2>/dev/null; [ -n "$lms_pid" ] && wait "$lms_pid" 2>/dev/null
  local want=0; [ "$name" = "key_leak" ] && want=3; [ "$name" = "guard_boundary" ] && want=1; [ "$name" = "guard_mid" ] && want=1
  [ "$name" = "rate_limits" ] && want=1
  if [ "$rc" != "$want" ]; then echo "  FAIL exit code $rc, expected $want"; OVERALL=1; else echo "  ok   exit code $rc (expected)"; fi
  CHECK_FAKE_KEY="$FAKE_KEY" "$PY" "$HERE/mock/check_api_mock.py" "$name" "$out" "$out/mock_api_stats.json" \
    "$( [ -n "$lms_pid" ] && echo "$out/mock_lms_events.jsonl" )" | tee "$out/checks.txt"
  [ "${PIPESTATUS[0]}" = "0" ] || OVERALL=1
}

bad_key() {  # a key with a control character must be refused before anything starts, without printing it
  local out="$ROOT/bad_key"; mkdir -p "$out"
  local bad=$'sk-ant-FAKE-bad\x07'"$(openssl rand -hex 12)"
  echo "=== scenario bad_key -> $out ($(date +%T))"
  ANTHROPIC_API_KEY="$bad" "$PY" "$HERE/overnight.py" --plan api --mock "http://127.0.0.1:$LMS_PORT/v1" \
    --mock-anthropic "http://127.0.0.1:$API_PORT" --out "$out/night" > "$out/overnight_stdout.txt" 2>&1
  local rc=$?
  echo "overnight.py exit code: $rc" | tee "$out/exit_code.txt"
  local ok=1
  [ "$rc" = "2" ] && echo "  ok   exit code 2 (not started)" || { echo "  FAIL exit code $rc, expected 2"; ok=0; }
  grep -q "NOT STARTED" "$out/overnight_stdout.txt" && grep -q "control character" "$out/overnight_stdout.txt" \
    && echo "  ok   refused: $(grep -o 'contains a control character' "$out/overnight_stdout.txt")" || { echo "  FAIL no clear refusal"; ok=0; }
  grep -qF "$bad" "$out/overnight_stdout.txt" && { echo "  FAIL the key was printed"; ok=0; } || echo "  ok   the key is not in the output"
  [ ! -e "$out/night" ] && echo "  ok   nothing was created" || { echo "  FAIL $out/night exists"; ok=0; }
  [ $ok = 1 ] && echo "== bad_key: ALL OK" || { echo "== bad_key: FAILED"; OVERALL=1; }
}

sim_pairs() {  # $1 = 1.7x | 1.8x
  local out="$ROOT/pair_$1"; mkdir -p "$out"
  echo "=== scenario pair_$1 -> $out ($(date +%T))"
  "$PY" "$HERE/mock/sim_pairs.py" "$1" "$out/night" > "$out/sim_stdout.txt" 2>&1
  local rc=$?
  sed -n '/== simulation/,$p' "$out/sim_stdout.txt" | tee "$out/checks.txt"
  [ $rc = 0 ] || OVERALL=1
}

for s in $SCEN; do
  case "$s" in
    main)           run_scenario main --plan api --models haiku55 --max-usd 15 ;;
    guard_boundary) run_scenario guard_boundary --plan api --models haiku55 --max-usd 0.05 --cost-prior-usd-per-agent-hour 0.001 \
                      --smoke-warmup-s 30 --smoke-measure-s 100 ;;
    rate_limits)    run_scenario rate_limits --plan api --models haiku55 --max-usd 15 --smoke-warmup-s 30 --smoke-measure-s 60 ;;
    smoke_transient) run_scenario smoke_transient --plan api --models haiku55 --ks 3 --arms on --max-usd 15 --smoke-retry-wait-s 15 ;;
    bad_key)        bad_key ;;
    pair_1_7x)      sim_pairs 1.7x ;;
    pair_1_8x)      sim_pairs 1.8x ;;
    guard_mid)      run_scenario guard_mid --plan api --models haiku55 --only B-haiku55-K10-on --max-usd 0.03 --guard-every-s 20 \
                      --cost-prior-usd-per-agent-hour 0.001 ;;
    key_leak)       run_scenario key_leak --plan api --models haiku55 --only smoke-haiku55-K1-on ;;
    no_lmstudio)    run_scenario no_lmstudio --plan api --models haiku55 --only smoke-haiku55-K1-on ;;
    cache_layout)   run_scenario cache_layout --plan api --models haiku55,haiku55_cache --arms on --ks 3 --max-usd 15 ;;
    no_embedding)   run_scenario no_embedding --plan api --models haiku55_high_cache_noex,haiku55_high_cache_fixedex \
                      --arms on --ks 2 --max-usd 15 ;;
    *) echo "unknown scenario $s"; OVERALL=1 ;;
  esac
done
echo "=== validate_api_mock: $([ $OVERALL = 0 ] && echo 'ALL OK' || echo 'SOME CHECKS FAILED') ($ROOT)"
exit $OVERALL
