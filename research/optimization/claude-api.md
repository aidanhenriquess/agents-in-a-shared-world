> **Superseded 2026-11-27:** `claude.js` has changed since (prompt layout, 90 s timeout with 3 retries). Current docs: `../ARCHITECTURE.md` section 1.4 and `overnight/README.md` section "API (Haiku 5.5)". The body below is unchanged.

# claude-api: `src/models/claude.js` updated for the current Claude API

Scope: only `mindcraft-ce/src/models/claude.js` (rewritten) and a new test file `mindcraft-ce/tests/ext_claude.test.js`. No profile, setting or other source file changed. The original file is backed up at `<SCRATCH>/opt/claude-api/claude.js.orig`.

Tests: `node --test tests/*.test.js` from the repo root passes 289 of 289, including the 15 new ones. Nothing called the API (no key on this machine). The new tests run the real SDK (0.112.3) over a fake `fetch`, so request serialization, headers and the SDK's own retry and backoff are tested too.

## Questions for you

These are the open choices for a Haiku condition. The code currently uses the default shown in brackets; each one can be changed in the profile without code changes.

1. **Effort level for Haiku 5.5?** [Not set, so the model's default `medium` applies.] Options are `low`, `medium` or `high`. Effort is the main control for how much Haiku thinks. Thinking stays on at every level.
2. **Should reasoning text be logged?** [No. Haiku 5.5 returns empty thinking blocks by default.] Setting `"thinking": {"type": "adaptive", "display": "summarized"}` returns reasoning summaries at the same cost, and `reasoning_chars` in the bench log would then be non-zero.
3. **Embedding model for the Haiku condition?** [The example profile uses the same LM Studio nomic model as the other conditions.] This keeps example selection identical across conditions, but LM Studio has to be running. Without it, Mindcraft falls back to word-overlap selection.
4. **Same static-first `conversing` prompt as qwen36?** [Yes in the example profile.] It also makes the cached prefix larger.
5. **What should the Haiku condition measure?** The API's rate limits for your tier would cap agent count, not the M1 Max. The local side (Minecraft server, Node and mineflayer per agent) still runs here. Should it run alone, or next to a local-model run? Running next to one would mix the CPU numbers.
6. **On API errors, chat the stock line or stay silent?** [Stock line `My brain disconnected, try again.`, the same as the LM Studio path, so conditions behave alike.] Refusals and replies without text already return `''`, which the agent treats as no response.
7. **Cache TTL?** [5 minutes, which suits agents that prompt every few seconds.] `"prompt_cache": {"ttl": "1h"}` is available if agents go idle for more than 5 minutes at a time.
8. **Cap `max_tokens` to match the local 16k-per-agent budget, for comparability?** [16000, the documented non-streaming default. The LM Studio context cap is not applied because Haiku's context is 1M.]
9. **Where should the API key live: `keys.json` or the `ANTHROPIC_API_KEY` environment variable?** Both work through `getKey`.

## What `claude.js` does now

| Area | Behaviour |
|---|---|
| Model ids | Works with `claude-haiku-5-5` and the other current ids (Opus 5.5/5/4.8/4.7/4.6, Sonnet 5.5/5/4.6, Fable, Mythos), Bedrock-style `anthropic.` ids, and older dated ids. The default model is unchanged (`claude-sonnet-4-6`). |
| Reasoning | Always on. Claude 4.6+ models get `thinking: {type: 'adaptive'}`. A profile's `{type: 'enabled', budget_tokens}` is converted, because that returns 400 on Haiku 5.5, Opus 4.7+, Sonnet 5+, Fable and Mythos. `{type: 'disabled'}` becomes adaptive on Opus 5.5, Sonnet 5.5, Fable and Mythos, which reject it. Older budget-only models (Haiku 4.5, Sonnet/Opus 4.5 and earlier, Sonnet 3.7) get a 4096-token budget when none is set. 3.5-era models get no thinking parameter. |
| Depth | Set by `params.output_config.effort` in the profile. It is passed through unchanged and not set by the wrapper. |
| Sampling | `temperature`, `top_p` and `top_k` are dropped, with a one-time warning, on models that reject them (Haiku 5+, Sonnet 5+, Opus 4.7+, Fable, Mythos). |
| `max_tokens` | 16000 for adaptive models; budget + 4096 when a budget is set (also raised if a profile sets it at or below the budget); 4096 otherwise. The wrapper no longer mutates `this.params`. |
| Response | Only text blocks go back to the agent, joined in order. `thinking` and `redacted_thinking` blocks are skipped and never replayed, so Mindcraft's history edits (summaries, trimming) cannot trigger the preserved-thinking 400. |
| Stop reasons | `refusal` returns `''` and logs the category. `max_tokens` returns the partial text if there is any, otherwise `''`, with a warning. A reply with no text returns `''` (it used to chat `No response from Claude.`). |
| Retries | The SDK retries 429, 529 (overloaded), other 5xx, 408/409 and connection errors with exponential backoff (0.5 s doubling to 8 s, with jitter), and follows `retry-after` / `retry-after-ms`. The wrapper sets `maxRetries` to 5 (`params.max_retries` to change). A 400 is not retried. |
| Abort | `sendRequest(turns, system, stop_seq, {signal})` passes the prompter's AbortSignal to the SDK. An aborted request returns `''`. |
| Turns | Built by `strictFormat` as before. Turns with empty text are dropped (the API rejects empty content). Extra fields are stripped. If the last turn is from the assistant, a `_` user turn is appended, because prefill returns 400 on 4.6+ models. |
| Vision | The image and prompt text are added to the final user turn as blocks. The old code merged a string with an array, which produced `[object Object]`. |
| Embeddings | Unchanged: `embed()` throws. |
| Bench log | Each call writes an `llm_call` record with the same fields as the LM Studio path, plus `input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `reasoning_tokens` (from `usage.output_tokens_details.thinking_tokens`), `refusal_category`, `attempts`, `http_errors` (statuses of retried attempts), `cache_breakpoints`, `cached_prefix_chars`, `effort` and `request_id`. `BENCH_CAPTURE_PROMPTS` captures the request and response. |
| Interface | `sendRequest(turns, systemMessage, stop_seq, opts)`, `sendVisionRequest`, `embed` and the static `prefix = 'anthropic'` are unchanged. `stop_seq` is still ignored, as before. |

### Prompt caching

- **String system prompt (what the prompter sends today).** The wrapper compares each system prompt with the last 8 it sent. It puts a `cache_control: {type: 'ephemeral'}` breakpoint where they stop matching, cut back to a line boundary and only if the shared part is at least 1024 characters.
  - Each marked prefix is remembered together with its block layout. Later prompts that start with it are split the same way, byte for byte, so they read the entry instead of writing a new one.
  - When a prompt shares more with recent prompts than with any remembered prefix, a second breakpoint caches the longer part. Every block joins back to the exact original string.
  - With the static-first prompt, the cached part is everything up to the first stats line that changed. Memory text changes rarely, so it is usually inside the cached part.
- **The first request of each agent process is sent without a breakpoint**, because there is nothing to compare it with yet.
- **Array system prompt (optional, if the prompter ever sends `[static..., dynamic]` text blocks).** Blocks are passed through. If none is marked, the block before the last one is marked.
- **Not cached by default: the conversation after the system prompt.** It sits behind the per-call stats, so it would be rewritten every call. `"prompt_cache": {"messages": true}` turns on the automatic tail breakpoint anyway.
- **Turning it off:** `"prompt_cache": false`.
- Wrapper-only params (`prompt_cache`, `max_retries`, `timeout_ms`) are removed before the request is sent.

## Handoff notes (files outside my allowed list)

- **`setup/gen_profiles.py`** hard-codes `"api": "lmstudio"` and the LM Studio URL. To generate Haiku profiles it needs to take `api` from the model entry (default `lmstudio`) and leave out `url` for `anthropic`.
- **`bench.config.json`** would need a model entry, for example `"haiku55": {"label": "Claude Haiku 5.5 (API)", "api": "anthropic", "identifier": "claude-haiku-5-5", "prompt_order": "static_first", "params": {"output_config": {"effort": "medium"}}}`. Any run script that loads or checks LM Studio models per model key needs to skip this one.
- **Prompter:** no change needed. Keeping the static text first and not putting per-call values (time, position) before `$STATS` is what keeps the cached prefix long. Optionally, it could pass the system prompt as two text blocks `[static, dynamic]` for Claude only. That gives an exact boundary from the first request.
- **settings.js / agent.js:** no change needed.
- **API key:** put `ANTHROPIC_API_KEY` in `mindcraft-ce/keys.json` or the environment before the run.

## Example profile for a Haiku condition (`profiles/haiku55/agent_01.json`)

```json
{
    "name": "agent_01",
    "model": {
        "api": "anthropic",
        "model": "claude-haiku-5-5",
        "params": {
            "output_config": { "effort": "medium" }
        }
    },
    "embedding": {
        "api": "lmstudio",
        "model": "text-embedding-nomic-embed-text-v1.5",
        "url": "http://127.0.0.1:1234/v1"
    },
    "modes": {
        "self_preservation": true,
        "unstuck": true,
        "cowardice": false,
        "self_defense": true,
        "hunting": false,
        "item_collecting": true,
        "torch_placing": true,
        "elbow_room": true,
        "idle_staring": true,
        "cheat": false
    },
    "conversing": "You are an AI Minecraft bot that can converse with players, see, move, mine, build, and interact with the world by using commands.\n$COMMAND_DOCS\nYour name is $NAME.\n$SELF_PROMPT Be a friendly, casual, effective, and efficient robot. Be very brief in your responses, don't apologize constantly, don't give instructions or make lists unless asked, and don't refuse requests. Don't pretend to act, use commands immediately when requested. Do NOT say this: 'Sure, I've stopped. *stops*', instead say this: 'Sure, I'll stop. !stop'. Respond only as $NAME, never output '(FROM OTHER BOT)' or pretend to be someone else. If you have nothing to say or do, respond with an just a tab '\t'. This is extremely important to me, take a deep breath and have fun :)\nSummarized memory:'$MEMORY'\n$STATS\n$INVENTORY\n$EXAMPLES\nConversation Begin:"
}
```

- **`conversing` text:** copied from `profiles/qwen36/agent_01.json`. If the prompt or token diet run changes it, use the new static-first text instead.
- **Other agents:** the profiles are identical except `name`.
- **Optional params:**
  - `"thinking": {"type": "adaptive", "display": "summarized"}` (question 2)
  - `"prompt_cache": {"ttl": "1h"}` (question 7)
  - `"max_retries": 8` for heavier rate limiting

## What can run in parallel

Nothing in this change waits on anything else.

- The Haiku condition itself needs an API key and your answers to questions 1, 3 and 5.
- The profile generator and `bench.config.json` changes above can be made now, in parallel with the other optimization work. They don't touch the files the main run is editing.
