#!/bin/zsh
# 8 bots crafting at the same time with the fix on (flag on), 2 rounds of the 14 trials each.
cd "$(dirname "$0")"
for i in 0 1 2 3 4 5 6 7; do
  EXT=1 BOTNAME=Stress$i AREA_X=$((i * 40)) OUT=../out/stress8_bot$i.json node repro2.mjs command 2 > ../out/stress8_bot$i.log 2>&1 &
  sleep 3
done
wait
echo done
