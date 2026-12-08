"""Reproduce real-data propagation verification without changing raw nuScenes data."""
from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from nuscenes.nuscenes import NuScenes
from nuscenes.utils.geometry_utils import transform_matrix
from pyquaternion import Quaternion
from shapely.geometry import Polygon

from run_eval import ROOT, _write_csv, git_commit, load_boxes
from run_propagation import load_manifest
from evaluation.cuboid import index_boxes
from evaluation.geometry import bev_corners, iou_3d
from evaluation.scoring import EvalConfig
from propagation.geometry import lidar_to_global
from propagation.methods import METHODS
from propagation.nuscenes_loader import load_scene


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--scenes", nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists; choose a new directory")
    if len(set(args.scenes)) != len(args.scenes):
        parser.error("Scene names must be unique")
    nusc = NuScenes("v1.0-mini", str(args.data), verbose=False)
    cfg = EvalConfig.load()
    args.out.mkdir(parents=True)
    all_summaries, scene_rows = [], []
    for name in args.scenes:
        destination = args.out / name
        destination.mkdir()
        frames = list(load_scene(nusc, name))
        manifest, gt = [], []
        center_checks = 0
        point_count = 0
        for frame in frames:
            matrix = lidar_to_global(frame.ego_pose, frame.calibration)
            expected = (transform_matrix(frame.ego_pose.translation, Quaternion(frame.ego_pose.rotation))
                        @ transform_matrix(frame.calibration.translation, Quaternion(frame.calibration.rotation)))
            np.testing.assert_allclose(matrix, expected, atol=1e-9, rtol=0)
            points = frame.points(args.data)
            assert points.shape[0] == 4 and np.isfinite(points).all()
            point_count += points.shape[1]
            manifest.append(dict(frame_id=frame.frame_id, timestamp_us=frame.timestamp_us,
                                 lidar_token=frame.lidar_token, lidar_path=frame.lidar_path,
                                 global_from_lidar=matrix.tolist(), points=points.shape[1]))
            sample = nusc.get("sample", frame.frame_id)
            rows = {b["object_id"]: b for b in frame.boxes}
            for token in sample["anns"]:
                annotation = nusc.get("sample_annotation", token)
                reference = nusc.get_box(token)
                reference.translate(-np.array(frame.ego_pose.translation))
                reference.rotate(Quaternion(frame.ego_pose.rotation).inverse)
                reference.translate(-np.array(frame.calibration.translation))
                reference.rotate(Quaternion(frame.calibration.rotation).inverse)
                box = rows[annotation["instance_token"]]
                xyz = np.array([box[k] for k in ("center_x", "center_y", "center_z")] + [1])
                np.testing.assert_allclose((np.linalg.inv(matrix) @ xyz)[:3], reference.center, atol=1e-8, rtol=0)
                np.testing.assert_allclose(reference.wlh,
                                           [box["dimension_width"], box["dimension_length"], box["dimension_height"]])
                center_checks += 1
            gt.extend(frame.boxes)
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (destination / "scene_gt.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")
        print(f"{name}: {len(frames)} frames, {len(gt)} GT boxes; devkit and point files checked", flush=True)
        subprocess.run([sys.executable, str(ROOT / "scripts/run_propagation.py"),
                        "--data", str(args.data), "--manifest", str(destination / "manifest.json"),
                        "--gt", str(destination / "scene_gt.json"), "--sequence", name,
                        "--benchmark", "--out", str(destination / "benchmark")], check=True)
        import csv
        with (destination / "benchmark/summary.csv").open(encoding="utf-8") as file:
            scene_summaries = [dict(scene=name, **row) for row in csv.DictReader(file)]
            for row in scene_summaries:
                if float(row["gap_s"]) <= cfg.frame_period_s:
                    assert int(row["n_hand_drawn"]) == int(row["n_boxes"])
                    assert int(row["n_auto_ok"]) == 0
            all_summaries.extend(scene_summaries)
        by_frame = {f.frame_id: f for f in load_manifest(destination / "manifest.json", args.data)}
        gt_index = index_boxes(load_boxes(destination / "scene_gt.json"))
        checked, iou_checks, max_iou_delta = 0, 0, 0.0
        for run in sorted((destination / "benchmark").glob("gap-*s")):
            seeds = load_boxes(run / "keyframe_boxes.json")
            dims = {}
            for seed in sorted(seeds, key=lambda b: b.timestamp):
                dims.setdefault(seed.object_id, (seed.dimension_length, seed.dimension_width, seed.dimension_height))
            for method in METHODS:
                pred = index_boxes(load_boxes(run / f"pred_{method}.json"))
                for seed in seeds:
                    actual = pred[seed.object_id, seed.frame_id]
                    np.testing.assert_allclose([actual.center_x, actual.center_y, actual.center_z, actual.yaw],
                                               [seed.center_x, seed.center_y, seed.center_z, seed.yaw], atol=1e-9, rtol=0)
                for key, box in pred.items():
                    assert box.timestamp == by_frame[box.frame_id].timestamp
                    assert (box.dimension_length, box.dimension_width, box.dimension_height) == dims[box.object_id]
                    checked += 1
                # Independent polygon engine, covering up to 100 matched non-keyframe pairs per run/method.
                seed_keys = {(s.object_id, s.frame_id) for s in seeds}
                pairs = [(box, gt_index[key]) for key, box in pred.items() if key in gt_index and key not in seed_keys]
                for index in np.linspace(0, len(pairs) - 1, min(100, len(pairs)), dtype=int):
                    box, reference = pairs[index]
                    area = Polygon(bev_corners(box)).intersection(Polygon(bev_corners(reference))).area
                    height = max(0, min(box.center_z + box.dimension_height / 2, reference.center_z + reference.dimension_height / 2)
                                 - max(box.center_z - box.dimension_height / 2, reference.center_z - reference.dimension_height / 2))
                    inter = area * height
                    volume = lambda b: b.dimension_length * b.dimension_width * b.dimension_height
                    expected_iou = inter / (volume(box) + volume(reference) - inter)
                    delta = abs(iou_3d(box, reference) - expected_iou)
                    assert delta < 1e-7, (name, method, delta)
                    max_iou_delta = max(max_iou_delta, delta)
                    iou_checks += 1
        scene_rows.append(dict(scene=name, n_frames=len(frames), n_objects=len({b["object_id"] for b in gt}),
                               n_gt_boxes=len(gt), duration_s=(frames[-1].timestamp_us - frames[0].timestamp_us) / 1e6,
                               n_lidar_points=point_count, devkit_center_checks=center_checks,
                               prediction_checks=checked, iou_checks=iou_checks, max_iou_delta=max_iou_delta,
                               first_sample=frames[0].frame_id, last_sample=frames[-1].frame_id))
        print(f"{name}: verified {checked} predictions and {iou_checks} IoU pairs", flush=True)
    _write_csv(args.out / "scenes.csv", scene_rows)
    _write_csv(args.out / "per_scene_summary.csv", all_summaries)
    grouped = defaultdict(list)
    for row in all_summaries:
        grouped[row["method"], row["gap_s"], row["level"], row["group"]].append(row)
    aggregate = []
    for (method, gap, level, group), rows in grouped.items():
        result = dict(method=method, gap_s=gap, level=level, group=group)
        for key in ("n_objects", "n_boxes", "n_hand_drawn", "n_auto_ok", "n_needs_edit", "n_missing", "n_ghost_boxes"):
            result[key] = sum(int(row[key]) for row in rows)
        result["no_draw_no_edit_rate"] = result["n_auto_ok"] / result["n_boxes"] if result["n_boxes"] else None
        for metric in ("mean_center_error_m", "mean_yaw_error_deg", "mean_iou_3d"):
            values = [(float(row[metric]), int(row["n_boxes"]) - int(row["n_hand_drawn"]) - int(row["n_missing"]))
                      for row in rows if row[metric]]
            count = sum(n for _, n in values)
            result[metric] = sum(v * n for v, n in values) / count if count else None
        aggregate.append(result)
    _write_csv(args.out / "aggregate.csv", aggregate)
    sources = ["src/propagation/methods.py", "scripts/run_propagation.py", "scripts/verify_nuscenes.py",
               "src/evaluation/scoring.py", "configs/evaluation.json"]
    metadata = dict(dataset="v1.0-mini", scenes=args.scenes, git_commit=git_commit(),
                    time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                    source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources},
                    thresholds="unchanged configs/evaluation.json", n_objects_policy="sum scene-local tracks, not unique across scenes")
    (args.out / "verification.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Verification complete: {args.out}", flush=True)


if __name__ == "__main__":
    main()
