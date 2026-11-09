"""Make an fp16 copy of an MLX 4-bit model whose non-quantized tensors are bf16 (speed-up on M1/M2, which lack native bf16).

  <venv with mlx>/bin/python -I setup/make_fp16_mlx.py <src_model_dir> <dst_model_dir>

Only bf16 tensors change (quantization scales/biases, norms, embeddings that are not quantized, etc.); the packed
4-bit weights (uint32) and any fp32 tensors are copied unchanged, so the quantization is still the same 4-bit model.
bf16 -> fp16 keeps more mantissa bits but has a smaller range (max 65504); the script refuses to write if any value
would overflow. All other files (config, tokenizer, chat template, index) are copied; config dtype fields are set to
float16. The source folder is only read. Measured 2026-11-08 on the M1 Max (mlx-lm, Qwen3.6-35B-A3B MLX-4bit, real
Mindcraft prompt): prefill 776 -> 1039 tok/s at step 2048, decode 71 -> 73 tok/s, identical greedy output.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import mlx.core as mx

FP16_MAX = 65504.0


def set_dtype_fields(obj):
    if isinstance(obj, dict):
        return {k: ("float16" if k in ("torch_dtype", "dtype") and v == "bfloat16" else set_dtype_fields(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [set_dtype_fields(v) for v in obj]
    return obj


def main() -> int:
    src, dst = Path(sys.argv[1]).expanduser(), Path(sys.argv[2]).expanduser()
    if dst.exists() and any(dst.iterdir()):
        print(f"✗ {dst} exists and is not empty; pick another folder (nothing is overwritten)")
        return 1
    dst.mkdir(parents=True, exist_ok=True)
    shards = sorted(src.glob("*.safetensors"))
    report = {"src": str(src), "dst": str(dst), "shards": [], "converted_tensors": 0, "unchanged_tensors": 0}
    t0 = time.time()
    for sh in shards:
        arrays, meta = mx.load(str(sh), return_metadata=True)
        out, n_conv = {}, 0
        for k, v in arrays.items():
            if v.dtype == mx.bfloat16:
                m = mx.max(mx.abs(v.astype(mx.float32))).item()
                if m >= FP16_MAX:
                    print(f"✗ {sh.name}:{k} has |value| {m} >= fp16 max; aborting before writing this shard")
                    return 2
                out[k] = v.astype(mx.float16)
                n_conv += 1
            else:
                out[k] = v
        mx.save_safetensors(str(dst / sh.name), out, metadata=meta)
        report["shards"].append({"file": sh.name, "tensors": len(arrays), "converted": n_conv})
        report["converted_tensors"] += n_conv
        report["unchanged_tensors"] += len(arrays) - n_conv
        print(f"  {sh.name}: {n_conv}/{len(arrays)} tensors bf16 -> fp16 ({time.time() - t0:.0f}s)", flush=True)
        del arrays, out
        mx.clear_cache()
    for f in src.iterdir():
        if f.is_file() and f.suffix != ".safetensors":
            if f.name == "config.json":
                (dst / f.name).write_text(json.dumps(set_dtype_fields(json.loads(f.read_text())), indent=2) + "\n")
            else:
                shutil.copy2(f, dst / f.name)
    report["seconds"] = round(time.time() - t0, 1)
    (dst / "fp16_conversion.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"✓ wrote {dst} in {report['seconds']}s ({report['converted_tensors']} tensors converted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
