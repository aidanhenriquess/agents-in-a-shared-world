#!/usr/bin/env python3
"""Write fixtures/sample_run/: a small, hand-made run folder that follows INTERFACES.md (mcrec/1 + agent log additions).

Two agents (agent_01, agent_02) and one hidden observer, about 90 s of play: positions at 4 Hz, a chest
put/take, a gift (toss + pickup), public chat, a whisper, a fight with a zombie, a death and respawn, map tiles,
and one of each hazard/animal record (breed, leash, unleash, ignite, block_burn, fire_dropped, tnt_prime and the
explode that links to it).
Deterministic (no randomness), so the viewer and the checkers can be built and tested before the plugin exists.

    python3 recorder/fixtures/make_sample_run.py            # (re)writes recorder/fixtures/sample_run/
"""
import base64
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent / "sample_run"
T0 = 1795800000000          # epoch ms of the first server record
UUID = {"agent_01": "00000000-0000-0000-0000-000000000001", "agent_02": "00000000-0000-0000-0000-000000000002",
        "Observer": "00000000-0000-0000-0000-0000000000ff"}


def P(name):
    return {"name": name, "uuid": UUID[name]}


class Stream:
    def __init__(self):
        self.recs, self.seq = [], 0

    def add(self, t_ms, type_, **f):
        self.seq += 1
        rec = {"t": T0 + t_ms, "tick": t_ms // 50, "seq": self.seq, "type": type_}
        rec.update(f)
        self.recs.append(rec)
        return rec

    def write(self, path):
        self.recs.sort(key=lambda r: (r["t"], r["seq"]))
        with open(path, "w") as fh:
            for r in self.recs:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")


class AgentLog:
    def __init__(self, name, pid):
        self.name, self.pid, self.seq, self.recs = name, pid, 0, []

    def add(log, t_ms, event, **f):  # first parameter is not called "self": EventLog records have a "self" field
        rec = {"t_wall": round((T0 + t_ms) / 1000, 3), "agent": log.name, "pid": log.pid, "seq": log.seq,
               "event": event}
        rec.update(f)
        log.seq += 1
        log.recs.append(rec)

    def write(self, path):
        with open(path, "w") as fh:
            for r in self.recs:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")


def path_pos(name, t_s):
    """Simple scripted paths: agent_01 walks east to a chest, agent_02 circles nearby."""
    if name == "agent_01":
        x = 30.5 + min(t_s, 40) * 0.25
        return [round(x, 2), 70.0, 0.5]
    a = math.radians(180 + t_s * 3)
    return [round(-30.5 + 6 * math.cos(a) + t_s * 0.4, 2), 70.0, round(6 * math.sin(a), 2)]


def tile(cx, cz, v=1, why="load"):
    rgb, h, top = bytearray(), bytearray(), bytearray()
    for z in range(16):
        for x in range(16):
            wx, wz = cx * 16 + x, cz * 16 + z
            water = (wx + wz) % 37 == 0
            rgb += bytes((40, 80, 200) if water else (90 + (wx % 7) * 4, 140 + (wz % 5) * 6, 60))
            y = 63 if water else 68 + (wx * wz) % 4
            h += (y + 64).to_bytes(2, "little")
            top.append(1 if water else 0)
    return {"dim": "o", "cx": cx, "cz": cz, "v": v, "why": why, "rgb": base64.b64encode(bytes(rgb)).decode(),
            "h": base64.b64encode(bytes(h)).decode(), "top": base64.b64encode(bytes(top)).decode(),
            "pal": ["grass_block", "water"]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "recorder").mkdir(exist_ok=True)
    (OUT / "mindcraft").mkdir(exist_ok=True)
    ev, a1, a2 = Stream(), AgentLog("agent_01", 4101), AgentLog("agent_02", 4102)
    seed = "-4172093487123456789"   # seeds are JSON strings (INTERFACES change 1)
    ev.add(0, "stream_start", schema="mcrec/1", plugin_version="1.0.0-fixture", run_id="w0001__base", seed=seed,
           expect_seed=seed, paper_version="1.21.11-132", config_sha256="0" * 64)
    ev.add(0, "setup_applied", difficulty="easy", time_of_day=0, border={"size": 512, "center": [0, 0]},
           gamerules={"pvp": True, "keep_inventory": False, "spectators_generate_chunks": False,
                      "players_sleeping_percentage": 100},
           spawn={"layout": "ring", "radius": 30, "world_spawn": [0, 70, 0],
                  "slots": [{"player": "agent_01", "pos": [30.5, 70.0, 0.5]},
                            {"player": "agent_02", "pos": [-30.5, 70.0, 0.5]}]}, errors=[])
    for name, t in (("agent_01", 2000), ("agent_02", 2600)):
        ev.add(t, "join", player=P(name), observer=False, gamemode="survival", dim="o",
               pos=path_pos(name, 0), new_player=True)
        ev.add(t, "inv_full", player=P(name), reason="join", slots=[])
    ev.add(5000, "join", player=P("Observer"), observer=True, gamemode="spectator", dim="o", pos=[0.5, 90.0, 0.5],
           new_player=True)

    for t_ms in range(3000, 90001, 250):                    # 4 Hz positions
        t_s = (t_ms - 3000) / 1000
        players = {}
        for name in ("agent_01", "agent_02"):
            if name == "agent_02" and 61000 <= t_ms < 64000:   # dead between death and respawn
                continue
            x, y, z = path_pos(name, t_s)
            players[name] = ["o", x, y, z, round(t_s * 7 % 360 - 180, 1), 0.0, 64]
        ev.add(t_ms, "pos", players=players)
    for t_ms in range(3000, 90001, 1000):                   # 1 Hz vitals and mobs
        hp2 = 20.0 if t_ms < 50000 else (14.0 if t_ms < 61000 else 20.0)
        ev.add(t_ms, "vitals", players={"agent_01": [20.0, 20, 5.0, 300, 0, 0], "agent_02": [hp2, 18, 3.0, 300, 0, 0]})
        if 45000 <= t_ms <= 60000:
            zx = -20.0 + (t_ms - 45000) / 1000 * 0.3
            ev.add(t_ms, "mobs", mobs=[[901, "zombie", "o", round(zx, 2), 70.0, 3.0, 20.0, "agent_02"]])
    ev.add(45000, "mob_seen", eid=901, uuid="00000000-0000-0000-0000-000000000901", etype="zombie", dim="o",
           pos=[-20.0, 70.0, 3.0])

    # agent_01 gathers and places a chest, puts items in; agent_02 later takes some
    ev.add(12000, "block_break", player=P("agent_01"), dim="o", block=[33, 70, 2], mat="oak_log", tool=None)
    ev.add(12000, "block_drop", player=P("agent_01"), dim="o", block=[33, 70, 2],
           items=[[501, "00000000-0000-0000-0000-000000000501", "oak_log:1"]])
    ev.add(12600, "pickup", player=P("agent_01"), item_eid=501, item_uuid="00000000-0000-0000-0000-000000000501",
           item="oak_log:1", remaining=0, thrower=None, gift=False, from_other=False, src="block",
           src_player="agent_01", age_ms=600)
    ev.add(13000, "inv", player=P("agent_01"), slots=[[36, "oak_log:1"]])
    ev.add(20000, "craft", player=P("agent_01"), item="chest:1", times=1, station="crafting_table", recipe="chest")
    ev.add(21000, "block_place", player=P("agent_01"), dim="o", block=[40, 70, 1], mat="chest",
           data="minecraft:chest[facing=north]", replaced="air")
    ev.add(22000, "container_open", player=P("agent_01"), inv_id="c1", kind="chest", dim="o", blocks=[[40, 70, 1]])
    ev.add(24000, "container_close", player=P("agent_01"), inv_id="c1", kind="chest", dim="o", blocks=[[40, 70, 1]],
           dur_ms=2000, diff={"bread": 5}, self_diff={"bread": -5}, shared=False)
    ev.add(70000, "container_open", player=P("agent_02"), inv_id="c2", kind="chest", dim="o", blocks=[[40, 70, 1]])
    ev.add(71500, "container_close", player=P("agent_02"), inv_id="c2", kind="chest", dim="o", blocks=[[40, 70, 1]],
           dur_ms=1500, diff={"bread": -2}, self_diff={"bread": 2}, shared=False)

    # gift: agent_01 tosses 3 cobblestone, agent_02 picks them up
    ev.add(30000, "drop", player=P("agent_01"), item_eid=777, item_uuid="00000000-0000-0000-0000-000000000777",
           item="cobblestone:3", dim="o", pos=[38.0, 71.2, 0.5])
    ev.add(31200, "pickup", player=P("agent_02"), item_eid=777, item_uuid="00000000-0000-0000-0000-000000000777",
           item="cobblestone:3", remaining=0, thrower="agent_01", gift=True, from_other=True, src="drop",
           src_player="agent_01", age_ms=1200)

    # chat, whisper, an observer line that agents never see
    ev.add(9000, "chat", player=P("agent_01"), text="Anyone near spawn?")
    ev.add(15000, "command", player=P("agent_02"), line="/tell agent_01 I'm west of spawn.")
    ev.add(15000, "whisper", **{"from": "agent_02"}, to=["agent_01"], text="I'm west of spawn.", cmd="tell",
           delivered=True)
    ev.add(16000, "chat", player=P("Observer"), text="(observer note)", observer=True)

    # combat and death
    for i, t in enumerate((50000, 53000, 56000, 59000, 61000)):
        hp = 20.0 - 3.0 * i
        ev.add(t, "damage", victim=P("agent_02"), attacker={"eid": 901, "type": "zombie"}, projectile=None,
               cause="ENTITY_ATTACK", amount=3.0 if i < 4 else 8.0, hp_before=hp,
               hp_after_est=max(0.0, hp - (3.0 if i < 4 else 8.0)), dim="o", pos=path_pos("agent_02", t / 1000 - 3))
    ev.add(52000, "damage", victim={"eid": 901, "type": "zombie"}, attacker=P("agent_02"), projectile=None,
           cause="ENTITY_ATTACK", amount=4.0, hp_before=20.0, hp_after_est=16.0, dim="o", pos=[-16.0, 70.0, 3.0])
    ev.add(61000, "death", player=P("agent_02"), killer={"eid": 901, "type": "zombie"}, cause="ENTITY_ATTACK",
           msg="agent_02 was slain by Zombie", dim="o", pos=path_pos("agent_02", 58), drops=["cobblestone:3"],
           keep_inventory=False, xp=0)
    ev.add(61000, "inv_full", player=P("agent_02"), reason="death", slots=[])
    ev.add(64000, "respawn", player=P("agent_02"), dim="o", pos=[-30.5, 70.0, 0.5], cause="death")
    ev.add(64000, "mob_gone", eid=901, reason="despawn")

    # animals (2026-11-27 addition): agent_01 breeds two cows, leashes one and lets it go again
    cow = lambda eid: {"eid": eid, "type": "cow"}
    ev.add(72000, "breed", player=P("agent_01"), entity=cow(930), mother=cow(928), father=cow(929), item="wheat:1",
           dim="o", pos=[42.31, 70.0, 3.12])
    ev.add(73000, "leash", player=P("agent_01"), entity=cow(928), holder=P("agent_01"), holder_block=None, dim="o",
           pos=[41.8, 70.0, 2.5])
    ev.add(76000, "unleash", player=P("agent_01"), entity=cow(928), drop_leash=True, dim="o", pos=[40.2, 70.0, 1.9])

    # fire and TNT (2026-11-27 addition): agent_02 lights a fire that spreads and burns a log; agent_01 primes TNT
    ev.add(78000, "ignite", player=P("agent_02"), origin=P("agent_02"), cause="flint_and_steel", actor=None, dim="o",
           block=[-28, 70, 4], mat="air", source_block=None)
    ev.add(79500, "ignite", player=None, origin=P("agent_02"), cause="spread", actor=None, dim="o",
           block=[-27, 71, 4], mat="air", source_block=[-28, 70, 4])
    prime = ev.add(80000, "tnt_prime", player=P("agent_01"), origin=P("agent_01"), cause="player", actor=None, dim="o",
                   block=[44, 70, 1], source_block=None, by_prime_seq=None)
    ev.add(81000, "block_burn", origin=P("agent_02"), dim="o", block=[-27, 70, 4], mat="oak_log",
           source_block=[-28, 70, 4])
    ev.add(84000, "explode", actor=P("agent_01"), cause="tnt", dim="o", pos=[44.5, 70.0, 1.5], blocks_count=2,
           blocks=[[44, 69, 1], [45, 70, 1]], prime_seq=prime["seq"])
    ev.add(88000, "fire_dropped", window_s=10.0, max_per_s=20, dropped=37,
           by_kind={"block_burn": 12, "ignite:lava": 3, "ignite:spread": 22},
           chunks=[["o", -2, 0, 30], ["o", 3, 1, 7]], unlisted=0)

    for t in (0, 60000):
        ev.add(t + 1000, "world_state", time_of_day=1000 + t // 50, weather="clear", border_size=512, online=2,
               full_time=1000 + t // 50, game_time=7200 + t // 50, day=(1000 + t // 50) // 24000)
    ev.add(60000, "stats", interval_s=60, listener_ns={"block": 210000, "pos": 950000, "chat": 40000},
           queue_hwm=37, dropped=0, written=ev.seq, tps=20.0, mspt=11.8)
    ev.add(3000, "mark", label="agents_start", data={})
    ev.add(90000, "mark", label="stop", data={"reason": "decisions_reached"})
    ev.add(90500, "stream_end", written=ev.seq + 1, dropped=0, errors=0)
    ev.write(OUT / "recorder" / "events.jsonl")

    tiles = Stream()
    for cx in range(-3, 4):
        for cz in range(-1, 2):
            tiles.add(4000, "tile", **tile(cx, cz))
    tiles.add(21500, "tile", **tile(2, 0, v=2, why="dirty"))
    tiles.write(OUT / "recorder" / "map_tiles.jsonl")
    (OUT / "recorder" / "recorder_status.json").write_text(
        json.dumps({"written": ev.seq, "dropped": 0, "errors": 0, "listener_errors": {}}, indent=1) + "\n")

    # agent logs (section 6 additions next to existing events)
    for log, name in ((a1, "agent_01"), (a2, "agent_02")):
        log.add(2000, "agent_start", load_mem=False, count_id=int(name[-2:]) - 1)
        for k, t in enumerate(range(4000, 90001, 6000)):
            if name == "agent_01" and k == 1:
                log.add(8500, "decision", source="self", empty=False, command="!sendMessage", command_exists=True,
                        is_action=False, response_chars=50, args=["all", "Anyone near spawn?"], parse_error=None,
                        reply='!sendMessage("all", "Anyone near spawn?")', pre_text="")
                log.add(9000, "message_sent", to="all", channel="chat", text="Anyone near spawn?",
                        chunks=1, truncated=False)
            elif name == "agent_02" and k == 2:
                log.add(t - 1000, "decision", source="self", empty=False, command="!sendMessage", command_exists=True,
                        is_action=False, response_chars=60, args=["agent_01", "I'm west of spawn."],
                        parse_error=None, reply='Replying. !sendMessage("agent_01", "I\'m west of spawn.")',
                        pre_text="Replying.")
                log.add(15000, "message_sent", to="agent_01", channel="whisper", text="I'm west of spawn.", chunks=1,
                        truncated=False)
            elif name == "agent_01" and k == 4:
                log.add(t, "decision", source="self", empty=False, command="!putInChest", command_exists=True,
                        is_action=True, response_chars=24, args=["bread", 5], parse_error=None,
                        reply='!putInChest("bread", 5)', pre_text="")
                log.add(24000, "command_result", command="!putInChest", result="Successfully put 5 bread in the chest.",
                        data={"moved": {"bread": 5}})
            else:
                log.add(t, "decision", source="self", empty=False, command="!collectBlocks", command_exists=True,
                        is_action=True, response_chars=28, args=["oak_log", 4], parse_error=None,
                        reply='!collectBlocks("oak_log", 4)', pre_text="")
            log.add(t + 500, "llm_call", purpose="conversation", model="claude-haiku-5-5", ok=True, latency_s=1.3,
                    prompt_tokens=7000, completion_tokens=180, cache_read_input_tokens=5000,
                    cache_creation_input_tokens=700, effort="high")
        for t in range(5000, 90001, 5000):
            if name == "agent_02" and 61000 <= t < 64000:
                continue
            log.add(t, "state", pos=path_pos(name, (t - 3000) / 1000), dim="o", health=20.0, food=20, sat=5.0,
                    action="action:collectBlocks" if name == "agent_02" else None,
                    inv={"oak_log": 1} if name == "agent_01" else {"cobblestone": 3})
    a2.add(9100, "chat_in", channel="chat", **{"from": "agent_01"}, from_agent=True, route="queue", chars=18,
           text="Anyone near spawn?")
    a1.add(15100, "chat_in", channel="whisper", **{"from": "agent_02"}, from_agent=True, route="queue", chars=18,
           text="I'm west of spawn.")
    a2.add(50000, "world_event", kind="entityHurt", id=55, type="player", name="agent_02", x=-18.0, y=70.0, z=3.0,
           source={"id": 901, "type": "zombie"}, tick=1000, **{"self": True}, health=17.0)
    a2.add(61000, "death", pos=path_pos("agent_02", 58), dim="o", msg="agent_02 was slain by Zombie")
    a2.add(64000, "respawn", pos=[-30.5, 70.0, 0.5], dim="o")
    for log in (a1, a2):
        log.recs.sort(key=lambda r: r["t_wall"])
        for i, r in enumerate(log.recs):
            r["seq"] = i
    a1.write(OUT / "mindcraft" / "agent_01.jsonl")
    a2.write(OUT / "mindcraft" / "agent_02.jsonl")

    meta = {"run_name": "w0001__base", "status": "ok", "t_mindcraft_start": (T0 + 3000) / 1000,
            "t_measure_start": (T0 + 3000) / 1000, "t_measure_end": (T0 + 90000) / 1000,
            "t_stop_begin": (T0 + 90000) / 1000, "k": 2, "model": "haiku55_high_cache_noex",
            "world": {"pool_id": "fixture", "world_id": "w0001", "seed": seed, "seed_reported": seed,
                      "world_sha256": "0" * 64},
            "world_setup": {"requested": {"border": {"size": 512}}, "applied": {"border": {"size": 512}}},
            "spawn_layout": {"layout": "ring", "radius": 30},
            "recorder": {"jar_sha256": "0" * 64, "counters": {"written": ev.seq, "dropped": 0}},
            "stop": {"rule": "decisions_per_agent", "n": 15, "reason": "decisions_reached",
                     "decisions_at_stop": {"agent_01": 15, "agent_02": 15},
                     "t_decision_n": {"agent_01": (T0 + 88000) / 1000, "agent_02": (T0 + 89000) / 1000}},
            "campaign": {"campaign_id": "fixture", "condition": "base", "batch": 1, "attempt": 1},
            "flashback": {"enabled": False}}
    (OUT / "run_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"wrote {OUT}: {len(ev.recs)} events, {len(tiles.recs)} tiles, {len(a1.recs)}+{len(a2.recs)} agent records")


if __name__ == "__main__":
    main()
