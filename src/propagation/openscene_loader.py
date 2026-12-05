"""Load OpenScene v1.1 (nuPlan) log records into the project's global-frame contract.

Box convention follows OpenScene's converter (create_nuplan_data_with_vis.py):
anns["gt_boxes"] rows are (x, y, z, length, width, height, yaw) in the EGO frame,
with yaw measured relative to the ego heading. Units are meters and radians.
Core functions take data in memory; only read_pcd_xyz touches a file.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from pyquaternion import Quaternion

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle

FRAMES = ("ego", "lidar")


@dataclass(frozen=True)
class OpenSceneFrame:
    frame_id: str
    timestamp_us: int
    global_from_ego: np.ndarray
    global_from_lidar: np.ndarray
    boxes: tuple[dict, ...]  # cuboid contract, global frame

    def global_from(self, frame: str) -> np.ndarray:
        if frame not in FRAMES:
            raise ValueError(f"Unknown frame {frame!r}; choose {FRAMES}")
        return self.global_from_ego if frame == "ego" else self.global_from_lidar


def _matrix(record: Mapping, key: str) -> np.ndarray:
    matrix = np.asarray(record[key], dtype=float)
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError(f"{key} must be a finite 4x4 matrix at {record['token']}")
    return matrix


def load_frame(record: Mapping, box_frame: str = "ego") -> OpenSceneFrame:
    """Convert one metadata record. `box_frame="lidar"` exists only for the drift check."""
    if box_frame not in FRAMES:
        raise ValueError(f"Unknown box frame {box_frame!r}; choose {FRAMES}")
    token = str(record["token"])
    timestamp_us = int(record["timestamp"])
    global_from_ego = _matrix(record, "ego2global")
    global_from_lidar = _matrix(record, "lidar2global")
    np.testing.assert_allclose(global_from_ego @ _matrix(record, "lidar2ego"), global_from_lidar,
                               rtol=0, atol=1e-8)
    anns = record["anns"]
    names, tracks = list(anns["gt_names"]), list(anns["track_tokens"])
    rows = np.asarray(anns["gt_boxes"], dtype=float)
    if not names and rows.size == 0:
        rows = rows.reshape(0, 7)
    if rows.ndim != 2 or rows.shape != (len(names), 7) or len(tracks) != len(names):
        raise ValueError(f"Inconsistent annotation arrays at {token}")
    if len(set(tracks)) != len(tracks):
        raise ValueError(f"Duplicate track_token at {token}")
    global_from_box = global_from_ego if box_frame == "ego" else global_from_lidar
    rotation = global_from_box[:3, :3]
    heading = math.atan2(rotation[1, 0], rotation[0, 0])
    boxes = []
    for row, name, track in zip(rows, names, tracks):
        if not np.isfinite(row).all():
            raise ValueError(f"Non-finite box at {token} (track {track})")
        center = rotation @ row[:3] + global_from_box[:3, 3]
        box = dict(object_id=str(track), frame_id=token, timestamp=timestamp_us / 1e6,
                   center_x=float(center[0]), center_y=float(center[1]), center_z=float(center[2]),
                   dimension_length=float(row[3]), dimension_width=float(row[4]),
                   dimension_height=float(row[5]), yaw=wrap_angle(float(row[6]) + heading),
                   coordinate_frame="global", source="manual", category=str(name))
        Cuboid.from_dict(box)
        boxes.append(box)
    return OpenSceneFrame(token, timestamp_us, global_from_ego, global_from_lidar, tuple(boxes))


def read_pcd_xyz(path: Path) -> np.ndarray:
    """Read XYZ (N, 3) from a binary PCD file with arbitrary extra fields."""
    with path.open("rb") as cloud:
        header: dict[str, list[str]] = {}
        for line in cloud:
            key, *values = line.decode("ascii").split() or [""]
            header[key] = values
            if key == "DATA":
                break
        if header.get("DATA") != ["binary"]:
            raise ValueError(f"Only binary PCD is supported: {path}")
        payload = cloud.read()
    kinds = {"F": "f", "I": "i", "U": "u"}
    dtype = np.dtype([
        (f"f{i}" if name not in ("x", "y", "z") else name, f"<{kinds[kind]}{size}", (int(count),))
        for i, (name, size, kind, count) in enumerate(
            zip(header["FIELDS"], header["SIZE"], header["TYPE"], header["COUNT"], strict=True))
    ])
    points = int(header["POINTS"][0])
    if len(payload) != points * dtype.itemsize:
        raise ValueError(f"Incomplete PCD payload: {path}")
    data = np.frombuffer(payload, dtype=dtype)
    return np.column_stack([data[axis][:, 0] for axis in "xyz"]).astype(float)


def count_points_in_boxes(points: np.ndarray, global_from_points: np.ndarray,
                          boxes: Sequence[Mapping]) -> list[int]:
    """Number of LiDAR returns inside each upright global cuboid."""
    xyz = points[np.isfinite(points).all(axis=1)]
    xyz = xyz @ global_from_points[:3, :3].T + global_from_points[:3, 3]
    counts = []
    for box in boxes:
        local = xyz - [box["center_x"], box["center_y"], box["center_z"]]
        cos, sin = math.cos(box["yaw"]), math.sin(box["yaw"])
        along = local[:, 0] * cos + local[:, 1] * sin
        across = -local[:, 0] * sin + local[:, 1] * cos
        inside = ((np.abs(along) <= box["dimension_length"] / 2)
                  & (np.abs(across) <= box["dimension_width"] / 2)
                  & (np.abs(local[:, 2]) <= box["dimension_height"] / 2))
        counts.append(int(inside.sum()))
    return counts


def choose_points_frame(totals: Mapping[str, int], identical: bool, min_ratio: float = 2.0) -> str:
    """Pick the frame of the PCD points from box hit counts; refuse an unclear result."""
    if identical:  # ego and LiDAR transforms coincide, so either name gives the same result
        return "ego"
    best, other = sorted(FRAMES, key=lambda f: totals[f], reverse=True)
    if totals[best] <= 0 or totals[best] < min_ratio * totals[other]:
        raise ValueError(f"Cannot tell the PCD frame from point counts {dict(totals)}; "
                         "inspect the data and pass --points-frame explicitly")
    return best


def track_drift_m(records: Sequence[Mapping], track: str, box_frame: str) -> float:
    """Largest global center displacement of one track from its first observation."""
    centers = [np.array([b["center_x"], b["center_y"], b["center_z"]])
               for record in records for b in load_frame(record, box_frame).boxes
               if b["object_id"] == track]
    if not centers:
        raise ValueError(f"Track {track} is absent from these frames")
    return float(max(np.linalg.norm(c - centers[0]) for c in centers))


def heading_change_deg(records: Sequence[Mapping]) -> float:
    """Ego heading difference between the first and last record, shortest arc."""
    first, last = (Quaternion(matrix=_matrix(r, "ego2global")[:3, :3], atol=1e-6, rtol=1e-6)
                   .yaw_pitch_roll[0] for r in (records[0], records[-1]))
    return abs(math.degrees(wrap_angle(last - first)))
