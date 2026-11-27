
### qwen36 median:typical: total off 3221 / on 7496 tokens
| section (prompt order) | changes | tokens off | % off | tokens on | % on |
|---|---|---|---|---|---|
| intro | static | 30 | 0.9 | 30 | 0.4 |
| COMMAND_DOCS | static | 1971 | 61.2 | 6246 | 83.3 |
| name_line | agent | 9 | 0.3 | 9 | 0.1 |
| SELF_PROMPT | agent | 22 | 0.7 | 22 | 0.3 |
| persona | agent | 142 | 4.4 | 142 | 1.9 |
| MEMORY | summary | 74 | 2.3 | 74 | 1.0 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| STATS | call | 291 | 9.0 | 291 | 3.9 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| INVENTORY | call | 15 | 0.5 | 15 | 0.2 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| EXAMPLES | call | 386 | 12.0 | 386 | 5.1 |
| convo_begin | static | 3 | 0.1 | 3 | 0.0 |
| chat_template+gen_prompt | static | 10 | 0.3 | 10 | 0.1 |
| HISTORY(messages) | call | 267 | 8.3 | 267 | 3.6 |
off sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 33, 'STATS.nearbyBlocks': 83, 'DOCS.header': 84}
on sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 33, 'STATS.nearbyBlocks': 83, 'DOCS.header': 106}

