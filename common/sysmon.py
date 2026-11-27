"""System stats sampler (no sudo). Writes one CSV row every `interval` seconds.

Columns: t_wall, mem_total_gb, mem_used_gb, mem_available_gb, mem_wired_gb, mem_compressed_gb,
swap_used_gb, pressure_level (1 normal / 2 warning / 4 critical), pressure_name, cpu_pct,
rss_lmstudio_gb, rss_java_gb, rss_node_gb, n_node_procs, gpu_util_pct
(gpu_util_pct: the GPU's "Device Utilization %" from ioreg, added 2026-11-10; runs before that don't have it)

Usable as a thread (SysMon(path).start() / .stop()) or standalone:
    python common/sysmon.py out.csv --interval 5
"""
from __future__ import annotations

import csv
import re
import subprocess
import threading
import time
from pathlib import Path

import psutil

GB = 1024 ** 3
PRESSURE_NAMES = {1: "normal", 2: "warning", 4: "critical"}
FIELDS = ["t_wall", "mem_total_gb", "mem_used_gb", "mem_available_gb", "mem_wired_gb", "mem_compressed_gb",
          "swap_used_gb", "pressure_level", "pressure_name", "cpu_pct",
          "rss_lmstudio_gb", "rss_java_gb", "rss_node_gb", "n_node_procs", "gpu_util_pct"]


def _pressure_level() -> int | None:
    try:
        out = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                             capture_output=True, text=True, timeout=3).stdout.strip()
        return int(out)
    except Exception:
        return None


def _compressed_gb() -> float | None:
    try:
        out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=3).stdout
        page = int(re.search(r"page size of (\d+) bytes", out).group(1))
        pages = int(re.search(r"Pages occupied by compressor:\s+(\d+)", out).group(1))
        return pages * page / GB
    except Exception:
        return None


def _gpu_util_pct() -> int | None:
    """Apple GPU busy %, as macOS reports it to Activity Monitor (no sudo)."""
    try:
        out = subprocess.run(["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"],
                             capture_output=True, text=True, timeout=3).stdout
        return int(re.search(r'"Device Utilization %"=(\d+)', out).group(1))
    except Exception:
        return None


def _group_rss() -> tuple[float, float, float, int]:
    lm = java = node = 0
    n_node = 0
    for p in psutil.process_iter(["name", "cmdline", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or []).lower()
            rss = p.info["memory_info"].rss if p.info["memory_info"] else 0
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        if "lm studio" in name or "lmstudio" in name or "lm studio" in cmd or "llmworker" in name or ".lmstudio" in cmd:
            lm += rss
        elif name.startswith("java") or "paper-" in cmd:
            java += rss
        elif name == "node" and ("main.js" in cmd or "init_agent.js" in cmd):
            node += rss
            n_node += 1
    return lm / GB, java / GB, node / GB, n_node


def sample() -> dict:
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    lvl = _pressure_level()
    lm, java, node, n_node = _group_rss()
    return {
        "t_wall": round(time.time(), 3),
        "mem_total_gb": round(vm.total / GB, 3),
        "mem_used_gb": round(vm.used / GB, 3),
        "mem_available_gb": round(vm.available / GB, 3),
        "mem_wired_gb": round(getattr(vm, "wired", 0) / GB, 3),
        "mem_compressed_gb": None if (c := _compressed_gb()) is None else round(c, 3),
        "swap_used_gb": round(sw.used / GB, 3),
        "pressure_level": lvl,
        "pressure_name": PRESSURE_NAMES.get(lvl, "unknown"),
        "cpu_pct": psutil.cpu_percent(interval=None),
        "rss_lmstudio_gb": round(lm, 3),
        "rss_java_gb": round(java, 3),
        "rss_node_gb": round(node, 3),
        "n_node_procs": n_node,
        "gpu_util_pct": _gpu_util_pct(),
    }


class SysMon(threading.Thread):
    def __init__(self, out_csv: Path, interval: float = 5.0):
        super().__init__(daemon=True)
        self.out_csv = Path(out_csv)
        self.interval = interval
        self._halt = threading.Event()

    def run(self) -> None:
        psutil.cpu_percent(interval=None)  # prime
        new = not self.out_csv.exists()
        with open(self.out_csv, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            if new:
                w.writeheader()
            while not self._halt.is_set():
                try:
                    w.writerow(sample())
                    f.flush()
                except Exception as e:  # noqa: BLE001
                    print(f"[sysmon] sample failed: {e}")
                self._halt.wait(self.interval)

    def stop(self) -> None:
        self._halt.set()


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("out_csv")
    ap.add_argument("--interval", type=float, default=5.0)
    a = ap.parse_args()
    m = SysMon(Path(a.out_csv), a.interval)
    m.start()
    print(f"sampling every {a.interval}s -> {a.out_csv} (Ctrl-C to stop)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        m.stop()
