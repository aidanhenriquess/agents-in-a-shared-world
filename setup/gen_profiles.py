"""Generate Mindcraft profiles agent_01 … agent_NN for each model (identical except name).

  python setup/gen_profiles.py            # all models in bench.config.json
Writes profiles/<model_key>/agent_XX.json and profiles/<model_key>/profiles_meta.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import PROFILES_DIR, load_config, write_json  # noqa: E402


def main() -> None:
    cfg = load_config()
    mc, lm = cfg["mindcraft"], cfg["lmstudio"]
    for key, m in cfg["models"].items():
        out = PROFILES_DIR / key
        out.mkdir(parents=True, exist_ok=True)
        names = []
        for i in range(1, mc["max_agents"] + 1):
            name = f"{mc['agent_name_prefix']}{i:02d}"
            assert 3 <= len(name) <= 16, name
            prof = {
                "name": name,
                "model": {"api": "lmstudio", "model": m["identifier"], "url": lm["base_url"], "params": m.get("params", {})},
                "embedding": {"api": "lmstudio", "model": lm["embedding_model"], "url": lm["base_url"]},
                "modes": mc["modes"],
            }
            (out / f"{name}.json").write_text(json.dumps(prof, indent=4) + "\n")
            names.append(name)
        write_json(out / "profiles_meta.json", {"model_key": key, "identifier": m["identifier"], "agents": names,
                                                "modes": mc["modes"], "self_prompt": mc["self_prompt"]})
        print(f"✓ {len(names)} profiles -> {out}")


if __name__ == "__main__":
    main()
