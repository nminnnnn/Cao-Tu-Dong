"""T15: green/yellow/red review priority for propagated boxes.

Uses only LiDAR points, the hand-drawn keyframes and ego-pose metadata: never the
intermediate ground truth. A flag ranks boxes for review; it never deletes a label.
Thresholds live in configs/confidence*.json and are fixed before running on real data.

v1 (06/12) looked at how many points a box holds. That cannot see a box that slid half a car
length but still covers the dense face of the object. v2 (08/12) adds two position checks:

- point_misfit: align the object's LiDAR points from the nearest keyframe to the points around
  the proposed box (2-D ICP). The shift that aligns them estimates how far the box is off, and
  doubles as an edit suggestion for the reviewer.
- motion_mismatch: compare the proposed center/yaw with the other motions the keyframes allow
  (linear between the bracketing pair, constant velocity from the pair before and the pair
  after). If they disagree by more than the scoring tolerance, the keyframes cannot vouch for
  the box.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from scipy.spatial import cKDTree

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle

LEVELS = ("green", "yellow", "red")
V1_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "confidence.json"  # 06/12, kept to reproduce v1
V2_CONFIG = V1_CONFIG.with_name("confidence_v2.json")
DEFAULT_CONFIG = V2_CONFIG


@dataclass(frozen=True)
class FitConfig:
    """Template alignment. Distances in metres, angles in degrees."""
    min_points: int
    search_margin_m: float
    template_margin_m: float
    ground_clearance_m: float
    max_template_points: int
    correspondence_m: tuple[float, ...]
    iterations_per_stage: int
    yellow_shift_m: float
    yellow_rot_deg: float
    red_shift_m: float


@dataclass(frozen=True)
class MotionCheckConfig:
    yellow_m: float
    yellow_deg: float


@dataclass(frozen=True)
class ConfidenceConfig:
    points_red_max: int
    points_yellow_max: int
    ratio_min_reference: int
    ratio_yellow_below: float
    ratio_red_below: float
    max_speed_mps: Mapping[str, float]
    max_yaw_rate_deg_s: float
    gap_yellow_from_s: float | None
    fit: FitConfig | None = None
    motion_check: MotionCheckConfig | None = None

    @classmethod
    def load(cls, path: Path = V2_CONFIG) -> "ConfidenceConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        points, motion = raw["points"], raw["motion"]
        gap = raw["gap"]["yellow_from_s"]
        fit = motion_check = None
        if "fit" in raw:
            f = raw["fit"]
            fit = FitConfig(int(f["min_points"]), float(f["search_margin_m"]), float(f["template_margin_m"]),
                            float(f["ground_clearance_m"]),
                            int(f["max_template_points"]), tuple(float(v) for v in f["correspondence_m"]),
                            int(f["iterations_per_stage"]), float(f["yellow_shift_m"]),
                            float(f["yellow_rot_deg"]), float(f["red_shift_m"]))
            if fit.min_points < 3 or not fit.correspondence_m or fit.iterations_per_stage < 1:
                raise ValueError("fit needs min_points >= 3, a correspondence schedule and iterations >= 1")
            if not 0 < fit.yellow_shift_m <= fit.red_shift_m or fit.yellow_rot_deg <= 0:
                raise ValueError("Need 0 < fit.yellow_shift_m <= fit.red_shift_m and fit.yellow_rot_deg > 0")
        if "motion_check" in raw:
            m = raw["motion_check"]
            motion_check = MotionCheckConfig(float(m["yellow_m"]), float(m["yellow_deg"]))
            if motion_check.yellow_m <= 0 or motion_check.yellow_deg <= 0:
                raise ValueError("motion_check thresholds must be positive")
        cfg = cls(int(points["red_max"]), int(points["yellow_max"]), int(points["ratio_min_reference"]),
                  float(points["ratio_yellow_below"]), float(points["ratio_red_below"]),
                  {k: float(v) for k, v in motion["max_speed_mps"].items()},
                  float(motion["max_yaw_rate_deg_s"]), None if gap is None else float(gap),
                  fit, motion_check)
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

    def _box_local(self, box: Cuboid, margin_m: float) -> np.ndarray:
        """Points near the box in box coordinates: x along the heading, y to the left, z up from the center."""
        center = np.array([box.center_x, box.center_y, box.center_z]) - self.origin
        radius = math.hypot(box.dimension_length / 2 + margin_m, box.dimension_width / 2 + margin_m)
        near = self.tree.query_ball_point(center[:2], radius)
        if not near:
            return np.empty((0, 3))
        local = self.xyz[near] - center
        cos, sin = math.cos(box.yaw), math.sin(box.yaw)
        return np.column_stack((local[:, 0] * cos + local[:, 1] * sin,
                                -local[:, 0] * sin + local[:, 1] * cos, local[:, 2]))

    def count(self, box: Cuboid) -> int:
        local = self._box_local(box, 0.0)
        inside = ((np.abs(local[:, 0]) <= box.dimension_length / 2) & (np.abs(local[:, 1]) <= box.dimension_width / 2)
                  & (np.abs(local[:, 2]) <= box.dimension_height / 2))
        return int(inside.sum())

    def local_xy(self, box: Cuboid, margin_m: float, ground_clearance_m: float) -> np.ndarray:
        """Box-frame (x, y) of returns within `margin_m` of the box footprint, between
        `ground_clearance_m` above the box bottom and the box top. The clearance drops road returns,
        which would otherwise pull the alignment toward the ground plane."""
        local = self._box_local(box, margin_m)
        half_h = box.dimension_height / 2
        keep = ((np.abs(local[:, 0]) <= box.dimension_length / 2 + margin_m)
                & (np.abs(local[:, 1]) <= box.dimension_width / 2 + margin_m)
                & (local[:, 2] >= -half_h + ground_clearance_m) & (local[:, 2] <= half_h))
        return local[keep, :2]


@dataclass(frozen=True)
class FitResult:
    """Rigid 2-D move, in the proposed box's frame, that lays the keyframe points onto this frame's points.

    (dx_m, dy_m) is where the object's center appears to be relative to the proposed center;
    dyaw_deg is the heading correction. Applying them gives the suggested edit.
    """
    dx_m: float
    dy_m: float
    dyaw_deg: float
    n_template: int
    n_scene: int
    inlier_fraction: float

    @property
    def shift_m(self) -> float:
        return math.hypot(self.dx_m, self.dy_m)


def _rigid_2d(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Least-squares rotation and translation taking `source` onto `target` (Kabsch, no reflection)."""
    mu_s, mu_t = source.mean(axis=0), target.mean(axis=0)
    u, _, vt = np.linalg.svd((source - mu_s).T @ (target - mu_t))
    rotation = vt.T @ u.T
    if np.linalg.det(rotation) < 0:
        vt[-1] *= -1
        rotation = vt.T @ u.T
    return rotation, mu_t - rotation @ mu_s


