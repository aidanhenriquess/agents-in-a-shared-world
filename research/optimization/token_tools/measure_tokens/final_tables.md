### conversing prompt tokens
| model | K | config | first call | median window | full window median | full window p90 + rich state | history p50 / p90 (tokens) |
|---|---|---|---|---|---|---|---|
| qwen36 | 1 | A | 2,928 | 3,221 | 3,347 | 3,546 | 267 / 411 |
| qwen36 | 1 | B | 7,266 | 7,559 | 7,685 | 7,884 | 267 / 411 |
| qwen36 | 1 | C | 3,725 | 4,041 | 4,159 | 4,312 | 268 / 400 |
| qwen36 | 10 | A | 2,928 | 3,221 | 3,347 | 3,524 | 267 / 409 |
| qwen36 | 10 | B | 7,266 | 7,754 | 8,004 | 8,396 | 462 / 801 |
| qwen36 | 10 | C | 3,725 | 4,211 | 4,643 | 5,066 | 460 / 914 |
| andy42 | 1 | A | 2,909 | 3,136 | 3,325 | 3,530 | 201 / 402 |
| andy42 | 1 | B | 7,247 | 7,474 | 7,663 | 7,868 | 201 / 402 |
| andy42 | 1 | C | 3,706 | 3,944 | 4,102 | 4,309 | 212 / 377 |
| andy42 | 10 | A | 2,909 | 3,116 | 3,294 | 3,488 | 181 / 357 |
| andy42 | 10 | B | 7,247 | 7,700 | 8,008 | 8,244 | 427 / 782 |
| andy42 | 10 | C | 3,706 | 4,247 | 4,713 | 5,090 | 427 / 857 |

### consecutive calls (qwen36, MLX 256-token blocks)
| K | config | static prefix to $MEMORY | to $STATS | next call tokens | LCP | reused on a hit | share reused | uncached on a hit | after a summary: LCP / reused | query turn, nothing changed: LCP (first change) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A | 2,177 | 2,252 | 3,249 | 2,261 | 2,048 | 63% | 1,201 | 2,178 / 2,048 | 3,171 of 3,222 (history) |
| 1 | B | 6,515 | 6,590 | 7,587 | 6,599 | 6,400 | 84% | 1,187 | 6,516 / 6,400 | 7,509 of 7,560 (history) |
| 1 | C | 3,020 | 3,095 | 4,083 | 3,104 | 3,072 | 75% | 1,011 | 3,021 / 2,816 | 3,355 of 4,031 (EXAMPLES) |
| 10 | A | 2,177 | 2,252 | 3,242 | 2,261 | 2,048 | 63% | 1,194 | 2,178 / 2,048 | 3,171 of 3,222 (history) |
| 10 | B | 6,515 | 6,590 | 7,660 | 6,599 | 6,400 | 84% | 1,260 | 6,516 / 6,400 | 7,648 of 7,706 (history) |
| 10 | C | 3,020 | 3,095 | 4,190 | 3,104 | 3,072 | 73% | 1,118 | 3,021 / 2,816 | 3,381 of 4,283 (INVENTORY) |

### andy42 consecutive calls (llama.cpp: no reuse measured)
| K | config | prefix before $STATS | LCP action turn | tokens recomputed per call (median window) |
|---|---|---|---|---|
| 1 | A | 277 | 287 | 3,136 |
| 1 | B | 277 | 287 | 7,474 |
| 1 | C | 277 | 287 | 3,944 |
| 10 | A | 277 | 287 | 3,116 |
| 10 | B | 277 | 287 | 7,700 |
| 10 | C | 277 | 287 | 4,247 |

