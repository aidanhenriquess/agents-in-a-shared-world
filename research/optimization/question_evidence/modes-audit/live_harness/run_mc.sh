#!/bin/zsh
# usage: run_mc.sh <logdir> <profiles json array> [extra settings json]
S=<SCRATCH>/opt/modes-audit
LOGDIR=$1; PROFILES=$2; EXTRA=${3:-'{}'}
mkdir -p $LOGDIR
SETTINGS=$(python3 -c "
import json,sys
cfg=json.load(open('<BENCH>/bench.config.json'))
s=dict(cfg['mindcraft']['settings_overrides'])
s.update({'port':25631,'host':'127.0.0.1','mindserver_port':46312,'extended_commands':True})
s.update(json.loads(sys.argv[1]))
print(json.dumps(s))" "$EXTRA")
echo "$SETTINGS" > $LOGDIR/settings.json
cd ${CODE_DIR:-$S/code}
SETTINGS_JSON="$SETTINGS" PROFILES="$PROFILES" BENCH_LOG_DIR=$LOGDIR BENCH_SELF_PROMPT="You are a player in this Minecraft world. Play the game." BENCH_KEEP_ALIVE=1 MINDCRAFT_BIND_HOST=127.0.0.1 exec node main.js > $LOGDIR/mindcraft_console.log 2>&1