def fit_template(template_xy: np.ndarray, scene_xy: np.ndarray, cfg: FitConfig) -> FitResult | None:
    """Trimmed point-to-point ICP from the identity, coarse to fine correspondence distance.

    Returns None when either side has fewer than `cfg.min_points` returns: too few points to
    estimate a position, which the point-count rules already flag.
    """
    if len(template_xy) < cfg.min_points or len(scene_xy) < cfg.min_points:
        return None
    template = template_xy
    if len(template) > cfg.max_template_points:  # evenly spaced subsample keeps runs reproducible
        template = template[np.linspace(0, len(template) - 1, cfg.max_template_points).astype(int)]
    tree = cKDTree(scene_xy)
    rotation, translation = np.eye(2), np.zeros(2)
    keep = np.zeros(len(template), dtype=bool)
    for distance in cfg.correspondence_m:
        for _ in range(cfg.iterations_per_stage):
            moved = template @ rotation.T + translation
            gap, index = tree.query(moved, distance_upper_bound=distance)
            keep = np.isfinite(gap)
            if keep.sum() < 3:
                break
            rotation, translation = _rigid_2d(template[keep], scene_xy[index[keep]])
    return FitResult(float(translation[0]), float(translation[1]),
                     math.degrees(math.atan2(rotation[1, 0], rotation[0, 0])),
                     len(template_xy), len(scene_xy), float(keep.mean()))


def apply_fit(box: Cuboid, fit: FitResult) -> Cuboid:
    """The suggested edit: move the box by the fitted shift (box frame -> global) and turn it."""
    cos, sin = math.cos(box.yaw), math.sin(box.yaw)
    return replace(box, center_x=box.center_x + fit.dx_m * cos - fit.dy_m * sin,
                   center_y=box.center_y + fit.dx_m * sin + fit.dy_m * cos,
                   yaw=wrap_angle(box.yaw + math.radians(fit.dyaw_deg)))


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


