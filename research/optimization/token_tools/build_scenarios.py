"""Build scenarios.json for render.mjs from real benchmark data (read-only):
 - per-call state text (STATS/ENTITIES/NEARBY_BLOCKS/INVENTORY) from the last captured real prompt of each model
   ("typical"), and the p90-length query outputs seen in real histories ("rich");
 - history windows from windows.json (replay.py: real histories pushed through History's 15/5 window rule);
 - memory text: median-length and longest real summarized memories (bots/*/memory.json);
 - examples: the pair seen in the real captured prompts (self-prompt pickaxe example + 'Craft a plank')."""
import json, glob, os, statistics
R = "<BENCH>/results/raw/stageB"
HERE = os.path.dirname(os.path.abspath(__file__))
def split_state(sysp):
    a = sysp.index("Summarized memory:'"); a = sysp.index("\n", a) + 1
    b = sysp.index("\nINVENTORY\n", a)
    region = sysp[a:b]
    i = region.index("\nNEARBY_ENTITIES"); j = region.index("\nNEARBY_BLOCKS", i)
    stats, ent, nb = region[:i], region[i + 1:j], region[j + 1:]
    inv_end = min(x for x in (sysp.find("\n*COMMAND DOCS", b + 1), sysp.find("\nExamples of how to respond", b + 1), sysp.find("\n\nConversation Begin", b+1)) if x > 0)
    inv = sysp[b + 1:inv_end]
    assert stats + "\n" + ent + "\n" + nb == region
    return dict(stats=stats, entities=ent, nearbyBlocks=nb, inventory=inv)
states = {}
for model in ("qwen36", "andy42"):
    f = sorted(glob.glob(f"{R}/{model}_K1_capture/mindcraft/captured_prompts/*.json"))[-1]
    d = json.load(open(f)); states[model] = split_state(d["request"]["messages"][0]["content"])
# rich state: p90-length real query outputs from histories (all stageB runs, both models)
outs = {"INVENTORY": [], "NEARBY_BLOCKS": [], "NEARBY_ENTITIES": [], "STATS": []}
mems = []
for f in glob.glob(R + "/*/bots/agent_*/histories/*.json") + glob.glob(R + "/*/bots/agent_*/memory.json"):
    data = json.load(open(f))
    turns = data["turns"] if isinstance(data, dict) else data
    if isinstance(data, dict) and data.get("memory"): mems.append(data["memory"])
    for t in turns:
        c = t["content"].strip()
        for k in outs:
            if c.startswith(k + "\n") or c.startswith(k + ":") : outs[k].append(c)
def p90(xs):
    xs = sorted(xs, key=len); return xs[int(0.9 * (len(xs) - 1))] if xs else None
rich = dict(states["qwen36"])
if outs["INVENTORY"]: rich["inventory"] = p90(outs["INVENTORY"])
if outs["NEARBY_BLOCKS"]: rich["nearbyBlocks"] = p90(outs["NEARBY_BLOCKS"])
if outs["NEARBY_ENTITIES"]: rich["entities"] = p90(outs["NEARBY_ENTITIES"])
if outs["STATS"]: rich["stats"] = max(outs["STATS"], key=len) if len(outs["STATS"]) < 10 else p90(outs["STATS"])
mems.sort(key=len)
mem_med = mems[len(mems) // 2] if mems else ""; mem_max = mems[-1] if mems else ""
W = json.load(open(os.path.join(HERE, "windows.json")))
pair = ['You are self-prompting with the goal: "Get a wooden pickaxe"', "bobby: Craft a plank"]
scen = []
for model in ("qwen36", "andy42"):
    for wk in ("median", "full_median", "full_p90"):
        scen.append(dict(id=f"{model}:{wk}:typical", for_model=model, state=states[model], memory=mem_med,
                         turns=W["pick"][model][wk], example_pair=pair))
    scen.append(dict(id=f"{model}:full_p90:rich", for_model=model, state=rich, memory=mem_max,
                     turns=W["pick"][model]["full_p90"], example_pair=pair))
    scen.append(dict(id=f"{model}:empty:typical", for_model=model, state=states[model], memory="",
                     turns=[{"role": "system", "content": "You are self-prompting with the goal: 'You are a player in this Minecraft world. Play the game.'. Your next response MUST contain a command with this syntax: !commandName. Respond:"}], example_pair=pair))
json.dump({"scenarios": scen, "meta": {"n_mem": len(mems), "mem_len_med": len(mem_med), "mem_len_max": len(mem_max),
           "n_query_outputs": {k: len(v) for k, v in outs.items()}}}, open(os.path.join(HERE, "scenarios.json"), "w"), indent=1)
print({k: len(v) for k, v in outs.items()}, "mems", len(mems), len(mem_med), len(mem_max))
print("rich inv:", rich["inventory"][:400]); print("rich nb:", rich["nearbyBlocks"][:300])
