"""Build an offline T02 BEV, optionally overlaying a fixed multi-keyframe prediction run."""
import argparse
import base64
import csv
import json
from pathlib import Path
import sys

import numpy as np
from nuscenes.utils.data_classes import Box, LidarPointCloud
from nuscenes.utils.geometry_utils import points_in_box
from pyquaternion import Quaternion

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.geometry import bev_corners
from propagation.confidence import (BoxSignals, ConfidenceConfig, PointIndex, assess_signals,
                                    fit_template, keyframe_context, motion_disagreement)
from evaluation.geometry import center_error_m, yaw_error_deg
from propagation.geometry import reframe_box
from propagation.review_io import load_review_predictions
from propagation.openscene_loader import read_pcd_xyz


def footprint(box: Cuboid, lidar_from_global: np.ndarray) -> list[list[float]]:
    """Project the four corners of the cuboid's horizontal mid-plane into LiDAR XY."""
    global_corners = np.column_stack((bev_corners(box), np.full(4, box.center_z), np.ones(4)))
    return (global_corners @ lidar_from_global.T)[:, :2].tolist()


def attach_confidence(path: Path, clip: str, target: str, frames: list[dict]) -> None:
    by_token = {frame["token"]: frame for frame in frames}
    required = {"clip_id", "method", "frame_id", "object_id", "level", "reasons",
                "lidar_points", "center_shift_m", "yaw_shift_deg"}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing T15 confidence columns")
        for row in reader:
            if (row["clip_id"], row["object_id"]) != (clip, target):
                continue
            frame = by_token.get(row["frame_id"])
            method = row["method"]
            if frame is None or frame["keyframe"] or method not in frame["boxes"] or method == "GT":
                raise ValueError(f"Invalid T15 prediction at line {reader.line_num}")
            entries = frame.setdefault("confidence", {})
            if method in entries or row["level"] not in {"green", "yellow", "red"}:
                raise ValueError(f"Duplicate prediction or invalid T15 level at line {reader.line_num}")
            entries[method] = {key: row[key] for key in ("level", "lidar_points", "center_shift_m", "yaw_shift_deg")}
            entries[method]["reasons"] = [r.strip() for r in row["reasons"].split(";") if r.strip()]


