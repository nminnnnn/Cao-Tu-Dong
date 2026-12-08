"""Prepare one T02 track for propagation, BEV review and CVAT export."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
from nuscenes.utils.data_classes import LidarPointCloud
from pyquaternion import Quaternion
from scipy.spatial.transform import Rotation

from run_eval import ROOT, git_commit, load_boxes
from run_propagation import load_manifest, select_timestamp_keyframes
from build_bev import make_demo
from cvat.export_track import export_track
from evaluation.cuboid import index_boxes
from evaluation.scoring import DEFAULT_CONFIG, EvalConfig
from propagation.methods import METHODS
from propagation.review_io import load_review_predictions


def verify_cvat_export(run: Path, data: Path, predictions: Path, exported: Path, method: str) -> dict:
    """Check exported PCD XYZ and reconstruct annotation poses in global coordinates."""
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    start, end = meta["sample_range"]
    frames = manifest[start:end + 1]
    target, _, layers = load_review_predictions(predictions, frames)
    with (exported / "frames.csv").open(encoding="utf-8") as file:
        mapping = list(csv.DictReader(file))
    with ZipFile(exported / f"pred_{method.lower()}.zip") as file:
        items = json.loads(file.read("annotations/default.json"))["items"]
    if len(mapping) != len(frames) or len(items) != len(frames):
        raise ValueError("CVAT output does not cover the full segment")
    max_center_error = max_rotation_error = 0.0
    total_points = 0
    with ZipFile(exported / "pointcloud.zip") as clouds:
        for i, (frame, row, item) in enumerate(zip(frames, mapping, items)):
            token = frame["frame_id"]
            box = layers[method][target, token]
            assert row["sample_token"] == token and int(row["timestamp_us"]) == frame["timestamp_us"]
            assert row["object_id"] == target and row["source"] == box.source
            assert int(row["sample"]) == start + i and int(row["cvat_frame"]) == i
            assert item["point_cloud"]["path"] == row["file"] and item["id"] == f"{i:06d}"
            header, binary = clouds.read(row["file"]).split(b"DATA binary\n", 1)
            xyz = np.frombuffer(binary, dtype="<f4").reshape(-1, 3)
            original = LidarPointCloud.from_file(str(data / frame["lidar_path"])).points[:3].T.astype("<f4")
            np.testing.assert_array_equal(xyz, original)
            assert f"POINTS {len(xyz)}".encode() in header
            assert len(item["annotations"]) == 1
            annotation = item["annotations"][0]
            assert annotation["attributes"]["object_id"] == target and annotation["attributes"]["track_id"] == 0
            matrix = np.asarray(frame["global_from_lidar"])
            center = matrix[:3, :3] @ annotation["position"] + matrix[:3, 3]
            expected_center = np.array([box.center_x, box.center_y, box.center_z])
            rotation = matrix[:3, :3] @ Rotation.from_euler("XYZ", annotation["rotation"]).as_matrix()
            expected_rotation = Quaternion(axis=[0, 0, 1], radians=box.yaw).rotation_matrix
            np.testing.assert_allclose(center, expected_center, atol=1e-8, rtol=0)
            np.testing.assert_allclose(rotation, expected_rotation, atol=1e-8, rtol=0)
            np.testing.assert_allclose(annotation["scale"], [box.dimension_length, box.dimension_width, box.dimension_height], atol=1e-9, rtol=0)
            max_center_error = max(max_center_error, float(np.max(np.abs(center - expected_center))))
            max_rotation_error = max(max_rotation_error, float(np.max(np.abs(rotation - expected_rotation))))
            total_points += len(xyz)
    return dict(frames_checked=len(frames), pcd_points_checked=total_points,
                max_center_component_error_m=max_center_error, max_rotation_matrix_error=max_rotation_error,
                cvat_import_verified=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="Original T02 run; kept unchanged")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New handoff directory")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--gap", type=float, help="Benchmark/demo only: sample keyframes from GT at this gap in seconds")
    selection.add_argument("--keyframes", type=Path, help="Full manually confirmed/edited global cuboids; must cover both boundaries")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists; choose a new run directory")
    meta = json.loads((args.run / "meta.json").read_text(encoding="utf-8"))
    manifest = json.loads((args.run / "manifest.json").read_text(encoding="utf-8"))
    start, end = meta["sample_range"]
    if not 0 <= start < end < len(manifest):
        parser.error("Invalid source sample range")
    frames = manifest[start:end + 1]
    ids = [f["frame_id"] for f in frames]
    original_keys = json.loads((args.run / "keyframes.json").read_text(encoding="utf-8"))
    if len(original_keys) != 1:
        parser.error("T02 run must identify exactly one object")
    target = next(iter(original_keys))
    gt = load_boxes(args.run / "gt.json")
    if set(index_boxes(gt)) != {(target, fid) for fid in ids}:
        parser.error("T02 GT must cover exactly this object and segment")
    if args.keyframes:
        keyframes = load_boxes(args.keyframes)
    else:
        contexts = load_manifest(args.run / "manifest.json", args.data)[start:end + 1]
        keyframes = select_timestamp_keyframes(gt, contexts, args.gap, EvalConfig.load(args.config).frame_period_s)[target]
    indexed = index_boxes(keyframes)
    if (not set(indexed) <= {(target, fid) for fid in ids}
            or not {(target, ids[0]), (target, ids[-1])} <= set(indexed)
            or any(b.source != "manual" for b in keyframes)):
        parser.error("Keyframes must be manual boxes of this track, in range, including both boundaries")
    args.out.mkdir(parents=True)
    keyfile = args.out / "keyframe_boxes.json"
    keyfile.write_text(json.dumps([asdict(b) for b in keyframes], indent=2), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "scripts/run_propagation.py"),
                    "--data", str(args.data), "--manifest", str((args.run / "manifest.json").resolve()),
                    "--sequence", meta["scene"], "--keyframes", str(keyfile),
                    "--gt", str(args.run / "gt.json"), "--config", str(args.config),
                    "--out", str(args.out / "propagation")], check=True)
    prediction_dir = args.out / "propagation/fixed"
    html = make_demo(args.data, args.run, prediction_dir, args.out / "bev.html")
    checks = {}
    for method in METHODS:
        exported = args.out / "cvat" / method
        export_track(args.run, args.data, exported, prediction_dir, method)
        checks[method] = verify_cvat_export(args.run, args.data, prediction_dir, exported, method)
    sources = ["src/propagation/template_fit.py", "src/propagation/confidence.py", "configs/confidence.json",
               "src/propagation/methods.py", "src/propagation/review_io.py", "scripts/run_track_demo.py",
               "scripts/run_propagation.py", "scripts/build_bev.py", "src/cvat/export_track.py", "demo/bev.html"]
    report = dict(sequence=meta["scene"], dataset=meta["dataset"], object_id=target,
                  sample_range=[start, end], n_frames=len(frames), frame_ids=ids,
                  n_keyframes=len(keyframes), keyframe_ids=[b.frame_id for b in sorted(keyframes, key=lambda b: b.timestamp)],
                  selection="sampled_GT_for_benchmark" if args.gap is not None else "provided_manual_keyframes",
                  target_gap_s=args.gap, source_run=str(args.run.resolve()),
                  input_keyframes=str(args.keyframes.resolve()) if args.keyframes else None,
                  keyframe_sha256=hashlib.sha256(keyfile.read_bytes()).hexdigest(),
                  git_commit=git_commit(), time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources},
                  exports=checks, visual_browser_review_verified=False)
    (args.out / "handoff.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Track handoff complete: {len(frames)} frames, {len(keyframes)} keyframes; BEV={html}")


if __name__ == "__main__":
    main()
