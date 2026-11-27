
### qwen36

| call | before Part 1 (captured example pair) = final-verify | before Part 1, word-overlap examples | Part 1, old queued block | Part 1 (final) | Part 1 vs before |
|---|---|---|---|---|---|
| first call | 3,743 | 3,474 | 3,441 | 3,441 | -302 |
| K1 median window | 4,059 | 3,889 | 3,904 | 3,904 | -155 |
| K1 full window p90 + rich state | 4,330 | 4,183 | 4,176 | 4,176 | -154 |
| K10 median window | 4,229 | 4,078 | 4,075 | 4,102 | -127 |
| K10 full window median | 4,661 | 4,533 | 4,430 | 4,572 | -89 |
| K10 full window p90 + rich state | 5,084 | 4,956 | 4,866 | 5,175 | +91 |

qwen36, K10 median window, parts (tokens):

| part | before Part 1 (captured example pair) = final-verify | before Part 1, word-overlap examples | Part 1, old queued block | Part 1 (final) |
|---|---|---|---|---|
| command docs (compact) | 2,833 | 2,833 | 2,845 | 2,845 |
| examples block, this window | 386 | 235 | 256 | 192 |
| examples block, mean over the 7 rendered calls | 386 | 223 | 197 | 207 |
| queued-message blocks in the window | 189 | 189 | 189 | 322 |
| history (all turns) | 467 | 467 | 467 | 558 |
| retrieved command docs | 0 | 0 | 0 | 0 |

### andy42

| call | before Part 1 (captured example pair) = final-verify | before Part 1, word-overlap examples | Part 1, old queued block | Part 1 (final) | Part 1 vs before |
|---|---|---|---|---|---|
| first call | 3,724 | 3,455 | 3,422 | 3,422 | -302 |
| K1 median window | 3,962 | 3,815 | 3,808 | 3,808 | -154 |
| K1 full window p90 + rich state | 4,327 | 4,199 | 4,167 | 4,167 | -160 |
| K10 median window | 4,265 | 4,053 | 4,109 | 4,040 | -225 |
| K10 full window median | 4,731 | 4,555 | 4,500 | 4,532 | -199 |
| K10 full window p90 + rich state | 5,108 | 4,980 | 4,845 | 4,975 | -133 |

andy42, K10 median window, parts (tokens):

| part | before Part 1 (captured example pair) = final-verify | before Part 1, word-overlap examples | Part 1, old queued block | Part 1 (final) |
|---|---|---|---|---|
| command docs (compact) | 2,833 | 2,833 | 2,845 | 2,845 |
| examples block, this window | 386 | 174 | 256 | 181 |
| examples block, mean over the 7 rendered calls | 386 | 202 | 183 | 172 |
| queued-message blocks in the window | 151 | 151 | 151 | 306 |
| history (all turns) | 434 | 434 | 434 | 526 |
| retrieved command docs | 88 | 88 | 86 | 0 |
