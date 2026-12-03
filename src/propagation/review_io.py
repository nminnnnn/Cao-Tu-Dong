"""Validate fixed-run prediction files at the BEV/CVAT integration boundary."""
import json
from pathlib import Path

import numpy as np

from evaluation.cuboid import Cuboid, index_boxes
from propagation.methods import METHODS


def load_review_predictions(
    directory: Path, frames: list[dict],
) -> tuple[str, set[str], dict[str, dict[tuple[str, str], Cuboid]]]:
    """Read one complete track, including manual keyframes, from a fixed run.

    Both boundary frames must be keyframes. No prediction is extrapolated or
    filled from GT by this adapter. Sensor transforms must match the T02 run.
    """
    def read(name: str):
        return json.loads((directory / name).read_text(encoding="utf-8"))

    ids = [f["frame_id"] for f in frames]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Review requires unique frame IDs and a nonempty segment")
    keys = read("keyframes.json")
    if len(keys) != 1:
        raise ValueError("Review supports exactly one object track")
    target, supplied = next(iter(keys.items()))
    keyframes = set(supplied)
    if (not keyframes <= set(ids) or len(keyframes) != len(supplied)
            or not {ids[0], ids[-1]} <= keyframes):
        raise ValueError("Review keyframes must be unique, in range, and include both boundaries")
    meta = json.loads((directory.parent / "meta.json").read_text(encoding="utf-8"))
    if meta.get("benchmark") is not False:
        raise ValueError("Use a fixed run for review; benchmark runs need an explicit track selection")
    source_manifest = Path(meta["manifest"])
    source = {f["frame_id"]: f for f in json.loads(source_manifest.read_text(encoding="utf-8"))}
    for frame in frames:
        other = source.get(frame["frame_id"])
        if (other is None or frame["timestamp_us"] != other["timestamp_us"]
                or not np.allclose(frame["global_from_lidar"], other["global_from_lidar"], atol=1e-9, rtol=0)):
            raise ValueError(f"Prediction sensor metadata disagrees at {frame['frame_id']}")
    expected = {(target, fid) for fid in ids}
    layers = {}
    for method in METHODS:
        boxes = index_boxes(Cuboid.from_dict(row) for row in read(f"pred_{method}.json"))
        if set(boxes) != expected:
            raise ValueError(f"{method}: prediction IDs do not match the review segment")
        dimensions = None
        for frame in frames:
            box = boxes[target, frame["frame_id"]]
            values = (box.center_x, box.center_y, box.center_z, box.yaw,
                      box.dimension_length, box.dimension_width, box.dimension_height)
            source_name = "manual" if box.frame_id in keyframes else {
                "A": "copy_box", "B": "ego_pose", "C": "interpolation", "baseline": "interpolation",
            }[method]
            dims = values[4:]
            if (box.coordinate_frame != "global" or box.timestamp != frame["timestamp_us"] / 1e6
                    or not np.isfinite(values).all() or box.source != source_name):
                raise ValueError(f"{method}: invalid geometry, source or timestamp at {box.frame_id}")
            if dimensions is not None and dims != dimensions:
                raise ValueError(f"{method}: track dimensions must be locked")
            dimensions = dims
        layers[method] = boxes
    return target, keyframes, layers
