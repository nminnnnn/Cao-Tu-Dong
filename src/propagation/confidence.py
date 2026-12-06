"""T15: green/yellow/red review priority for propagated boxes.

Uses only LiDAR points, the hand-drawn keyframes and ego-pose metadata: never the
intermediate ground truth. A flag ranks boxes for review; it never deletes a label.
Thresholds live in configs/confidence.json and are fixed before running on real data.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from scipy.spatial import cKDTree

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle

LEVELS = ("green", "yellow", "red")
DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "confidence.json"


@dataclass(frozen=True)
class ConfidenceConfig:
    points_red_max: int
    points_yellow_max: int
    ratio_min_reference: int
    ratio_yellow_below: float
    ratio_red_below: float
    max_speed_mps: Mapping[str, float]
    max_yaw_rate_deg_s: float
    gap_yellow_from_s: float

    @classmethod
    def load(cls, path: Path = DEFAULT_CONFIG) -> "ConfidenceConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        points, motion = raw["points"], raw["motion"]
        cfg = cls(int(points["red_max"]), int(points["yellow_max"]), int(points["ratio_min_reference"]),
                  float(points["ratio_yellow_below"]), float(points["ratio_red_below"]),
                  {k: float(v) for k, v in motion["max_speed_mps"].items()},
                  float(motion["max_yaw_rate_deg_s"]), float(raw["gap"]["yellow_from_s"]))
        if "default" not in cfg.max_speed_mps:
            raise ValueError("max_speed_mps needs a 'default' entry")
        if not 0 <= cfg.points_red_max < cfg.points_yellow_max:
            raise ValueError("Need 0 <= points.red_max < points.yellow_max")
        if not 0 < cfg.ratio_red_below <= cfg.ratio_yellow_below <= 1:
            raise ValueError("Need 0 < ratio_red_below <= ratio_yellow_below <= 1")
        return cfg

    def speed_limit(self, category: str) -> float:
        """Most specific whole name segment wins: 'vehicle.bicycle' -> bicycle, 'vehicle.car' -> vehicle."""
        for segment in reversed(category.split(".")):
            if segment in self.max_speed_mps and segment != "default":
                return self.max_speed_mps[segment]
        return self.max_speed_mps["default"]


class PointIndex:
    """LiDAR returns of one frame in global coordinates, queryable per upright cuboid.

    Same inside test as openscene_loader.count_points_in_boxes, but with a 2-D tree so that
    hundreds of thousands of boxes stay affordable. Coordinates are shifted by the frame origin
    to keep float precision at large UTM values.
    """

    def __init__(self, points: np.ndarray, global_from_points: np.ndarray) -> None:
        xyz = points[np.isfinite(points).all(axis=1)]
        xyz = xyz @ global_from_points[:3, :3].T + global_from_points[:3, 3]
        self.origin = np.array(global_from_points[:3, 3], dtype=float)
        self.xyz = xyz - self.origin
        self.tree = cKDTree(self.xyz[:, :2])

    def count(self, box: Cuboid) -> int:
        center = np.array([box.center_x, box.center_y, box.center_z]) - self.origin
        radius = math.hypot(box.dimension_length, box.dimension_width) / 2
        near = self.tree.query_ball_point(center[:2], radius)
        if not near:
            return 0
        local = self.xyz[near] - center
        cos, sin = math.cos(box.yaw), math.sin(box.yaw)
        along = local[:, 0] * cos + local[:, 1] * sin
        across = -local[:, 0] * sin + local[:, 1] * cos
        inside = ((np.abs(along) <= box.dimension_length / 2) & (np.abs(across) <= box.dimension_width / 2)
                  & (np.abs(local[:, 2]) <= box.dimension_height / 2))
        return int(inside.sum())


@dataclass(frozen=True)
class KeyframeContext:
    """What the keyframes say about one timestamp between them."""
    nearest_keyframe_s: float
    nearest_keyframe: Cuboid
    speed_mps: float
    yaw_rate_deg_s: float


def keyframe_context(keyframes: Sequence[Cuboid], timestamp: float) -> KeyframeContext:
    """Implied motion between the two keyframes around `timestamp` (global frame)."""
    track = sorted(keyframes, key=lambda b: b.timestamp)
    times = [b.timestamp for b in track]
    nearest = min(track, key=lambda b: abs(b.timestamp - timestamp))
    index = min(max(bisect_right(times, timestamp) - 1, 0), max(len(track) - 2, 0))
    if len(track) < 2:
        return KeyframeContext(abs(nearest.timestamp - timestamp), nearest, 0.0, 0.0)
    left, right = track[index], track[index + 1]
    dt = right.timestamp - left.timestamp
    speed = math.dist((left.center_x, left.center_y, left.center_z),
                      (right.center_x, right.center_y, right.center_z)) / dt
    yaw_rate = abs(math.degrees(wrap_angle(right.yaw - left.yaw))) / dt
    return KeyframeContext(abs(nearest.timestamp - timestamp), nearest, speed, yaw_rate)


def assess(category: str, points: int, reference_points: int, context: KeyframeContext,
           cfg: ConfidenceConfig) -> tuple[str, tuple[str, ...]]:
    """Return (level, reasons). Level is the worst reason; no reason means green."""
    found: list[tuple[str, str]] = []
    if points <= cfg.points_red_max:
        found.append(("red", "ghost_suspect"))  # nothing inside: occluded, out of range or vanished
    elif points <= cfg.points_yellow_max:
        found.append(("yellow", "low_lidar_points"))
    if points > cfg.points_red_max and reference_points >= cfg.ratio_min_reference:
        ratio = points / reference_points
        if ratio < cfg.ratio_red_below:
            found.append(("red", "lidar_drop"))
        elif ratio < cfg.ratio_yellow_below:
            found.append(("yellow", "lidar_drop"))
    if context.speed_mps > cfg.speed_limit(category):
        found.append(("yellow", "fast_object"))
    if context.yaw_rate_deg_s > cfg.max_yaw_rate_deg_s:
        found.append(("yellow", "fast_turn"))
    if context.nearest_keyframe_s >= cfg.gap_yellow_from_s:
        found.append(("yellow", "far_from_keyframe"))
    level = max((lv for lv, _ in found), key=LEVELS.index, default="green")
    return level, tuple(reason for _, reason in found)
