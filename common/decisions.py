"""Count agents' decisions while a run is going, by reading the new complete lines of mindcraft/agent_*.jsonl.

Used by stage_w/run_world.py (stop after N decisions per agent) and the overnight kit's campaign guard.

Agent log files are mindcraft/<agent name>.jsonl: agent_01.jsonl ... with the bench's default names, or the drawn
names (Emily.jsonl, ...; common/agent_names.py) in a campaign that uses common/names.json. Every *.jsonl file of the
folder is read except mindcraft_main.jsonl (the Mindcraft main process: agent_process_exit / _restart, no decisions).

  tailer = DecisionTailer(run_dir / "mindcraft", rule="non_empty")
  tailer.poll()                      # reads only what was appended since the last poll; never a partial last line
  tailer.counts                      # {"agent_01": 12, ...}
  tailer.t_reached(500)              # {"agent_01": <t_wall of its 500th counted decision>, ...}
  tailer.all_reached(["agent_01", "agent_02"], 500)

Counting rules (the `count` field of a campaign's `stop`, INTERFACES.md section 8):
- non_empty (default): `decision` events without `"empty": true`. This is the "used" decisions of
  analysis/summarize.py (replies the agent acted on; an empty decision is a reply Mindcraft discarded).
- all: every `decision` event.
- command: non-empty decisions whose `command` is a non-empty string (the reply named a command).

The agent is the record's `agent` field (else the file name). Agent `seq` restarts with the agent process
(INTERFACES.md change 6), so nothing here relies on it. Files that shrink (replaced) are read again from the start.
Lines that are not JSON are skipped and counted in `bad_lines`.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

RULES = ("non_empty", "all", "command")


def counts_as_decision(rec: dict, rule: str = "non_empty") -> bool:
    """Does this agent-log record count as a decision under `rule`?"""
    if not isinstance(rec, dict) or rec.get("event") != "decision":
        return False
    if rule == "all":
        return True
    if rec.get("empty"):
        return False
    if rule == "non_empty":
        return True
    if rule == "command":
        cmd = rec.get("command")
        return isinstance(cmd, str) and cmd.strip() != ""
    raise ValueError(f"unknown decision rule {rule!r} (one of {', '.join(RULES)})")


class DecisionTailer:
    def __init__(self, log_dir: Path, rule: str = "non_empty", pattern: str = "*.jsonl",
                 exclude: tuple[str, ...] = ("mindcraft_main.jsonl",)):
        if rule not in RULES:
            raise ValueError(f"unknown decision rule {rule!r} (one of {', '.join(RULES)})")
        self.log_dir = Path(log_dir)
        self.rule = rule
        self.pattern = pattern
        self.exclude = set(exclude or ())
        self._offsets: dict[str, int] = {}
        self._partial: dict[str, bytes] = {}
        self.counts: dict[str, int] = {}
        self.times: dict[str, list[float]] = {}     # t_wall of every counted decision, per agent, in file order
        self.seen_at: dict[str, list[float]] = {}   # host time when each was read (for the runner's own record)
        self.bad_lines = 0
        self.lines_read = 0

    def poll(self) -> dict[str, int]:
        """Read every complete line appended since the last poll. Returns the counts."""
        if not self.log_dir.is_dir():
            return self.counts
        now = time.time()
        for f in sorted(self.log_dir.glob(self.pattern)):
            if f.name in self.exclude or not f.is_file():
                continue
            key = str(f)
            try:
                size = f.stat().st_size
            except OSError:
                continue
            off = self._offsets.get(key, 0)
            if size < off:   # replaced or truncated: start over for this file
                self._forget_file(f)
                off = 0
            if size == off:
                continue
            try:
                with open(f, "rb") as fh:
                    fh.seek(off)
                    data = fh.read(size - off)
            except OSError:
                continue
            self._offsets[key] = off + len(data)
            buf = self._partial.pop(key, b"") + data
            lines = buf.split(b"\n")
            tail = lines.pop()          # b"" if the data ended with a newline, else an incomplete line
            if tail:
                self._partial[key] = tail
            for raw in lines:
                if not raw.strip():
                    continue
                self.lines_read += 1
                if b'"decision"' not in raw:
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    self.bad_lines += 1
                    continue
                if not counts_as_decision(rec, self.rule):
                    continue
                agent = rec.get("agent") or f.stem
                self.counts[agent] = self.counts.get(agent, 0) + 1
                t = rec.get("t_wall")
                self.times.setdefault(agent, []).append(float(t) if isinstance(t, (int, float)) else now)
                self.seen_at.setdefault(agent, []).append(now)
        return self.counts

    def _forget_file(self, f: Path) -> None:
        """A file that shrank is re-read from the start; its earlier counts are dropped (agent from file name)."""
        key = str(f)
        self._offsets.pop(key, None)
        self._partial.pop(key, None)
        agent = f.stem
        self.counts.pop(agent, None)
        self.times.pop(agent, None)
        self.seen_at.pop(agent, None)

    def count(self, agent: str) -> int:
        return self.counts.get(agent, 0)

    def t_reached(self, n: int) -> dict[str, float]:
        """{agent: t_wall of its n-th counted decision} for the agents that have reached n."""
        return {a: ts[n - 1] for a, ts in self.times.items() if n >= 1 and len(ts) >= n}

    def seen_reached(self, n: int) -> dict[str, float]:
        """{agent: host time when the runner read its n-th counted decision}."""
        return {a: ts[n - 1] for a, ts in self.seen_at.items() if n >= 1 and len(ts) >= n}

    def all_reached(self, agents: list[str], n: int) -> bool:
        return bool(agents) and all(self.counts.get(a, 0) >= n for a in agents)

    def min_count(self, agents: list[str]) -> int:
        return min((self.counts.get(a, 0) for a in agents), default=0)