### other prompt types (tokens)
| model | K | config | memory summary, 5 turns | 10 turns | 20 turns | bot_responder | coding (never called) |
|---|---|---|---|---|---|---|---|
| qwen36 | 1 | A | 361 | 529 | 903 | 638 | 1726 |
| qwen36 | 1 | B | 361 | 529 | 903 | 638 | 1726 |
| qwen36 | 1 | C | 365 | 483 | 765 | 636 | 1666 |
| qwen36 | 10 | A | 361 | 529 | 888 | 638 | 1726 |
| qwen36 | 10 | B | 494 | 850 | 1460 | 962 | 2045 |
| qwen36 | 10 | C | 581 | 937 | 1695 | 1050 | 2091 |
| andy42 | 1 | A | 369 | 539 | 814 | 640 | 1708 |
| andy42 | 1 | B | 369 | 539 | 814 | 640 | 1708 |
| andy42 | 1 | C | 352 | 502 | 837 | 626 | 1642 |
| andy42 | 10 | A | 376 | 518 | 813 | 609 | 1677 |
| andy42 | 10 | B | 362 | 740 | 1478 | 991 | 2053 |
| andy42 | 10 | C | 538 | 824 | 1593 | 1083 | 2100 |

### headroom (full window p90 + rich state)
| model | K | config | prompt tokens | 16384 - prompt | bench max_tokens (16384 - chars/3) | chars/token |
|---|---|---|---|---|---|---|
| qwen36 | 1 | A | 3,546 | 12,838 | 12,141 | 3.59 |
| qwen36 | 1 | B | 7,884 | 8,500 | 7,165 | 3.51 |
| qwen36 | 1 | C | 4,312 | 12,072 | 11,506 | 3.39 |
| qwen36 | 10 | A | 3,524 | 12,860 | 12,210 | 3.55 |
| qwen36 | 10 | B | 8,396 | 7,988 | 6,632 | 3.48 |
| qwen36 | 10 | C | 5,066 | 11,318 | 10,633 | 3.41 |
| andy42 | 1 | A | 3,530 | 12,854 | 12,145 | 3.60 |
| andy42 | 1 | B | 7,868 | 8,516 | 7,168 | 3.51 |
| andy42 | 1 | C | 4,309 | 12,075 | 11,470 | 3.42 |
| andy42 | 10 | A | 3,488 | 12,896 | 12,262 | 3.55 |
| andy42 | 10 | B | 8,244 | 8,140 | 6,839 | 3.47 |
| andy42 | 10 | C | 5,090 | 11,294 | 10,674 | 3.37 |

### per decision at K10
| model | config | conversation calls / decision | summary calls / decision | prompt tokens / call (median window) | uncached / call (qwen, 24% misses) | prefill tokens / decision | vs A |
|---|---|---|---|---|---|---|---|
| qwen36 | A | 1.28 | 0.24 | 3,221 | 1,665 | 2,214 | 1.00x |
| qwen36 | B | 1.28 | 0.27 | 7,754 | 2,890 | 3,831 | 1.73x |
| qwen36 | C | 1.04 | 0.25-0.60 | 4,211 | 1,876 | 2,095-2,299 | 0.95-1.04x |
| andy42 | A | 1.59 | 0.36 | 3,116 | 3,116 | 5,081 | 1.00x |
| andy42 | B | 1.59 | 0.46 | 7,700 | 7,700 | 12,384 | 2.44x |
| andy42 | C | 1.06 | 0.38-0.86 | 4,247 | 4,247 | 4,699-4,954 | 0.92-0.97x |

### agents that fit if prompt processing is the binding constraint (A = 10 agents at K10)
| model | config | per call only (prompt size) | per decision (prompt size x calls) | mixed: prefill share s of GPU time, decode unchanged |
|---|---|---|---|---|
| qwen36 | B | 5.8 | 5.8 | 8.7 (s=0.2) |
| qwen36 | C | 8.9 | 9.6-10.6 | 9.9-10.1 (s=0.2) |
| andy42 | B | 4.0 | 4.1 | 5.9 (s=0.48) |
| andy42 | C | 7.3 | 10.3-10.8 | 10.1-10.4 (s=0.48) |
