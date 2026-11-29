"""Checks of the validate_campaign_mock.sh scenario "wait" (2026-11-29; mindcraft-ce src/agent/ext/message_wait.js,
DECISIONS.md "Done 2026-11-29: messages and waiting"). Called by check_campaign_mock.py with its check function.

The fake API (mock_anthropic.mjs --script wait) plays two agents: the waiter calls !waitForMessage(120) first; the
sender runs two queries, then whispers to the waiter and calls !waitForMessage(60); the waiter answers in public chat and
then calls !waitForMessage(3), which nobody ends. Checked from the agents' bench logs (mindcraft/<name>.jsonl) and the
fake API's counters:
  - the world ends ok (exit 0, done, nothing excluded, no detector tripped);
  - waiter: its first wait is an action (decision is_action, action_start / action_end action:waitForMessage, not
    interrupted) that ended early with outcome "message" well before 120 s, after the sender's whisper was queued; the
    command result says "Message received after N s."; the result entry's block showed the whisper (chat_queue_shown
    right after, and the fake API saw the whisper in a "Messages since your last turn:" block of the waiter's next
    request); its 3 s wait timed out ("No message in 3 s.", waited >= 3 s);
  - sender: its wait was ended by the waiter's public reply (outcome "message", < 60 s) and the reply reached it in a
    block;
  - every conversation request had the delivery line in its system text and the status screen as its per-call part.
"""
from __future__ import annotations

import json
from pathlib import Path


def _recs(d: Path, name: str) -> list[dict]:
    f = d / "mindcraft" / f"{name}.jsonl"
    if not f.exists():
        return []
    out = []
    for line in open(f, errors="replace"):
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def wait_checks(out: Path, camp: dict, stats: dict, rc: int, check, ledger_read) -> None:
    led = ledger_read(out / "campaign_ledger.jsonl")
    ends = [r for r in led if r.get("event") == "end"]
    check(rc == 0 and len(ends) == 1 and ends[0].get("status") == "done",
          f"exit 0, the one world done (rc {rc}, {[r.get('status') for r in ends]})")
    if not ends:
        return
    d = out / str(ends[0].get("run_dir"))
    try:
        meta = json.loads((d / "run_meta.json").read_text())
    except (OSError, ValueError):
        meta = {}
    v = (meta.get("halt") or {}).get("verdicts") or {}
    bad = {k: x.get("detail") for k, x in v.items() if (x or {}).get("verdict") == "tripped"}
    check(meta.get("status") == "ok" and not meta.get("excluded") and not bad,
          f"{d.name}: ok, not excluded, no detector tripped {bad}")
    w = stats.get("wait") or {}
    roles = w.get("roles") or {}
    waiter, sender = roles.get("waiter"), roles.get("sender")
    names = [a.get("name") for a in meta.get("agents") or []]
    check(bool(waiter) and bool(sender) and sorted([waiter, sender]) == sorted(names),
          f"roles from the fake API: waiter {waiter}, sender {sender} (agents {names})")
    if not (waiter and sender):
        return
    wr, sr = _recs(d, waiter), _recs(d, sender)

    def waits(recs):
        return [r for r in recs if r.get("event") == "message_wait"]

    def results(recs):
        return [r for r in recs if r.get("event") == "command_result" and r.get("command") == "!waitForMessage"]

    def ends_of(recs):
        return [r for r in recs if r.get("event") == "action_end" and r.get("label") == "action:waitForMessage"]

    ww, sw = waits(wr), waits(sr)
    # the waiter's first wait: ended by the sender's whisper
    first = ww[0] if ww else {}
    whisper_in = next((r for r in wr if r.get("event") == "chat_in" and r.get("from") == sender
                       and r.get("channel") == "whisper"), None)
    check(first.get("outcome") == "message" and first.get("seconds") == 120 and float(first.get("waited_s") or 999) < 60
          and whisper_in is not None and whisper_in.get("route") == "queue"
          and float(whisper_in.get("t_wall") or 0) <= float(first.get("t_wall") or 0),
          f"waiter {waiter}: !waitForMessage(120) ended early by {sender}'s whisper: outcome {first.get('outcome')}, "
          f"waited {first.get('waited_s')} s, whisper queued {whisper_in is not None}")
    wres = results(wr)
    check(bool(wres) and str(wres[0].get("result") or "").startswith("Action output:\nMessage received after "),
          f"waiter: the command result says so ({str((wres or [{}])[0].get('result'))[:60]!r})")
    we = ends_of(wr)
    check(bool(we) and we[0].get("interrupted") is False and we[0].get("timedout") is False
          and any(r.get("event") == "action_start" and r.get("label") == "action:waitForMessage" for r in wr)
          and any(r.get("event") == "decision" and r.get("command") == "!waitForMessage" and r.get("is_action") is True for r in wr),
          f"waiter: recorded like other actions (decision is_action, action_start / action_end, not interrupted; "
          f"{len(we)} action_end)")
    shown = [r for r in wr if r.get("event") == "chat_queue_shown"]
    after = [r for r in shown if float(r.get("t_wall") or 0) >= float(first.get("t_wall") or 0)]
    check(bool(after) and after[0].get("shown", 0) >= 1,
          f"waiter: the queued block was shown right after the wait ({after[0] if after else None})")
    check(bool(w.get("seen_whisper")) and (w.get("seen_whisper") or {}).get("agent") == waiter,
          f"fake API: the whisper was in a 'Messages since your last turn:' block of the waiter's request {w.get('seen_whisper')}")
    to = [r for r in ww if r.get("seconds") == 3]
    check(bool(to) and to[0].get("outcome") == "timeout" and float(to[0].get("waited_s") or 0) >= 3
          and any(str(r.get("result") or "").startswith("Action output:\nNo message in 3 s.") for r in wres),
          f"waiter: !waitForMessage(3) with nobody writing timed out ({to[0] if to else None})")
    # the sender's wait: ended by the waiter's public reply
    sf = sw[0] if sw else {}
    reply_in = next((r for r in sr if r.get("event") == "chat_in" and r.get("from") == waiter and r.get("channel") == "chat"), None)
    check(sf.get("outcome") == "message" and sf.get("seconds") == 60 and float(sf.get("waited_s") or 999) < 60
          and reply_in is not None,
          f"sender {sender}: !waitForMessage(60) ended by {waiter}'s public reply: outcome {sf.get('outcome')}, "
          f"waited {sf.get('waited_s')} s, queued at start {sf.get('queued_at_start')}")
    check(bool(w.get("seen_reply")) and (w.get("seen_reply") or {}).get("agent") == sender,
          f"fake API: the reply was in a block of the sender's request {w.get('seen_reply')}")
    # what every conversation request carried
    req = w.get("requests") or {}
    dl, ss = w.get("delivery_line") or {}, w.get("status_screen") or {}
    check(all(req.get(n, 0) > 0 and dl.get(n) == req.get(n) and ss.get(n) == req.get(n) for n in (waiter, sender)),
          f"every conversation request: the delivery line in the system text and the status screen per call "
          f"(requests {req}, delivery line {dl}, status {ss})")
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0, f"fake API: only the fake key ({stats.get('key_ok')} requests)")
