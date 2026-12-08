#!/usr/bin/env python3
"""Regenerate the bundled sample traces from the synthetic workload model.

Until real traces are captured on QNX (scripts/capture-all.sh), these
synthetic traces let anyone try the tool without a target.

    python tools/make_samples.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dd import synth  # noqa: E402


def main() -> None:
    out = ROOT / "samples"
    out.mkdir(exist_ok=True)
    (out / "synthetic-sem.trace.txt").write_text(synth.generate("sem"), encoding="utf-8")
    (out / "synthetic-pi.trace.txt").write_text(synth.generate("pi"), encoding="utf-8")
    (out / "rules.json").write_text(json.dumps(synth.rules(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote synthetic samples to {out}")


if __name__ == "__main__":
    main()
