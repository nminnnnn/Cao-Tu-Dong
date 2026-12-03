"""Exercise JSON -> propagation -> evaluator -> exported artifacts via the real CLI."""
import csv
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from evaluation.cuboid import Cuboid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_propagation import select_timestamp_keyframes
from propagation.methods import FrameContext


def inputs(tmp_path):
    manifest, gt = [], []
    for i in range(41):
        matrix = np.eye(4)
        matrix[0, 3] = i * 0.25
        manifest.append(dict(frame_id=f"f{i}", timestamp_us=i * 500_000,
                             global_from_lidar=matrix.tolist()))
        for obj in ("parked", "moving"):
            gt.append(asdict(Cuboid(obj, f"f{i}", 10 + (i * 0.5 if obj == "moving" else 0),
                                    0, 0, 4, 2, 1.5, 0, "global", "manual", "vehicle.car", i / 2)))
    for name, payload in (("manifest", manifest), ("gt", gt),
                          ("keyframes", [b for b in gt if b["frame_id"] in ("f0", "f40")])):
        (tmp_path / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize("benchmark", [False, True])
def test_cli_exports_comparable_predictions_and_metrics(tmp_path, benchmark):
    inputs(tmp_path)
    out = tmp_path / "run"
    command = [sys.executable, str(ROOT / "scripts/run_propagation.py"),
               "--manifest", str(tmp_path / "manifest.json"), "--gt", str(tmp_path / "gt.json"),
               "--out", str(out)]
    command += ["--benchmark"] if benchmark else ["--keyframes", str(tmp_path / "keyframes.json")]
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    rows = list(csv.DictReader((out / "summary.csv").open(encoding="utf-8")))
    assert len(rows) == (120 if benchmark else 24)
    folder = "gap-8s" if benchmark else "fixed"
    pred = json.loads((out / folder / "pred_C.json").read_text())
    assert len(pred) == 82
    assert all(b["timestamp"] is not None and b["coordinate_frame"] == "global" for b in pred)
    c = next(r for r in rows if r["method"] == "C" and r["group"] == "moving"
             and r["level"] == "strict" and (not benchmark or r["gap_s"] == "8.0"))
    assert int(c["n_auto_ok"]) == (37 if benchmark else 39)
    meta = json.loads((out / "meta.json").read_text())
    assert meta["benchmark"] == benchmark and meta["git_commit"]
    assert meta["seconds"] >= 0
    # A rerun must not overwrite predictions or human-corrected output.
    again = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    assert again.returncode != 0 and "already exists" in again.stderr


def test_budget_uses_elapsed_time_across_missing_annotations():
    frames = [FrameContext(str(i), i * 0.5, np.eye(4)) for i in range(9)]
    gt = [Cuboid("car", str(i), 0, 0, 0, 4, 2, 1.5, 0, "global", "manual", timestamp=i * 0.5)
          for i in (0, 1, 6, 8)]
    selected = select_timestamp_keyframes(gt, frames, 2)
    assert [b.frame_id for b in selected["car"]] == ["0", "6", "8"]


def test_half_second_budget_keeps_samples_with_real_sensor_jitter():
    times = [0, 0.499, 1.049, 1.449, 2.0]
    frames = [FrameContext(str(i), t, np.eye(4)) for i, t in enumerate(times)]
    gt = [Cuboid("car", f.frame_id, 0, 0, 0, 4, 2, 1.5, 0, "global", "manual", timestamp=f.timestamp)
          for f in frames]
    assert select_timestamp_keyframes(gt, frames, 0.5)["car"] == gt


def test_dense_reference_keeps_every_annotation_despite_timestamp_phase_drift():
    times = [0, 0.4, 0.8, 1.2, 1.6, 2.1, 2.6]
    frames = [FrameContext(str(i), t, np.eye(4)) for i, t in enumerate(times)]
    gt = [Cuboid("car", f.frame_id, 0, 0, 0, 4, 2, 1.5, 0, "global", "manual", timestamp=f.timestamp)
          for f in frames]
    assert select_timestamp_keyframes(gt, frames, 0.5, frame_period_s=0.5)["car"] == gt
