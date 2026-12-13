"""Score CVAT v2.81.0 backend interpolation next to this run's four methods."""
import ast
import csv
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sys.path[:0] = ["src", "scripts"]
from cvat.export_track import annotation
from run_eval import load_boxes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.scoring import GROUPS, EvalConfig, evaluate

out = Path(sys.argv[1]).resolve()
upstream = (out / "cvat-v2.81.0-annotation.py").read_bytes()
tree = ast.parse(upstream)
manager = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "TrackManager")
wrapper = next(node for node in manager.body if isinstance(node, ast.FunctionDef) and node.name == "get_interpolated_shapes")
names = {"copy_shape", "find_angle_diff", "simple_interpolation", "simple_3d_interpolation"}
routines = [node for node in wrapper.body if isinstance(node, ast.FunctionDef) and node.name in names]
assert len(routines) == len(names)
scope = dict(np=np, math=math, included_frames=None, faster_deepcopy=deepcopy)
exec(compile(ast.Module(body=routines, type_ignores=[]), "CVAT v2.81.0", "exec"), scope)

scene = Path(sys.argv[2])
frames = json.loads((scene / "manifest.json").read_text(encoding="utf-8"))
frame_ids = [frame["frame_id"] for frame in frames]
gt = index_boxes(load_boxes(scene / "gt.json"))
cfg = EvalConfig.load(Path("configs/evaluation.json"))
with (out / "egoprop/summary.csv").open(newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

for gap in sorted({float(row["gap_s"]) for row in rows}):
    folder = out / "egoprop" / f"gap-{gap:g}s"
    keys = load_boxes(folder / "keyframe_boxes.json")
    assert len({box.object_id for box in keys}) == 1
    key_ids = {keys[0].object_id: {box.frame_id for box in keys}}
    key_shapes = []
    for key in sorted(keys, key=lambda box: frame_ids.index(box.frame_id)):
        i = frame_ids.index(key.frame_id)
        local = annotation(key, frames[i])
        key_shapes.append(dict(frame=i, rotation=0, attributes=[],
                               points=local["position"] + local["rotation"] + local["scale"]))
    assert key_shapes[0]["frame"] == 0 and key_shapes[-1]["frame"] == len(frames) - 1
    predictions = list(keys)
    for left, right in zip(key_shapes, key_shapes[1:]):
        for shape in scope["simple_3d_interpolation"](left, right):
            frame = frames[shape["frame"]]
            points = shape["points"]
            pose = np.asarray(frame["global_from_lidar"])
            x, y, z = pose[:3, :3] @ points[:3] + pose[:3, 3]
            rotation = pose[:3, :3] @ Rotation.from_euler("XYZ", points[3:6]).as_matrix()
            yaw = math.atan2(rotation[1, 0], rotation[0, 0])
            predictions.append(Cuboid(keys[0].object_id, frame["frame_id"], x, y, z,
                                      *points[6:9], yaw, "global", "interpolation",
                                      keys[0].category, frame["timestamp_us"] / 1e6))
    pred = index_boxes(predictions)
    assert len(pred) == len(frames) and set(pred) == set(gt)
    report = evaluate(gt, pred, key_ids, frame_ids, cfg)
    for level in cfg.levels:
        for group in GROUPS:
            rows.append(dict(method="CVAT Track", gap_s=gap, **report.summary(level, group)))
    (folder / "pred_CVAT.json").write_text(json.dumps([asdict(box) for box in predictions], indent=2))
    (folder / "details_CVAT.json").write_text(json.dumps([asdict(box) for box in report.boxes], indent=2))

rows.sort(key=lambda row: (float(row["gap_s"]), row["level"], row["group"],
                           ["A", "baseline", "B", "C", "CVAT Track"].index(row["method"])))
with (out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
(out / "cvat-meta.json").write_text(json.dumps({
    "version": "2.81.0", "sha256": sha256(upstream).hexdigest(),
    "implementation": "CVAT backend simple_3d_interpolation, offline",
    "source": "https://github.com/cvat-ai/cvat/blob/v2.81.0/cvat/apps/dataset_manager/annotation.py",
}, indent=2))
