"""Keyframe-only propagation. All public outputs use global coordinates.

Dimensions are locked to the first keyframe; center/yaw at keyframes are kept.
Tracks cover only the inclusive first/last keyframe interval: no extrapolation.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
import math
from typing import Mapping, Sequence

import numpy as np
from pyquaternion import Quaternion

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle
from evaluation.scoring import Method
from propagation.geometry import reframe_box

METHODS = ("A", "baseline", "B", "C")
# Opt-in only: BEV, the 41-frame demo and T22 plots fix their method list to METHODS.
# D: ego-pose + cubic Hermite (Catmull-Rom) through neighbouring keyframes, 08/12.
EXPERIMENTAL_METHODS = ("D",)
ALL_METHODS = METHODS + EXPERIMENTAL_METHODS


@dataclass(frozen=True)
class FrameContext:
    frame_id: str
    timestamp: float  # seconds, LiDAR timestamp
    global_from_lidar: np.ndarray

    def __post_init__(self) -> None:
        matrix = np.array(self.global_from_lidar, dtype=float, copy=True)
        if not self.frame_id or not math.isfinite(self.timestamp):
            raise ValueError("Frame requires a nonempty ID and finite timestamp")
        if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
            raise ValueError("global_from_lidar must be a finite 4x4 matrix")
        rotation = matrix[:3, :3]
        if (not np.allclose(matrix[3], [0, 0, 0, 1], atol=1e-8, rtol=0)
                or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-8, rtol=0)
                or not np.isclose(np.linalg.det(rotation), 1, atol=1e-8, rtol=0)):
            raise ValueError("global_from_lidar must be a rigid transform")
        matrix.setflags(write=False)
        object.__setattr__(self, "global_from_lidar", matrix)


def interpolate_yaw_shortest_path(start: float, end: float, alpha: float) -> float:
    """Interpolate radians along the shortest arc; reject extrapolation."""
    if not all(math.isfinite(v) for v in (start, end, alpha)) or not 0 <= alpha <= 1:
        raise ValueError("Yaw and alpha must be finite; alpha must be in [0, 1]")
    return wrap_angle(start + alpha * wrap_angle(end - start))


def _unwrapped_yaws(track: Sequence[Cuboid]) -> list[float]:
    """Keyframe yaws made continuous: each step takes the shortest arc, as C does between two keyframes."""
    yaws = [track[0].yaw]
    for box in track[1:]:
        yaws.append(yaws[-1] + wrap_angle(box.yaw - yaws[-1]))
    return yaws


def hermite_between_keyframes(values: Sequence[float], times: Sequence[float], index: int, timestamp: float) -> float:
    """Cubic Hermite value at `timestamp` in [times[index], times[index + 1]].

    Tangents are non-uniform Catmull-Rom: the slope between the neighbouring keyframes, one-sided
    at the track ends. With two keyframes this is exactly C's straight line; with more it follows
    constant acceleration exactly on evenly spaced keyframes and bends through turns.
    """
    n = len(values)
    if n < 2 or not 0 <= index < n - 1 or not times[index] <= timestamp <= times[index + 1]:
        raise ValueError("timestamp must lie between keyframes index and index + 1")

    def slope(i: int) -> float:
        lo, hi = max(i - 1, 0), min(i + 1, n - 1)
        return (values[hi] - values[lo]) / (times[hi] - times[lo])

    h = times[index + 1] - times[index]
    s = (timestamp - times[index]) / h
    return ((2 * s**3 - 3 * s**2 + 1) * values[index] + (s**3 - 2 * s**2 + s) * h * slope(index)
            + (-2 * s**3 + 3 * s**2) * values[index + 1] + (s**3 - s**2) * h * slope(index + 1))


def validate_frames(frames: Sequence[FrameContext]) -> dict[str, FrameContext]:
    if not frames:
        raise ValueError("At least one frame is required")
    indexed: dict[str, FrameContext] = {}
    previous = -math.inf
    for frame in frames:
        if frame.frame_id in indexed or frame.timestamp <= previous:
            raise ValueError("Frame IDs must be unique and timestamps strictly increasing")
        indexed[frame.frame_id] = frame
        previous = frame.timestamp
    return indexed


def _validate_box(box: Cuboid, obj: str, frame: FrameContext) -> None:
    box.validate()
    values = (box.center_x, box.center_y, box.center_z, box.yaw,
              box.dimension_length, box.dimension_width, box.dimension_height)
    if not obj or box.object_id != obj or box.coordinate_frame != "global":
        raise ValueError("Keyframes must match their object ID and use global coordinates")
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Keyframe geometry must be finite")
    if box.timestamp is None or not math.isfinite(box.timestamp):
        raise ValueError("Keyframe requires a finite timestamp in seconds")
    if not math.isclose(box.timestamp, frame.timestamp, abs_tol=1e-6, rel_tol=0):
        raise ValueError(f"Keyframe timestamp disagrees with frame {frame.frame_id}")


def _local_geometry(box: Cuboid, frame: FrameContext) -> tuple[np.ndarray, Quaternion]:
    return reframe_box(
        np.array([box.center_x, box.center_y, box.center_z]),
        Quaternion(axis=[0, 0, 1], radians=box.yaw),
        np.linalg.inv(frame.global_from_lidar),
    )


def propagate_tracks(
    keyframes: Mapping[str, Sequence[Cuboid]],
    frames: Sequence[FrameContext],
    method: str,
) -> dict[tuple[str, str], Cuboid]:
    """A: LiDAR hold; baseline: LiDAR interpolation; B: global hold; C: global interpolation;
    D (experimental): global cubic Hermite through neighbouring keyframes (x, y, yaw; z linear as in C).

    Only keyframe boxes and sensor metadata are accepted, never intermediate GT.
    A retains the full local quaternion while copying. The baseline interpolates
    local yaw only, matching the project's upright cuboid representation.
    Re-running with edited keyframes regenerates the entire affected track.
    """
    if method not in ALL_METHODS:
        raise ValueError(f"Unknown method {method!r}; choose {ALL_METHODS}")
    by_frame = validate_frames(frames)
    order = {frame.frame_id: i for i, frame in enumerate(frames)}
    output: dict[tuple[str, str], Cuboid] = {}
    for obj, supplied in keyframes.items():
        if not supplied:
            raise ValueError(f"Missing keyframes for {obj}")
        seen: set[str] = set()
        for box in supplied:
            if box.frame_id not in by_frame:
                raise ValueError(f"Unknown keyframe {box.frame_id}")
            if box.frame_id in seen:
                raise ValueError(f"Duplicate keyframe {box.frame_id} for {obj}")
            seen.add(box.frame_id)
            _validate_box(box, obj, by_frame[box.frame_id])
        track = sorted(supplied, key=lambda b: order[b.frame_id])
        times = [by_frame[b.frame_id].timestamp for b in track]
        if method == "D":
            xs, ys = [b.center_x for b in track], [b.center_y for b in track]
            yaws = _unwrapped_yaws(track)
        seed = track[0]
        dimensions = dict(dimension_length=seed.dimension_length,
                          dimension_width=seed.dimension_width,
                          dimension_height=seed.dimension_height)
        for frame in frames[order[seed.frame_id]:order[track[-1].frame_id] + 1]:
            left_index = bisect_right(times, frame.timestamp) - 1
            left = track[left_index]
            if frame.frame_id == left.frame_id:
                output[obj, frame.frame_id] = replace(left, **dimensions)
                continue
            right = track[left_index + 1]
            alpha = (frame.timestamp - times[left_index]) / (times[left_index + 1] - times[left_index])
            if method in ("A", "baseline"):
                center, rotation = _local_geometry(left, by_frame[left.frame_id])
                if method == "baseline":
                    end_center, end_rotation = _local_geometry(right, by_frame[right.frame_id])
                    center = center + alpha * (end_center - center)
                    rotation = Quaternion(axis=[0, 0, 1], radians=interpolate_yaw_shortest_path(
                        rotation.yaw_pitch_roll[0], end_rotation.yaw_pitch_roll[0], alpha))
                center, rotation = reframe_box(center, rotation, frame.global_from_lidar)
                yaw = rotation.yaw_pitch_roll[0]
            else:
                center = np.array([left.center_x, left.center_y, left.center_z])
                yaw = left.yaw
                if method in ("C", "D"):
                    end_center = np.array([right.center_x, right.center_y, right.center_z])
                    center = center + alpha * (end_center - center)
                    yaw = interpolate_yaw_shortest_path(left.yaw, right.yaw, alpha)
                if method == "D":  # keep C's height, bend the footprint and heading
                    center[0] = hermite_between_keyframes(xs, times, left_index, frame.timestamp)
                    center[1] = hermite_between_keyframes(ys, times, left_index, frame.timestamp)
                    yaw = wrap_angle(hermite_between_keyframes(yaws, times, left_index, frame.timestamp))
            output[obj, frame.frame_id] = replace(
                left, frame_id=frame.frame_id, timestamp=frame.timestamp,
                center_x=float(center[0]), center_y=float(center[1]), center_z=float(center[2]),
                yaw=float(yaw), source={"A": "copy_box", "B": "ego_pose"}.get(method, "interpolation"),
                **dimensions,
            )
    return output


def evaluation_methods(frames: Sequence[FrameContext]) -> dict[str, Method]:
    """Adapters for evaluation.scoring.keyframe_budget_curve (metadata in closure)."""
    by_frame = validate_frames(frames)

    def adapter(method: str) -> Method:
        def run(keyframes: dict[str, list[Cuboid]], frame_ids: list[str]) -> dict[tuple[str, str], Cuboid]:
            unknown = set(frame_ids) - by_frame.keys()
            if unknown:
                raise ValueError(f"Missing frame metadata: {sorted(unknown)}")
            return propagate_tracks(keyframes, [by_frame[f] for f in frame_ids], method)
        return run

    return {method: adapter(method) for method in METHODS}
