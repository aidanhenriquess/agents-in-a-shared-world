"""Prepare the local Paper server and the pristine seeded world.

Steps (each needs an explicit flag so nothing large happens by accident):
  --download         download the Paper jar (~55 MB) and verify its sha256
  --accept-eula      write eula.txt (only pass this if YOU accept https://aka.ms/MinecraftEULA)
  --write-config     write server.properties (offline mode, bound to 127.0.0.1, fixed seed, spawn-protection 0)
  --generate-world   start Paper once to generate the seeded world (Paper also downloads the Mojang server jar
                     + libraries, ~60 MB, on first start), stop it cleanly, then MOVE the world into server/clean_world/

  python setup/prepare_server.py --download --accept-eula --write-config --generate-world
Nothing is ever deleted. If server/clean_world already exists, --generate-world refuses to run.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import CLEAN_WORLD_DIR, LIVE_DIR, WORLD_DIRS, load_config, resolve_java, sha256_file, write_json  # noqa: E402
from paper import PaperServer  # noqa: E402


def download(cfg: dict) -> None:
    import httpx
    s = cfg["server"]
    dest = LIVE_DIR / s["paper_jar"]
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    if dest.exists() and sha256_file(dest) == s["paper_sha256"]:
        print(f"✓ {dest.name} already present, sha256 ok")
        return
    if dest.exists():
        sys.exit(f"✗ {dest} exists but sha256 differs; move it aside and retry.")
    print(f"downloading {s['paper_url']} …")
    tmp = dest.with_suffix(".part")
    with httpx.stream("GET", s["paper_url"], follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
    if sha256_file(tmp) != s["paper_sha256"]:
        sys.exit(f"✗ sha256 mismatch for downloaded jar (left at {tmp})")
    tmp.rename(dest)
    print(f"✓ downloaded {dest.name} (sha256 ok)")


def write_config(cfg: dict) -> None:
    s = cfg["server"]
    props = dict(s["properties"])
    props["level-seed"] = str(s["seed"])
    props["level-name"] = "world"
    path = LIVE_DIR / "server.properties"
    if path.exists():
        backup = path.with_name(f"server.properties.bak.{int(time.time())}")
        shutil.copy2(path, backup)
        print(f"  (previous server.properties copied to {backup.name})")
    lines = ["# written by mc-capacity-bench/setup/prepare_server.py — LOCAL ONLY, never expose this server"]
    lines += [f"{k}={v}" for k, v in props.items()]
    path.write_text("\n".join(lines) + "\n")
    print(f"✓ wrote {path} (seed {props['level-seed']}, server-ip {props['server-ip']}, online-mode {props['online-mode']})")


def accept_eula() -> None:
    (LIVE_DIR / "eula.txt").write_text("# Accepted by the operator via --accept-eula (https://aka.ms/MinecraftEULA)\neula=true\n")
    print("✓ eula.txt written")


def generate_world(cfg: dict) -> None:
    s = cfg["server"]
    if CLEAN_WORLD_DIR.exists():
        sys.exit(f"✗ {CLEAN_WORLD_DIR} already exists; move it aside if you really want a new clean world.")
    for d in WORLD_DIRS:
        if (LIVE_DIR / d).exists():
            sys.exit(f"✗ {LIVE_DIR / d} already exists (leftover world). Move it aside first.")
    if not (LIVE_DIR / "eula.txt").exists():
        sys.exit("✗ eula.txt missing: run with --accept-eula first")
    java = resolve_java(cfg)
    if not java:
        sys.exit(f"✗ no Java >= {s['java_min']} found (see PRE_RUN_CHECKLIST.md)")
    print(f"starting Paper with {java} to generate the world (first start also fetches the Mojang jar + libraries)…")
    srv = PaperServer(LIVE_DIR, java, s["paper_jar"], s["xms"], s["xmx"], LIVE_DIR / "logs" / "generate_world_console.log")
    srv.start()
    if not srv.wait_ready(max(600, s["ready_timeout_s"])):
        srv.save_and_stop(s["stop_timeout_s"])
        sys.exit("✗ server did not become ready; see server/live/logs/generate_world_console.log")
    print("✓ server ready; reading spawn info and saving…")
    srv.command("seed")
    srv.command("spark tps")  # confirms bundled spark answers on the console
    time.sleep(6)
    seed_lines = [ln for ln in srv.recent if "Seed:" in ln]
    spark_ok = any("TPS from last 5s" in ln for ln in srv.recent)
    rc = srv.save_and_stop(s["stop_timeout_s"])
    print(f"  server exited with code {rc}")
    CLEAN_WORLD_DIR.mkdir(parents=True)
    for d in WORLD_DIRS:
        if (LIVE_DIR / d).exists():
            shutil.move(str(LIVE_DIR / d), str(CLEAN_WORLD_DIR / d))
    write_json(CLEAN_WORLD_DIR / "clean_world_meta.json", {
        "seed_config": s["seed"], "seed_reported": seed_lines[-1] if seed_lines else None,
        "paper_jar": s["paper_jar"], "java": java, "spark_console_ok": spark_ok, "created": time.time()})
    print(f"✓ clean world moved to {CLEAN_WORLD_DIR}  (seed line: {seed_lines[-1] if seed_lines else 'not captured'})")
    print(f"  spark answered on console: {'yes' if spark_ok else 'NO — TPS sampler will fall back to Paper tps/mspt'}")
    tune_bukkit()


def tune_bukkit() -> None:
    """All bots log in from 127.0.0.1 within seconds; Paper's default connection-throttle (4000 ms per IP) kicks them."""
    import re
    path = LIVE_DIR / "bukkit.yml"
    if not path.exists():
        print("! bukkit.yml not found (it is created on first server start); re-run with --tune-bukkit after that")
        return
    txt = path.read_text()
    new = re.sub(r"(connection-throttle:\s*)-?\d+", r"\g<1>-1", txt)
    if new != txt:
        shutil.copy2(path, path.with_name(f"bukkit.yml.bak.{int(time.time())}"))
        path.write_text(new)
    print("✓ bukkit.yml connection-throttle = -1 (bots can log in back-to-back)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--accept-eula", action="store_true")
    ap.add_argument("--write-config", action="store_true")
    ap.add_argument("--generate-world", action="store_true")
    ap.add_argument("--tune-bukkit", action="store_true", help="only re-apply the bukkit.yml connection-throttle fix")
    a = ap.parse_args()
    if not any(vars(a).values()):
        ap.print_help()
        return
    cfg = load_config()
    if a.download:
        download(cfg)
    if a.accept_eula:
        accept_eula()
    if a.write_config:
        write_config(cfg)
    if a.generate_world:
        generate_world(cfg)
    if a.tune_bukkit:
        tune_bukkit()


if __name__ == "__main__":
    main()
