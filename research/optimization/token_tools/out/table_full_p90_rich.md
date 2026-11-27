
### qwen36 full_p90:rich: total off 3546 / on 7821 tokens
| section (prompt order) | changes | tokens off | % off | tokens on | % on |
|---|---|---|---|---|---|
| intro | static | 30 | 0.8 | 30 | 0.4 |
| COMMAND_DOCS | static | 1971 | 55.6 | 6246 | 79.9 |
| name_line | agent | 9 | 0.3 | 9 | 0.1 |
| SELF_PROMPT | agent | 22 | 0.6 | 22 | 0.3 |
| persona | agent | 142 | 4.0 | 142 | 1.8 |
| MEMORY | summary | 125 | 3.5 | 125 | 1.6 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| STATS | call | 340 | 9.6 | 340 | 4.3 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| INVENTORY | call | 35 | 1.0 | 35 | 0.4 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| EXAMPLES | call | 386 | 10.9 | 386 | 4.9 |
| convo_begin | static | 3 | 0.1 | 3 | 0.0 |
| chat_template+gen_prompt | static | 10 | 0.3 | 10 | 0.1 |
| HISTORY(messages) | call | 470 | 13.3 | 470 | 6.0 |
off sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 69, 'STATS.nearbyBlocks': 96, 'DOCS.header': 84}
on sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 69, 'STATS.nearbyBlocks': 96, 'DOCS.header': 106}

