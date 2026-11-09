"""Read-only readiness check. Changes nothing, downloads nothing. Run it any time:

  python setup/preflight.py            # everything
  python setup/preflight.py --model qwen36   # also check that model is loaded in LM Studio
"""
from __future__ import annotations

import argparse
import shutil
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import (CLEAN_WORLD_DIR, LIVE_DIR, PROFILES_DIR, ROOT, git_commit, lms_bin, lms_ps_json, lmstudio_models,  # noqa: E402
                      load_config, node_version, on_ac_power, resolve_java, sha256_file, version_tuple)

OK, BAD, WARN = "✓", "✗", "!"


def port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    cfg = load_config()
    res: list[tuple[str, str, str]] = []

    def add(state, item, detail=""):
        res.append((state, item, detail))

    # machine
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    need = sum(m["approx_download_gb"] for m in cfg["models"].values()) + 5
    add(OK if free_gb > need + 15 else (WARN if free_gb > need else BAD), "disk free",
        f"{free_gb:.0f} GB free; models+deps need ~{need:.0f} GB, plus room for swap/worlds (want ≥ {need + 15:.0f})")
    try:
        import psutil
        sw = psutil.swap_memory().used / 1e9
        lim = cfg["targets"].get("max_swap_at_start_gb", 1.0)
        add(OK if sw <= lim else WARN, "swap in use now",
            f"{sw:.1f} GB" + ("" if sw <= lim else " — restart the Mac and close heavy apps (browsers) before real runs"))
    except ImportError:
        pass
    ac = on_ac_power()
    add(OK if ac else WARN, "power", "on AC" if ac else "on battery / unknown — plug in for runs")

    # toolchain
    nv = node_version()
    add(OK if nv and nv.startswith("22.") and version_tuple(nv) >= version_tuple(cfg["mindcraft"]["node_min"]) else BAD,
        "node", f"v{nv} (need 22.x ≥ {cfg['mindcraft']['node_min']})")
    java = resolve_java(cfg)
    add(OK if java else BAD, "java", java or f"no Java ≥ {cfg['server']['java_min']} (default /usr/bin/java here is an old x86 Java 8)")
    try:
        import httpx, psutil  # noqa: F401, E401
        add(OK, "python deps", "httpx, psutil importable")
    except ImportError as e:
        add(BAD, "python deps", f"{e} — create the venv (see checklist)")

    # LM Studio
    lb = lms_bin()
    add(OK if lb else BAD, "lms CLI", lb or "not found (install LM Studio, open it once, then run `~/.lmstudio/bin/lms bootstrap`)")
    snap = lmstudio_models(cfg["lmstudio"]["base_url"])
    om = snap.get("openai_models")
    ids = [m.get("id") for m in om.get("data", [])] if isinstance(om, dict) and "data" in om else []
    add(OK if ids else WARN, "LM Studio server", f"{len(ids)} models listed at {cfg['lmstudio']['base_url']}" if ids else "not reachable (start with `lms server start`)")
    if a.model:
        ident = cfg["models"][a.model]["identifier"]
        add(OK if ident in ids else BAD, f"model '{ident}' loaded", "" if ident in ids else "not listed")
        want = cfg["models"][a.model].get("lms_path")
        if ident in ids and want:
            got = (lms_ps_json(ident) or {}).get("path")
            add(OK if got == want else BAD, f"'{ident}' loaded from the right files", got or "unknown")
        others = [m["identifier"] for k, m in cfg["models"].items() if k != a.model and m["identifier"] in ids]
        add(OK if not others else BAD, "only one bench model loaded", ", ".join(others))
    rec = cfg["lmstudio"].get("concurrency_setting_as_recorded", "")
    add(WARN if rec.startswith("FILL IN") else OK, "concurrency setting recorded in config", rec[:80])

    # Mindcraft
    md = ROOT / cfg["mindcraft"]["dir"]
    head = git_commit(md) if md.exists() else None
    add(OK if head == cfg["mindcraft"]["commit"] else BAD, "mindcraft-ce at pinned commit", head or "not cloned (setup/install_mindcraft.sh)")
    add(OK if (md / "src/bench/bench_log.js").exists() else BAD, "bench patch applied")
    add(OK if (md / "node_modules").exists() else BAD, "mindcraft node_modules", "" if (md / "node_modules").exists() else "npm ci not run")
    for key in cfg["models"]:
        n = len(list((PROFILES_DIR / key).glob("agent_*.json")))
        add(OK if n >= cfg["mindcraft"]["max_agents"] else BAD, f"profiles/{key}", f"{n} agent profiles")

    # server
    jar = LIVE_DIR / cfg["server"]["paper_jar"]
    add(OK if jar.exists() and sha256_file(jar) == cfg["server"]["paper_sha256"] else BAD, "Paper jar", str(jar.name))
    add(OK if (LIVE_DIR / "eula.txt").exists() else BAD, "eula.txt")
    sp = LIVE_DIR / "server.properties"
    props = sp.read_text() if sp.exists() else ""
    add(OK if "online-mode=false" in props and "server-ip=127.0.0.1" in props else BAD, "server.properties (offline, localhost)")
    add(OK if (CLEAN_WORLD_DIR / "world").exists() else BAD, "clean seeded world")
    bk = LIVE_DIR / "bukkit.yml"
    bk_ok = bk.exists() and "connection-throttle: -1" in bk.read_text()
    add(OK if bk_ok else BAD, "bukkit.yml connection-throttle -1", "" if bk_ok else "run setup/prepare_server.py --tune-bukkit (after first server start)")

    # templates + ports
    for key in cfg["models"]:
        n = len(list((ROOT / "stage_a" / "templates" / key).glob("*.json")))
        add(OK if n >= 3 else WARN, f"Stage A templates ({key})", f"{n} captured prompts (need 3-5; capture step)")
    for port in (int(cfg["server"]["properties"]["server-port"]), int(cfg["mindcraft"]["mindserver_port"])):
        add(OK if port_free(port) else BAD, f"port {port} free")

    w = max(len(i) for _, i, _ in res)
    for s, i, d in res:
        print(f" {s} {i.ljust(w)}  {d}")
    bad = sum(1 for s, _, _ in res if s == BAD)
    print(f"\n{bad} blocking item(s)." if bad else "\nall blocking checks pass.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
