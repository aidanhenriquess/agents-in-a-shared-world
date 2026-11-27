#!/bin/zsh
# experimenter check: server-side inventory of agent_01 (not shown to the model)
cd "$(dirname "$0")"
echo "data get entity agent_01 Inventory" >> server/console_in.txt; sleep 1.5
grep "agent_01 has the following entity data" server/server_out.log | tail -1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -o 'id: "minecraft:[a-z_]*", count: [0-9]*' | sed 's/id: "minecraft://; s/", count: /:/' | tr '\n' ' '; echo
