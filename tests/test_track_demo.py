"""Real CLI integration, including offline payload, CVAT geometry and keyframe edits."""
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
import pytest
from pyquaternion import Quaternion

from evaluation.cuboid import Cuboid
from propagation.geometry import Pose
from propagation.review_io import load_review_predictions

ROOT = Path(__file__).resolve().parents[1]


def synthetic_run(tmp_path):
    data = tmp_path / "data"
    tables = data / "v1.0-mini"
    tables.mkdir(parents=True)
    run = tmp_path / "source"
    run.mkdir()
    frames, gt, sample_data, poses = [], [], [], []
    for i in range(5):
        pose = Pose((i, 0, 0), tuple(Quaternion(axis=[0, 0, 1], radians=i * 0.1)))
        relative = f"lidar-{i}.bin"
        np.array([[10, 0, 0, 1, 0], [11, 0, 0, 2, 0]], dtype="<f4").tofile(data / relative)
        frames.append(dict(frame_id=f"f{i}", timestamp_us=i * 500_000, lidar_token=f"l{i}",
                           lidar_path=relative, points=2, global_from_lidar=pose.matrix().tolist()))
        gt.append(Cuboid("car", f"f{i}", 10 + i, 0, 0, 4, 2, 1.5, 0,
                         "global", "manual", "vehicle.car", i / 2))
        sample_data.append(dict(token=f"l{i}", sample_token=f"f{i}", ego_pose_token=f"p{i}"))
        poses.append(dict(token=f"p{i}", timestamp=i * 500_000,
                          translation=list(pose.translation), rotation=list(pose.rotation)))
    payloads = dict(manifest=frames, gt=[asdict(b) for b in gt],
                    pred_a=[asdict(replace(b, source="copy_box")) for b in gt[1:]],
                    pred_b=[asdict(replace(b, source="ego_pose")) for b in gt[1:]],
                    keyframes={"car": ["f0"]},
                    meta=dict(scene="synthetic", dataset="v1.0-mini", sample_range=[0, 4]))
    for name, value in payloads.items():
        (run / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    (tables / "sample_data.json").write_text(json.dumps(sample_data), encoding="utf-8")
    (tables / "ego_pose.json").write_text(json.dumps(poses), encoding="utf-8")
    return run, data, frames


def invoke(run, data, out, *selection):
    result = subprocess.run([sys.executable, str(ROOT / "scripts/run_track_demo.py"),
                             "--run", str(run), "--data", str(data), "--out", str(out), *selection],
                            cwd=ROOT, text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_track_handoff_covers_bev_export_and_recomputation(tmp_path):
    run, data, frames = synthetic_run(tmp_path)
    original_hash = hashlib.sha256((run / "pred_b.json").read_bytes()).hexdigest()
    first, corrected = tmp_path / "initial", tmp_path / "corrected"
    invoke(run, data, first, "--gap", "1")
    report = json.loads((first / "handoff.json").read_text())
    assert report["n_frames"] == 5 and report["n_keyframes"] == 3
    assert report["selection"] == "sampled_GT_for_benchmark"
    assert all(check["frames_checked"] == 5 and check["pcd_points_checked"] == 10
               and not check["cvat_import_verified"] for check in report["exports"].values())
    html = (first / "bev.html").read_text(encoding="utf-8")
    payload = json.loads(re.search(r'<script id="dataset" type="application/json">(.*?)</script>', html).group(1))
    assert len(payload["frames"]) == 5 and "__BEV_DATA__" not in html
    assert [f["keyframe"] for f in payload["frames"]] == [True, False, True, False, True]
    assert all(set(f["boxes"]) == {"GT", "A", "B", "baseline", "C"} for f in payload["frames"])
    keyframes = json.loads((first / "keyframe_boxes.json").read_text())
    keyframes[1]["center_x"] = 16
    edited = tmp_path / "edited.json"
    edited.write_text(json.dumps(keyframes), encoding="utf-8")
    invoke(run, data, corrected, "--keyframes", str(edited))
    _, _, before = load_review_predictions(first / "propagation/fixed", frames)
    _, _, after = load_review_predictions(corrected / "propagation/fixed", frames)
    assert before["C"]["car", "f1"].center_x == 11
    assert payload["meta"]["c_algorithm"] == "pchip_template"
    assert "C" in payload["frames"][1]["confidence"]
    assert after["C"]["car", "f2"].center_x == 16
    assert after["C"]["car", "f1"] != before["C"]["car", "f1"]
    assert after["C"]["car", "f3"] != before["C"]["car", "f3"]
    assert after["C"]["car", "f0"] == before["C"]["car", "f0"]
    assert after["C"]["car", "f4"] == before["C"]["car", "f4"]
    assert hashlib.sha256((run / "pred_b.json").read_bytes()).hexdigest() == original_hash
    assert json.loads((corrected / "handoff.json").read_text())["selection"] == "provided_manual_keyframes"
    bad_frames = [dict(f) for f in frames]
    bad_frames[1]["global_from_lidar"] = np.eye(4).tolist()
    with pytest.raises(ValueError, match="sensor metadata"):
        load_review_predictions(first / "propagation/fixed", bad_frames)
    # Reject truncated predictions rather than silently falling back to GT.
    file = first / "propagation/fixed/pred_C.json"
    file.write_text(json.dumps(json.loads(file.read_text())[1:]), encoding="utf-8")
    with pytest.raises(ValueError, match="prediction IDs"):
        load_review_predictions(first / "propagation/fixed", frames)


def test_legacy_bev_and_cvat_remain_usable(tmp_path):
    run, data, _ = synthetic_run(tmp_path)
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_bev import make_demo
    from cvat.export_track import export_track
    html = make_demo(data, run)
    assert html.exists()
    out = tmp_path / "legacy-cvat"
    export_track(run, data, out)
    assert (out / "pred_b.zip").exists() and (out / "pointcloud.zip").exists()