def _line_through(a: Cuboid, b: Cuboid, timestamp: float) -> tuple[float, float, float]:
    """(x, y, yaw) at `timestamp` on the constant-velocity motion through keyframes a and b.
    Outside [a, b] this extrapolates, which is the point: it is another motion the keyframes allow."""
    alpha = (timestamp - a.timestamp) / (b.timestamp - a.timestamp)
    return (a.center_x + alpha * (b.center_x - a.center_x), a.center_y + alpha * (b.center_y - a.center_y),
            a.yaw + alpha * wrap_angle(b.yaw - a.yaw))


def motion_disagreement(keyframes: Sequence[Cuboid], box: Cuboid) -> tuple[float, float]:
    """Largest BEV distance (m) and yaw gap (deg) between `box` and the motions its keyframes allow.

    The hypotheses are the line through the bracketing pair and, where they exist, the lines
    through the pair before and the pair after. BEV only: annotated heights jitter and
    extrapolating them would add noise without telling us about the footprint.
    """
    track = sorted(keyframes, key=lambda b: b.timestamp)
    if len(track) < 2 or box.timestamp is None:
        return 0.0, 0.0
    times = [b.timestamp for b in track]
    i = min(max(bisect_right(times, box.timestamp) - 1, 0), len(track) - 2)
    pairs = [(i, i + 1)] + ([(i - 1, i)] if i >= 1 else []) + ([(i + 1, i + 2)] if i + 2 < len(track) else [])
    worst_m = worst_deg = 0.0
    for a, b in pairs:
        x, y, yaw = _line_through(track[a], track[b], box.timestamp)
        worst_m = max(worst_m, math.hypot(box.center_x - x, box.center_y - y))
        worst_deg = max(worst_deg, abs(math.degrees(wrap_angle(box.yaw - yaw))))
    return worst_m, worst_deg


@dataclass(frozen=True)
class BoxSignals:
    """Everything the levels are computed from. None means the signal was not available."""
    points: int
    reference_points: int
    nearest_keyframe_s: float
    speed_mps: float
    yaw_rate_deg_s: float
    fit_shift_m: float | None = None
    fit_dyaw_deg: float | None = None
    motion_disagreement_m: float | None = None
    motion_disagreement_deg: float | None = None


def assess_signals(category: str, s: BoxSignals, cfg: ConfidenceConfig) -> tuple[str, tuple[str, ...]]:
    """Return (level, reasons). Level is the worst reason; no reason means green.
    Checks whose config section is absent (v1) are skipped."""
    found: list[tuple[str, str]] = []
    if s.points <= cfg.points_red_max:
        found.append(("red", "ghost_suspect"))  # nothing inside: occluded, out of range or vanished
    elif s.points <= cfg.points_yellow_max:
        found.append(("yellow", "low_lidar_points"))
    if s.points > cfg.points_red_max and s.reference_points >= cfg.ratio_min_reference:
        ratio = s.points / s.reference_points
        if ratio < cfg.ratio_red_below:
            found.append(("red", "lidar_drop"))
        elif ratio < cfg.ratio_yellow_below:
            found.append(("yellow", "lidar_drop"))
    if s.speed_mps > cfg.speed_limit(category):
        found.append(("yellow", "fast_object"))
    if s.yaw_rate_deg_s > cfg.max_yaw_rate_deg_s:
        found.append(("yellow", "fast_turn"))
    if cfg.gap_yellow_from_s is not None and s.nearest_keyframe_s >= cfg.gap_yellow_from_s:
        found.append(("yellow", "far_from_keyframe"))
    if cfg.fit is not None and s.fit_shift_m is not None:
        if s.fit_shift_m > cfg.fit.red_shift_m:
            found.append(("red", "point_misfit"))
        elif s.fit_shift_m > cfg.fit.yellow_shift_m or abs(s.fit_dyaw_deg or 0.0) > cfg.fit.yellow_rot_deg:
            found.append(("yellow", "point_misfit"))
    if cfg.motion_check is not None and s.motion_disagreement_m is not None:
        if (s.motion_disagreement_m > cfg.motion_check.yellow_m
                or (s.motion_disagreement_deg or 0.0) > cfg.motion_check.yellow_deg):
            found.append(("yellow", "motion_mismatch"))
    level = max((lv for lv, _ in found), key=LEVELS.index, default="green")
    return level, tuple(reason for _, reason in found)


def assess(category: str, points: int, reference_points: int, context: KeyframeContext,
           cfg: ConfidenceConfig) -> tuple[str, tuple[str, ...]]:
    """v1 entry point: point-count and keyframe-motion rules only."""
    return assess_signals(category, BoxSignals(points, reference_points, context.nearest_keyframe_s,
                                               context.speed_mps, context.yaw_rate_deg_s), cfg)
