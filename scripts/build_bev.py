"""Build an offline T02 BEV, optionally overlaying a fixed multi-keyframe prediction run."""
import argparse
import base64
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
from propagation.geometry import reframe_box
from propagation.review_io import load_review_predictions


def footprint(box: Cuboid, lidar_from_global: np.ndarray) -> list[list[float]]:
    """Project the four corners of the cuboid's horizontal mid-plane into LiDAR XY."""
    global_corners = np.column_stack((bev_corners(box), np.full(4, box.center_z), np.ones(4)))
    return (global_corners @ lidar_from_global.T)[:, :2].tolist()


def make_demo(data: Path, run: Path, predictions: Path | None = None, output: Path | None = None) -> Path:
    def read(name: str):
        return json.loads((run / f"{name}.json").read_text(encoding="utf-8"))

    meta = read("meta")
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
    for layer, filename in [("GT", "gt"), ("A", "pred_a"), ("B", "pred_b")]:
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

    frames = []
    # Keep the map fixed to the first LiDAR pose so ego motion is visible.
    scene_from_global = np.linalg.inv(segment[0]["global_from_lidar"])
    tables = data / meta["dataset"]
    sample_data = {r["token"]: r for r in json.loads((tables / "sample_data.json").read_text())}
    ego_poses = {r["token"]: r for r in json.loads((tables / "ego_pose.json").read_text())}
    history_in_object = np.empty((0, 3))
    for sample, frame in enumerate(segment, start):
        token = frame["frame_id"]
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
        points = LidarPointCloud.from_file(str(data / frame["lidar_path"])).points
        if points.shape[1] != frame["points"] or not np.isfinite(points[:3]).all():
            raise ValueError(f"Invalid LiDAR sweep at {token}")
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
    args = parser.parse_args()
    print(make_demo(args.data, args.run, args.predictions, args.out))
