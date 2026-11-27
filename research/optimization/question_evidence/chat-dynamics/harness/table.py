#!/usr/bin/env python3
"""Markdown table of metrics.json across runs. usage: table.py RUN_DIR ..."""
import json, sys
from pathlib import Path
rows = []
for r in sys.argv[1:]:
    p = Path(r) / 'metrics.json'
    if p.exists():
        m = json.loads(p.read_text()); m['label'] = Path(r).name; rows.append(m)
cols = [
    ('run', lambda m: m['label']),
    ('LLM req/min', lambda m: m['llm_requests_per_min']),
    ('chat-started req/min', lambda m: m['chat_triggered_requests_per_min']),
    ('aborted share', lambda m: f"{m['aborted_share']:.0%}"),
    ('wasted compute', lambda m: f"{m['wasted_work_share']:.0%}"),
    ('p50 latency s', lambda m: m['p50_latency_s']),
    ('decisions/agent/min', lambda m: m['decisions_per_agent_min']),
    ('play decisions/agent/min', lambda m: m['play_decisions_per_agent_min']),
    ('chat msgs/min (agents)', lambda m: m['agent_msgs_per_min']),
    ('longest reply chain', lambda m: m['chain_replies_max']),
    ('chains >=3 replies /min', lambda m: m['chains_ge3_per_min']),
    ('aware p50 s human/agent (all recipients)', lambda m: f"{m['aware_all_p50_s']['human']} / {m['aware_all_p50_s']['agent']}"),
    ('aware p50 s human/agent (named recipient)', lambda m: f"{m['aware_target_p50_s']['human']} / {m['aware_target_p50_s']['agent']}"),
    ('reply rate human/agent', lambda m: f"{m['reply_rate_by_target']['human']} / {m['reply_rate_by_target']['agent']}"),
    ('self-prompt stops', lambda m: m['self_prompt_stops_no_cmd']),
    ('memory-summary req/min', lambda m: m['memory_summary_per_min']),
]
print('| ' + ' | '.join(c[0] for c in cols) + ' |')
print('|' + '---|' * len(cols))
for m in rows:
    print('| ' + ' | '.join(str(c[1](m)) for c in cols) + ' |')
