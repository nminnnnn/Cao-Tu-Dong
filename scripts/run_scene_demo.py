"""Export full-scene inputs and a same-frame A/B stationary demo."""
import argparse
import csv
import datetime
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
from nuscenes.nuscenes import NuScenes
from nuscenes.utils.data_classes import Box
from nuscenes.utils.geometry_utils import points_in_box, transform_matrix
from pyquaternion import Quaternion

from propagation.geometry import global_to_lidar, lidar_to_global, reframe_box
from propagation.nuscenes_loader import load_scene
from run_eval import git_commit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--object", required=True, dest="object_id")
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    nusc = NuScenes("v1.0-mini", str(args.data), verbose=False)
    frames = list(load_scene(nusc, args.scene))
    if not 0 <= args.start < args.end < len(frames):
        parser.error("Require 0 <= start < end < number of frames")
    manifest, gt, track_gt, a, b, log = [], [], [], [], [], []
    for index, frame in enumerate(frames):
        points = frame.points(args.data)
        target_from_global = global_to_lidar(frame.ego_pose, frame.calibration)
        global_from_target = lidar_to_global(frame.ego_pose, frame.calibration)
        devkit_global_from_lidar = (
            transform_matrix(frame.ego_pose.translation, Quaternion(frame.ego_pose.rotation))
            @ transform_matrix(frame.calibration.translation, Quaternion(frame.calibration.rotation))
        )
        np.testing.assert_allclose(global_from_target, devkit_global_from_lidar, atol=1e-9)
        manifest.append(dict(frame_id=frame.frame_id, timestamp_us=frame.timestamp_us,
                             lidar_token=frame.lidar_token, lidar_path=frame.lidar_path,
                             global_from_lidar=global_from_target.tolist(), points=points.shape[1]))
        gt.extend(frame.boxes)
        if not args.start <= index <= args.end:
            continue
        reference = next((row for row in frame.boxes if row["object_id"] == args.object_id), None)
        if reference is None:
            raise ValueError(f"Missing target annotation in sample {index}")
        track_gt.append(reference)
        if index == args.start:
            seed = reference
            center = np.array([seed[k] for k in ("center_x", "center_y", "center_z")])
            rotation = Quaternion(axis=[0, 0, 1], radians=seed["yaw"])
            seed_local_center, seed_local_rotation = reframe_box(center, rotation, target_from_global)
        else:
            for method, source, local_center, local_rotation, predictions in (
                ("A", "copy_box", seed_local_center, seed_local_rotation, a),
                ("B", "ego_pose", *reframe_box(center, rotation, target_from_global), b),
            ):
                xyz, orientation = reframe_box(local_center, local_rotation, global_from_target)
                width_length_height = [seed["dimension_" + key] for key in ("width", "length", "height")]
                count = int(points_in_box(Box(local_center, width_length_height, local_rotation), points[:3]).sum())
                predictions.append(dict(seed, frame_id=frame.frame_id, timestamp=frame.timestamp_us / 1e6,
                                        center_x=float(xyz[0]), center_y=float(xyz[1]), center_z=float(xyz[2]),
                                        yaw=orientation.yaw_pitch_roll[0], source=source, point_count=count))
                target = [reference[k] for k in ("center_x", "center_y", "center_z")]
                log.append(dict(method=method, sample=index, frame_id=frame.frame_id, point_count=count,
                                center_error_m=float(np.linalg.norm(xyz - target))))
    args.out.mkdir(parents=True, exist_ok=True)
    payloads = {
        "manifest": manifest, "scene_gt": gt, "gt": track_gt, "pred_a": a, "pred_b": b,
        "keyframes": {args.object_id: [track_gt[0]["frame_id"]]},
        "meta": dict(scene=args.scene, sample_range=[args.start, args.end], methods=["A", "B"],
                     dataset="v1.0-mini", config_version=1, git_commit=git_commit(),
                     time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), seconds=perf_counter()-started),
    }
    for name, value in payloads.items():
        (args.out / (name + ".json")).write_text(json.dumps(value, indent=2), encoding="utf-8")
    with (args.out / "propagation_log.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(log[0]))
        writer.writeheader()
        writer.writerows(log)
    print(f"{args.scene}: {len(frames)} frames, {len({row['object_id'] for row in gt})} objects, {len(gt)} boxes")
    print(f"First/last sample: {frames[0].frame_id} / {frames[-1].frame_id}")


if __name__ == "__main__":
    main()
