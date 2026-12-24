"""Measure the speed calibration curve of every installed Piper model and store it in
voicegen/models/calibration.json, so installed copies of VoiceGen do not measure it on first use.

Run after adding or updating a model:  python scripts/build_calibration.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from voicegen.models.piper_engine import PiperEngine  # noqa: E402

OUT = ROOT / "voicegen" / "models" / "calibration.json"


def main() -> int:
    table: dict[str, list[float]] = {}
    for onnx in sorted((ROOT / "models" / "piper").glob("*.onnx")):
        v = PiperEngine(onnx)
        lens = [len(v.synthesize(v._CALIBRATION_TEXT, length_scale=g, seed=1)) for g in v._GRID]
        rel = np.maximum.accumulate(np.array(lens, dtype=np.float64) / max(1, lens[v._GRID.index(1.0)]))
        table[f"{onnx.name}:{onnx.stat().st_size}:v1"] = [round(float(x), 4) for x in rel]
        print(onnx.name, table[f"{onnx.name}:{onnx.stat().st_size}:v1"], flush=True)
    OUT.write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