def make_demo(data: Path, run: Path, predictions: Path | None = None, output: Path | None = None,
              confidence: Path | None = None) -> Path:
    def read(name: str):
        return json.loads((run / f"{name}.json").read_text(encoding="utf-8"))

    meta = read("meta")
    openscene = meta["dataset"] == "OpenScene v1.1 Mini"
    manifest = read("manifest")
    start, end = meta["sample_range"]
    if not 0 <= start <= end < len(manifest):
        raise ValueError("Invalid sample_range in meta.json")
    keys = read("keyframes")
    if len(keys) != 1:
        raise ValueError("Expected one target track from T02")
    target, keyframes = next(iter(keys.items()))
    segment = manifest[start:end + 1]
    frame_ids = [f["frame_id"] for f in segment]
    if len(set(frame_ids)) != len(segment) or keyframes != frame_ids[:1]:
        raise ValueError("Duplicate frame or invalid seed keyframe")
    layers = {}
    files = [("GT", "gt")] if openscene else [("GT", "gt"), ("A", "pred_a"), ("B", "pred_b")]
    if openscene and predictions is None:
        raise ValueError("OpenScene BEV requires --predictions from a fixed target-track run")
    for layer, filename in files:
        boxes = index_boxes(Cuboid.from_dict(row) for row in read(filename))
        wanted = frame_ids if layer == "GT" else frame_ids[1:]
        if set(boxes) != {(target, token) for token in wanted}:
            raise ValueError(f"{filename}: unexpected object or frame IDs")
        layers[layer] = boxes

    if predictions is not None:
        prediction_target, review_keyframes, review_layers = load_review_predictions(predictions, segment)
        if prediction_target != target:
            raise ValueError("Prediction object does not match T02 target")
        layers.update(review_layers)
        keyframes = review_keyframes

    algorithm = None
    if predictions is not None:
        algorithm = json.loads((predictions.parent / "meta.json").read_bytes()).get("c_algorithm")
    indexes = {}
    frames = []
    # Keep the map fixed to the first LiDAR pose so ego motion is visible.
    scene_from_global = np.linalg.inv(segment[0]["global_from_lidar"])
    if not openscene:
        tables = data / meta["dataset"]
        sample_data = {r["token"]: r for r in json.loads((tables / "sample_data.json").read_text())}
        ego_poses = {r["token"]: r for r in json.loads((tables / "ego_pose.json").read_text())}
    history_in_object = np.empty((0, 3))
    for sample, frame in enumerate(segment, start):
        token = frame["frame_id"]
        if openscene:
            global_from_ego = np.asarray(frame["global_from_ego"], dtype=float)
            if global_from_ego.shape != (4, 4) or not np.isfinite(global_from_ego).all():
                raise ValueError(f"Invalid ego pose at {token}")
            ego_center, ego_rotation = reframe_box(global_from_ego[:3, 3], Quaternion(matrix=global_from_ego[:3, :3]), scene_from_global)
        else:
            lidar = sample_data[frame["lidar_token"]]
            pose = ego_poses[lidar["ego_pose_token"]]
            if lidar["sample_token"] != token or pose["timestamp"] != frame["timestamp_us"]:
                raise ValueError(f"Ego pose/frame mismatch at {token}")
            ego_center, ego_rotation = reframe_box(np.array(pose["translation"]), Quaternion(pose["rotation"]), scene_from_global)
        forward = ego_rotation.rotation_matrix[:, 0]
        scene_from_lidar = scene_from_global @ frame["global_from_lidar"]
        local_from_global = np.linalg.inv(frame["global_from_lidar"])
        outlines = {}
        for layer, boxes in layers.items():
            box = boxes.get((target, token))
            if box is None:
                continue
            if box.coordinate_frame != "global" or box.timestamp != frame["timestamp_us"] / 1e6:
                raise ValueError(f"{layer}: incorrect coordinates or timestamp at {token}")
            outlines[layer] = footprint(box, scene_from_global)
        points = read_pcd_xyz(data / frame["lidar_path"]).T if openscene else LidarPointCloud.from_file(str(data / frame["lidar_path"])).points
        if points.shape[1] != frame["points"] or not np.isfinite(points[:3]).all():
            raise ValueError(f"Invalid LiDAR sweep at {token}")
        if algorithm:
            pose = np.asarray(frame["global_from_lidar"])
            indexes[token] = PointIndex(points[:3].T, pose)
        gt = layers["GT"][target, token]
        center, rotation = reframe_box(
            np.array([gt.center_x, gt.center_y, gt.center_z]),
            Quaternion(axis=[0, 0, 1], radians=gt.yaw), local_from_global,
        )
        gt_local = Box(center, [gt.dimension_width, gt.dimension_length, gt.dimension_height], rotation)
        vehicle_indices = np.flatnonzero(points_in_box(gt_local, points[:3])).tolist()
        # Store returns in the object's frame, then align them to the current GT pose.
        history_local = history_in_object @ rotation.rotation_matrix.T + center
        history_xy = (history_local @ scene_from_lidar[:3, :3].T + scene_from_lidar[:3, 3])[:, :2]
        current_in_object = (points[:3, vehicle_indices].T - center) @ rotation.rotation_matrix
        history_in_object = np.vstack((history_in_object, current_in_object))
        xy = (scene_from_lidar[:2, :3] @ points[:3] + scene_from_lidar[:2, 3:4]).T.astype("<f4").tobytes()
        frames.append(dict(sample=sample, token=token, keyframe=token in keyframes,
                           boxes=outlines, vehicleIndices=vehicle_indices,
                           ego=dict(xy=ego_center[:2].tolist(), yaw=float(np.arctan2(forward[1], forward[0]))),
                           historyXY=history_xy.tolist(), xy=base64.b64encode(xy).decode("ascii")))
    if "C" in layers:
        meta["bev_xy_from_global_xy"] = scene_from_global[:2, :2].tolist()
        for frame in frames:
            box = layers["C"][target, frame["token"]]
            frame["yawC"] = box.yaw
            frame["centerC"] = [box.center_x, box.center_y, box.center_z]
    if confidence is not None:
        attach_confidence(confidence, meta["scene"], target, frames)
    if algorithm:
        meta["c_algorithm"] = algorithm
        config = ConfidenceConfig.load()
        keys = [layers["C"][target, fid] for fid in keyframes]
        for frame in frames:
            if frame["keyframe"]:
                continue
            token = frame["token"]
            for method, predictions_by_id in layers.items():
                if method == "GT" or (target, token) not in predictions_by_id:
                    continue
                box = predictions_by_id[target, token]
                context = keyframe_context(keys, box.timestamp)
                near = context.nearest_keyframe
                template = indexes[near.frame_id].local_xy(near, config.fit.template_margin_m,
                                                           config.fit.ground_clearance_m)
                scene = indexes[token].local_xy(box, config.fit.search_margin_m, config.fit.ground_clearance_m)
                fit = fit_template(template, scene, config.fit)
                mismatch, angle = motion_disagreement(keys, box)
                points = indexes[token].count(box)
                signals = BoxSignals(points, indexes[near.frame_id].count(near), context.nearest_keyframe_s,
                                     context.speed_mps, context.yaw_rate_deg_s, fit.shift_m if fit else None,
                                     fit.dyaw_deg if fit else None, mismatch, angle)
                level, reasons = assess_signals(box.category, signals, config)
                frame.setdefault("confidence", {})[method] = dict(
                    level=level, reasons=list(reasons), lidar_points=str(points),
                    fit_shift_m=signals.fit_shift_m, motion_disagreement_m=mismatch,
                    center_shift_m=str(round(center_error_m(box, near), 3)),
                    yaw_shift_deg=str(round(yaw_error_deg(box.yaw, near.yaw), 2)))
        meta["confidence_algorithm"] = "T15 v2 (f422f39)"
    payload = json.dumps(dict(meta=meta, target=target, frames=frames), allow_nan=False).replace("<", r"\u003c")
    template = (ROOT / "demo/bev.html").read_text(encoding="utf-8")
    output = output if output is not None else run / "bev.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__BEV_DATA__", payload), encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, help="fixed/ directory from run_propagation.py")
    parser.add_argument("--out", type=Path, help="Optional HTML output path")
    parser.add_argument("--confidence", type=Path, help="T15 confidence.csv for this prediction run")
    args = parser.parse_args()
    print(make_demo(args.data, args.run, args.predictions, args.out, args.confidence))
