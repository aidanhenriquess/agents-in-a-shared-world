# token_tools: where the prompt tokens go (Mindcraft-CE bench)

Offline. No LM Studio, no Minecraft server, no network. Reads the repo and `results/raw` only.

| File | What it does |
|---|---|
| `tok.py` | Exact token counts with the real tokenizer + chat template. Qwen3.6 and Andy-4.2 share one BPE vocab/merges; Andy's template is `andy_chat_template.jinja` (extracted from the GGUF). Checked against LM Studio `usage.prompt_tokens` on all 19 captured real prompts: difference 0 for both models. |
| `replay.py` | Pushes the real histories (`results/raw/stageB/*/bots/*/histories` + `memory.json`) through History's 15/5 window rule and measures the history part of each prompt. Writes `windows.json` (stats + median / full-window median / full-window p90 windows per model). |
| `build_scenarios.py` | Builds `scenarios.json`: real state text (last captured prompt per model; p90 real `!inventory`/`!nearbyBlocks` outputs as "rich"), real memory texts, windows from `windows.json`, and the example pair seen in the captured prompts. |
| `render.mjs` | `node render.mjs <repoRoot> <on\|off> scenarios.json out.json`. Renders conversing, saving_memory, bot_responder and coding prompts with the repo's own `Prompter.replaceStrings` for `BENCH/profiles/<model>/agent_01.json` on base_profile `assistant` + bench `settings_overrides`, and records section offsets (incl. one per command doc). |
| `count.py` | `python count.py r_off.json r_on.json counts.json`. Per-section tokens (attributed by prefix differences, so they sum exactly), history tokens, cacheable prefix, memory/bot_responder/coding prompt sizes. |
| `table.py` | `python table.py counts.json [scenario-suffix]` -> markdown breakdown table + per-command doc tokens. |
| `reductions.py` | `python reductions.py r_off.json r_on.json`. Size simulations of candidate cuts (description cap, compact param format, selection.md §4 layout, compact state, examples, persona, self-prompt line, peer-message block). Rewrites are truncation/reformatting stand-ins, not proposed wording. |
| `callstats.py` | Stdlib only. LLM calls per decision, aborted calls, memory-summary sizes, prompt+completion vs 16384, from `results/raw/**/mindcraft/agent_*.jsonl`. |
| `out/` | Outputs of the 2026-11-23 run (tables, reductions). `counts.json`, `scenarios.json`, `windows.json` are the inputs/outputs of that run. |

Typical run (python = any venv with `tokenizers` and `jinja2`; one exists at
`<SCRATCH>/opt/tokens/venv/bin/python`,
otherwise `python3 -m venv v && v/bin/pip install tokenizers jinja2`):

```sh
cd token_tools
REPO="<BENCH>/mindcraft-ce"
python replay.py                 # only if new runs exist; writes windows.json
python3 build_scenarios.py       # writes scenarios.json
node render.mjs "$REPO" off scenarios.json /tmp/r_off.json
node render.mjs "$REPO" on  scenarios.json /tmp/r_on.json
python count.py /tmp/r_off.json /tmp/r_on.json counts.json
python table.py counts.json full_median:typical
python reductions.py /tmp/r_off.json /tmp/r_on.json
python3 callstats.py
```

Flag-off identity check: render the same scenarios from the pre-Tier-1 tree (`verify_base`) with `off` and compare
`messages`/`mem_messages` of the two JSON files (they were equal on 2026-11-23).

Limits: state queries are stubbed with captured real text (no live bot); examples are the pair seen in real
prompts (embedding selection is not re-run); the coding prompt uses the first 5 skill docs and the first 2 coding
examples (coding is never called in the bench: `allow_insecure_coding` is false). Peer-message blocks (flag on) are
not in the rendered histories (no flag-on run exists yet); `reductions.py` estimates them from real K10 chat lines.
If no tokenizer is available, chars/3.6 matches the measured ratio (3.47-3.65) of conversation prompts.
