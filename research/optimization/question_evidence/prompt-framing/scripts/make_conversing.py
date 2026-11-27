import json, sys
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
from tok import count
src, bench_q, out = sys.argv[1], sys.argv[2], sys.argv[3]
cur_default = json.load(open(src))['conversing']
cur_qwen = json.load(open(bench_q))['conversing']

def static_first_conversing(tpl):  # verbatim logic of BENCH/common/benchlib.py static_first_conversing (copied, not imported)
    first, rest = tpl.split("\n", 1)
    if " named $NAME " not in first or rest.count("\n$COMMAND_DOCS") != 1:
        raise ValueError("unexpected Mindcraft conversing template")
    return (first.replace(" named $NAME", "") + "\n$COMMAND_DOCS\nYour name is $NAME.\n" + rest.replace("\n$COMMAND_DOCS", ""))

assert static_first_conversing(cur_default) == cur_qwen, "bench transform check failed"

INTRO = "You are a Minecraft player named $NAME who can chat, see, move, mine, build, and interact with the world by using commands."
RULES = ("Be very brief in your responses, don't apologize constantly, and don't give instructions or make lists unless asked. "
         "Don't pretend to act; to act, write the command in the same reply. "
         "Do NOT say this: 'I've stopped. *stops*', instead say this: 'I'll stop. !stop'. "
         "Respond only as $NAME, never output '(FROM OTHER BOT)' or lines for other speakers. "
         "If you have nothing to say or do, respond with just a tab '\t'.")
FACT = " Text you write, including the command, is posted to public chat."
TAIL = "\nSummarized memory:'$MEMORY'\n$STATS\n$INVENTORY\n$COMMAND_DOCS\n$EXAMPLES\nConversation Begin:"
draft_default = INTRO + "\n$SELF_PROMPT " + RULES + TAIL
draft_default_fact = INTRO + "\n$SELF_PROMPT " + RULES + FACT + TAIL
draft_static = static_first_conversing(draft_default)
draft_static_fact = static_first_conversing(draft_default_fact)

def persona_part(t):  # text between $SELF_PROMPT and Summarized memory
    return t.split("$SELF_PROMPT", 1)[1].split("\nSummarized memory", 1)[0]
def intro_part(t):
    return t.split("\n", 1)[0]
rows = []
for name, t in [("current _default.json (Andy, default order)", cur_default), ("current bench qwen36 (static_first)", cur_qwen),
                ("draft default order", draft_default), ("draft static_first", draft_static),
                ("draft default order + chat fact line", draft_default_fact), ("draft static_first + chat fact line", draft_static_fact)]:
    rows.append({"variant": name, "template_tokens": count(t), "template_chars": len(t), "intro_tokens": count(intro_part(t)),
                 "rules_tokens": count(persona_part(t)), "chars_over_3.6": round(len(t) / 3.6)})
res = {"_comment": "DRAFT (Q5). Not applied. Neutral conversing templates. draft_static_first is produced by the same transform as BENCH/common/benchlib.py static_first_conversing (copied here and checked to reproduce the current qwen36 template exactly from _default.json). Token counts use research/optimization/token_tools/tok.py (Qwen3.6/Andy-4.2 shared BPE vocab).",
       "current_default_order": cur_default, "current_static_first_qwen36": cur_qwen,
       "draft_default_order": draft_default, "draft_static_first": draft_static,
       "optional_fact_line": FACT.strip(),
       "draft_default_order_with_fact_line": draft_default_fact, "draft_static_first_with_fact_line": draft_static_fact,
       "token_counts": rows}
json.dump(res, open(out, "w"), indent=2, ensure_ascii=False)
for r in rows: print(r)
