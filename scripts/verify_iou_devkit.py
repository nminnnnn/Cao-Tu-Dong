"""Check aligned IoU against scale_iou, and posed IoU against devkit corners + Shapely."""
from __future__ import annotations

import argparse
from dataclasses import replace
import datetime as dt
import hashlib
from importlib.metadata import version
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from nuscenes.eval.common.utils import scale_iou
from nuscenes.utils.data_classes import Box
from pyquaternion import Quaternion
from shapely.geometry import Polygon

from run_eval import ROOT, _write_csv, git_commit, load_boxes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.geometry import bev_corners, iou_3d


def devkit_box(box: Cuboid) -> Box:
    """nuScenes size order is width, length, height; this repo names each dimension."""
    return Box([box.center_x, box.center_y, box.center_z],
               [box.dimension_width, box.dimension_length, box.dimension_height],
               Quaternion(axis=[0, 0, 1], radians=box.yaw))


def devkit_geometry_iou(pred: Cuboid, gt: Cuboid) -> float:
    """Upright box reference; devkit generates vertices, Shapely intersects footprints.

    This is deliberately not named a native devkit IoU: scale_iou is the only
    native cuboid IoU used here and assumes aligned positions/orientations.
    """
    if pred.coordinate_frame != gt.coordinate_frame:
        raise ValueError("Boxes must share a coordinate frame")
    a, b = devkit_box(pred), devkit_box(gt)
    # Translation reduces polygon roundoff at large global coordinates.
    origin = np.asarray(gt.center_x), np.asarray(gt.center_y)
    area = Polygon(a.bottom_corners()[:2].T - origin).intersection(
        Polygon(b.bottom_corners()[:2].T - origin)).area
    za, zb = a.corners()[2], b.corners()[2]
    height = max(0.0, min(za.max(), zb.max()) - max(za.min(), zb.min()))
    intersection = area * height
    return float(intersection / (np.prod(a.wlh) + np.prod(b.wlh) - intersection))


def aligned_scale_iou(pred: Cuboid, gt: Cuboid) -> tuple[float, float]:
    """Compare identical metrics: align both boxes at origin with zero yaw first."""
    a = replace(pred, center_x=0, center_y=0, center_z=0, yaw=0)
    b = replace(gt, center_x=0, center_y=0, center_z=0, yaw=0)
    expected = scale_iou(SimpleNamespace(size=devkit_box(b).wlh), SimpleNamespace(size=devkit_box(a).wlh))
    return iou_3d(a, b), float(expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verification-run", type=Path, required=True, help="Output of verify_nuscenes.py")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-pairs", type=int, default=100, help="Per scene/method/gap; deterministic evenly spaced sample")
    parser.add_argument("--tolerance", type=float, default=1e-7)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output exists; choose a new directory")
    if args.max_pairs <= 0 or not np.isfinite(args.tolerance) or args.tolerance <= 0:
        parser.error("max-pairs and tolerance must be positive and finite")
    verification = json.loads((args.verification_run / "verification.json").read_text(encoding="utf-8"))
    rows, summaries, inputs = [], [], {}
    for scene in verification["scenes"]:
        directory = args.verification_run / scene
        gt_path = directory / "scene_gt.json"
        gt = index_boxes(load_boxes(gt_path))
        inputs[str(gt_path)] = hashlib.sha256(gt_path.read_bytes()).hexdigest()
        for gap in sorted((directory / "benchmark").glob("gap-*s")):
            key_path = gap / "keyframes.json"
            keys = json.loads(key_path.read_text(encoding="utf-8"))
            inputs[str(key_path)] = hashlib.sha256(key_path.read_bytes()).hexdigest()
            for path in sorted(gap.glob("pred_*.json")):
                method = path.stem.removeprefix("pred_")
                pred = index_boxes(load_boxes(path))
                inputs[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
                pairs = [(key, p, gt[key]) for key, p in pred.items() if key in gt and key[1] not in keys.get(key[0], [])]
                selected = np.linspace(0, len(pairs) - 1, min(args.max_pairs, len(pairs)), dtype=int)
                deltas, scales, corners = [], [], []
                for index in selected:
                    (obj, fid), p, g = pairs[index]
                    actual, reference = iou_3d(p, g), devkit_geometry_iou(p, g)
                    aligned, native = aligned_scale_iou(p, g)
                    # Vertex order differs between libraries, so compare closest vertices.
                    corner_delta = max(float(np.min(np.linalg.norm(bev_corners(b)[:, None, :] - devkit_box(b).bottom_corners()[:2].T[None, :, :], axis=2), axis=1).max()) for b in (p, g))
                    error, scale_error = abs(actual - reference), abs(aligned - native)
                    if max(error, scale_error, corner_delta) > args.tolerance:
                        raise AssertionError(f"IoU mismatch {scene}/{gap.name}/{method}/{obj}/{fid}: {error}, {scale_error}, {corner_delta}")
                    deltas.append(error); scales.append(scale_error); corners.append(corner_delta)
                    rows.append(dict(scene=scene, gap=gap.name, method=method, object_id=obj, frame_id=fid,
                                     repo_iou=actual, devkit_corners_shapely_iou=reference, abs_error=error,
                                     aligned_repo_iou=aligned, devkit_scale_iou=native, aligned_abs_error=scale_error,
                                     bev_corner_error_m=corner_delta))
                summaries.append(dict(scene=scene, gap=gap.name, method=method, available_pairs=len(pairs),
                                      checked_pairs=len(selected), max_iou_error=max(deltas, default=0),
                                      max_aligned_scale_error=max(scales, default=0), max_corner_error_m=max(corners, default=0)))
        print(f"{scene}: devkit IoU checks passed", flush=True)
    if not rows:
        raise ValueError("No non-keyframe prediction/GT pairs found")
    args.out.mkdir(parents=True)
    _write_csv(args.out / "pairs.csv", rows)
    _write_csv(args.out / "summary.csv", summaries)
    result = dict(n_pairs=len(rows), n_scenes=len(verification["scenes"]), tolerance=args.tolerance,
                  max_pairs_per_group=args.max_pairs, max_iou_error=max(r["abs_error"] for r in rows),
                  max_aligned_scale_error=max(r["aligned_abs_error"] for r in rows),
                  max_corner_error_m=max(r["bev_corner_error_m"] for r in rows),
                  nuscenes_devkit_version=version("nuscenes-devkit"), git_commit=git_commit(),
                  time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  references=dict(aligned="nuscenes.eval.common.utils.scale_iou",
                                  posed="nuscenes.utils.data_classes.Box.corners/bottom_corners + Shapely intersection",
                                  native_full_pose_iou=False),
                  source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in
                                 ["scripts/verify_iou_devkit.py", "src/evaluation/geometry.py"]},
                  devkit_function_sha256={"scale_iou": hashlib.sha256(inspect.getsource(scale_iou).encode()).hexdigest(),
                                          "corners": hashlib.sha256(inspect.getsource(Box.corners).encode()).hexdigest()},
                  input_sha256=inputs)
    (args.out / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"{len(rows)} pairs passed; max posed error={result['max_iou_error']:.3g}; max aligned error={result['max_aligned_scale_error']:.3g}")


if __name__ == "__main__":
    main()
