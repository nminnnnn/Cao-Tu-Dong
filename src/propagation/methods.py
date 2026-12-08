"""Keyframe-only propagation. All public outputs use global coordinates.

Dimensions are locked to the first keyframe; center/yaw at keyframes are kept.
Tracks cover only the inclusive first/last keyframe interval: no extrapolation.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
import math
from pathlib import Path
from scipy.interpolate import PchipInterpolator
from propagation.template_fit import inside, fit, points_for
from typing import Mapping, Sequence

import numpy as np
from pyquaternion import Quaternion

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle
from evaluation.scoring import Method
from propagation.geometry import reframe_box

METHODS = ("A", "baseline", "B", "C")


@dataclass(frozen=True)
class FrameContext:
    frame_id: str
    timestamp: float  # seconds, LiDAR timestamp
    global_from_lidar: np.ndarray
    lidar_path: Path | None = None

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
    """A: LiDAR hold; baseline: LiDAR interpolation; B: global hold; C: global interpolation.

    C uses timestamp-based PCHIP in global XY, then matches scans from adjacent
    keyframes when LiDAR paths are supplied. No intermediate GT is used.
    A retains the full local quaternion while copying. The baseline interpolates
    local yaw only, matching the project's upright cuboid representation.
    Re-running with edited keyframes regenerates the entire affected track.
    """
    if method not in METHODS:
        raise ValueError(f"Unknown method {method!r}; choose {METHODS}")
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
        seed = track[0]
        dimensions = dict(dimension_length=seed.dimension_length,
                          dimension_width=seed.dimension_width,
                          dimension_height=seed.dimension_height)
        curve = None
        samples = {}
        if method == "C" and len(track) > 1:
            curve = PchipInterpolator(times, [(b.center_x, b.center_y) for b in track],
                                      extrapolate=False)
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
                if method == "C":
                    end_center = np.array([right.center_x, right.center_y, right.center_z])
                    center = center + alpha * (end_center - center)
                    yaw = interpolate_yaw_shortest_path(left.yaw, right.yaw, alpha)
            if method == "C":
                center[:2] = curve(frame.timestamp)
            proposal = replace(
                left, frame_id=frame.frame_id, timestamp=frame.timestamp,
                center_x=float(center[0]), center_y=float(center[1]), center_z=float(center[2]),
                yaw=float(yaw), source={"A": "copy_box", "B": "ego_pose"}.get(method, "interpolation"),
                **dimensions,
            )
            if method == "C" and frame.lidar_path is not None:
                for key in (left, right):
                    if key.frame_id not in samples:
                        samples[key.frame_id] = inside(points_for(by_frame[key.frame_id]), key)
                template = np.concatenate((samples[left.frame_id], samples[right.frame_id]))
                proposal = fit(proposal, points_for(frame), template)
            output[obj, frame.frame_id] = proposal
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
