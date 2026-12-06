"""Export a single-car T02 run or fixed A/baseline/B/C predictions to CVAT Datumaro 3D."""
import argparse
import csv
import json
import shutil
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from nuscenes.utils.data_classes import LidarPointCloud
from pyquaternion import Quaternion
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation.cuboid import Cuboid, index_boxes
from propagation.geometry import reframe_box
from propagation.openscene_loader import read_pcd_xyz
from propagation.review_io import load_review_predictions


def annotation(box: Cuboid, frame: dict) -> dict:
    if box.coordinate_frame != "global" or box.timestamp != frame["timestamp_us"] / 1e6:
        raise ValueError(f"Timestamp or coordinate mismatch at {box.frame_id}")
    center, rotation = reframe_box(
        np.array([box.center_x, box.center_y, box.center_z]),
        Quaternion(axis=[0, 0, 1], radians=box.yaw),
        np.linalg.inv(frame["global_from_lidar"]),
    )
    return dict(id=0, type="cuboid_3d", group=0, label_id=0,
                attributes=dict(object_id=box.object_id, track_id=0, keyframe=True, occluded=False),
                position=center.tolist(), rotation=Rotation.from_matrix(rotation.rotation_matrix).as_euler("XYZ").tolist(),
                scale=[box.dimension_length, box.dimension_width, box.dimension_height])


def export_track(run: Path, data: Path, out: Path, predictions_dir: Path | None = None, method: str = "B") -> None:
    def read(name: str):
        return json.loads((run / name).read_text(encoding="utf-8"))

    meta = read("meta.json")
    start, end = meta["sample_range"]
    openscene = meta.get("dataset") == "OpenScene v1.1 Mini"
    manifest = read("manifest.json")
    if not 0 <= start <= end < len(manifest):
        raise ValueError("Invalid sample range")
    frames = manifest[start:end + 1]
    tokens = [f["frame_id"] for f in frames]
    keys = read("keyframes.json")
    if len(keys) != 1 or list(keys.values()) != [tokens[:1]] or len(set(tokens)) != len(tokens):
        raise ValueError("Expected one initial keyframe and unique sample tokens")
    target = next(iter(keys))
    gt = index_boxes(Cuboid.from_dict(row) for row in read("gt.json"))
    review_predictions = None
    if predictions_dir is not None:
        review_target, _, review_layers = load_review_predictions(predictions_dir, frames)
        if review_target != target:
            raise ValueError("Prediction object does not match T02 target")
        if method not in review_layers:
            raise ValueError(f"Unknown review method: {method}")
        review_predictions = review_layers[method]
    elif method != "B":
        raise ValueError("Methods other than B require --predictions")
    else:
        predictions = index_boxes(Cuboid.from_dict(row) for row in read("pred_b.json"))
        if set(predictions) != {(target, token) for token in tokens[1:]}:
            raise ValueError("Prediction IDs do not match manifest")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        staging = Path(tmp)
        items = []
        with ZipFile(staging / "pointcloud.zip", "w", ZIP_DEFLATED) as clouds, (
            staging / "frames.csv"
        ).open("w", newline="", encoding="utf-8") as mapping:
            writer = csv.writer(mapping)
            writer.writerow(["cvat_frame", "sample", "file", "sample_token", "timestamp_us", "object_id", "source"])
            for i, frame in enumerate(frames):
                token = frame["frame_id"]
                box = (review_predictions if review_predictions is not None else predictions if i else gt)[target, token]
                if review_predictions is None and box.source != ("ego_pose" if i else "manual"):
                    raise ValueError(f"Unexpected source at {token}: {box.source}")
                stem = f"{i:06d}"
                name = f"pointcloud/{stem}.pcd"
                path = data / frame["lidar_path"]
                if openscene:
                    xyz = read_pcd_xyz(path).astype("<f4")
                else:
                    xyz = LidarPointCloud.from_file(str(path)).points[:3].T.astype("<f4")
                if len(xyz) != frame["points"] or not np.isfinite(xyz).all():
                    raise ValueError(f"Invalid point cloud at {token}")
                header = (f"VERSION .7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH {len(xyz)}\n"
                          f"HEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(xyz)}\nDATA binary\n")
                clouds.writestr(name, header.encode("ascii") + xyz.tobytes())
                writer.writerow([i, start+i, name, token, frame["timestamp_us"], target, box.source])
                items.append(dict(id=stem, attr=dict(frame=i), point_cloud=dict(path=name),
                                  annotations=[annotation(box, frame)]))
        categories = dict(label=dict(labels=[dict(name="car", parent="", attributes=[])],
                                     label_groups=[], attributes=["object_id", "occluded"]), points=dict(items=[]))
        with ZipFile(staging / f"pred_{method.lower()}.zip", "w", ZIP_DEFLATED) as annotations:
            annotations.writestr("annotations/default.json", json.dumps(dict(info={}, categories=categories, items=items), allow_nan=False))
        for path in staging.iterdir():
            # Create the published file under out so Windows inherits its ACL.
            with NamedTemporaryFile(dir=out, delete=False) as published:
                ready = Path(published.name)
            try:
                shutil.copyfile(path, ready)
                ready.replace(out / path.name)
            finally:
                ready.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["run", "data", "out"]:
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--predictions", type=Path, help="fixed/ directory from run_propagation.py")
    parser.add_argument("--method", choices=["A", "baseline", "B", "C"], default="B")
    args = parser.parse_args()
    export_track(args.run, args.data, args.out, args.predictions, args.method)
