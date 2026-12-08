"""Analytical trajectories exercise the methods without requiring nuScenes data."""
from dataclasses import replace
import math

import numpy as np
import pytest

from evaluation.cuboid import Cuboid, index_boxes
from evaluation.scoring import EvalConfig, keyframe_budget_curve
from propagation.geometry import Pose
from propagation.methods import (
    FrameContext, METHODS, evaluation_methods, interpolate_yaw_shortest_path, propagate_tracks,
)


def frame(fid, timestamp, x=0, yaw=0):
    return FrameContext(fid, timestamp, Pose((x, 0, 0),
                        (math.cos(yaw / 2), 0, 0, math.sin(yaw / 2))).matrix())


def box(fid, time_s, x=10, yaw=0, obj="car", **kwargs):
    return replace(Cuboid(obj, fid, x, 0, 0, 4, 2, 1.5, yaw, "global", "manual",
                          "vehicle.car", time_s), **kwargs)


@pytest.mark.parametrize("method", METHODS)
def test_keyframes_preserve_geometry_and_lock_dimensions(method):
    frames = [frame("a", 0), frame("b", 1), frame("c", 2)]
    start, end = box("a", 0), box("c", 2, x=14, yaw=0.5, dimension_length=5)
    pred = propagate_tracks({"car": [end, start]}, frames, method)
    assert pred["car", "a"] == start
    assert pred["car", "c"] == replace(end, dimension_length=4)
    assert all(b.dimension_length == 4 and b.object_id == "car" for b in pred.values())


def test_c_interpolates_irregular_timestamps_and_yaw_wrap():
    frames = [frame("a", 0), frame("b", 0.5), frame("c", 2)]
    pred = propagate_tracks({"car": [box("a", 0, yaw=math.radians(179)),
                                     box("c", 2, x=18, yaw=math.radians(-179))]}, frames, "C")
    middle = pred["car", "b"]
    assert middle.center_x == pytest.approx(12)
    assert math.degrees(middle.yaw) == pytest.approx(179.5)
    assert middle.timestamp == 0.5 and middle.source == "interpolation"


def test_static_object_under_translating_and_turning_ego():
    frames = [frame("a", 0), frame("b", 1, 2, math.pi / 2), frame("c", 2, 4, math.pi)]
    seeds = {"car": [box("a", 0), box("c", 2)]}
    for method in ("B", "C"):
        middle = propagate_tracks(seeds, frames, method)["car", "b"]
        assert middle.center_x == pytest.approx(10)
        assert middle.center_y == pytest.approx(0)
        assert middle.yaw == pytest.approx(0)
    a = propagate_tracks(seeds, frames, "A")["car", "b"]
    assert a.center_x == pytest.approx(2)
    assert a.center_y == pytest.approx(10)
    assert a.yaw == pytest.approx(math.pi / 2)
    baseline = propagate_tracks(seeds, frames, "baseline")["car", "b"]
    assert abs(baseline.center_x - 10) > 1


def test_moving_object_c_beats_hold_and_matches_sensor_interpolation_without_rotation():
    frames = [frame("a", 0), frame("b", 1, 1), frame("c", 2, 2)]
    seeds = {"car": [box("a", 0), box("c", 2, x=14)]}
    expected = {"A": 11, "baseline": 12, "B": 10, "C": 12}
    for method, x in expected.items():
        assert propagate_tracks(seeds, frames, method)["car", "b"].center_x == pytest.approx(x)


def test_editing_keyframe_recomputes_track_without_mutating_input():
    frames = [frame(str(i), i) for i in range(5)]
    original = [box("0", 0), box("4", 4, x=14)]
    before = propagate_tracks({"car": original}, frames, "C")
    after = propagate_tracks({"car": [*original, box("2", 2, x=20)]}, frames, "C")
    assert before["car", "1"].center_x == 11
    assert after["car", "1"].center_x == pytest.approx(17.25)
    assert 14 < after["car", "3"].center_x < 20
    assert original[0].center_x == 10


def test_multiple_objects_and_no_extrapolation():
    frames = [frame(str(i), i) for i in range(5)]
    pred = propagate_tracks({"car": [box("1", 1), box("3", 3)],
                             "bike": [box("2", 2, obj="bike")]}, frames, "C")
    assert set(pred) == {("car", "1"), ("car", "2"), ("car", "3"), ("bike", "2")}


@pytest.mark.parametrize("bad,match", [
    ([], "Missing"),
    ([box("a", 0), box("a", 0)], "Duplicate"),
    ([box("unknown", 0)], "Unknown"),
    ([box("a", 1)], "timestamp"),
    ([box("a", 0, timestamp=None)], "timestamp"),
    ([box("a", 0, coordinate_frame="lidar_t")], "global"),
    ([box("a", 0, center_x=float("nan"))], "finite"),
    ([box("a", 0, dimension_width=-1)], "duong"),
])
def test_invalid_keyframes_fail(bad, match):
    with pytest.raises(ValueError, match=match):
        propagate_tracks({"car": bad}, [frame("a", 0)], "C")


def test_invalid_timeline_and_pose_fail():
    for frames in ([frame("a", 0), frame("a", 1)], [frame("a", 1), frame("b", 0)], []):
        with pytest.raises(ValueError):
            propagate_tracks({}, frames, "C")
    with pytest.raises(ValueError, match="rigid"):
        FrameContext("a", 0, np.diag([2, 1, 1, 1]))
    with pytest.raises(ValueError, match="Unknown method"):
        propagate_tracks({}, [frame("a", 0)], "D")


def test_yaw_rejects_extrapolation_and_nonfinite():
    assert abs(interpolate_yaw_shortest_path(math.radians(179), math.radians(-179), 0.5)) == pytest.approx(math.pi)
    for alpha in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError):
            interpolate_yaw_shortest_path(0, 1, alpha)


def test_methods_plug_into_existing_budget_runner():
    frames = [frame(str(i), i / 2) for i in range(41)]
    gt = index_boxes(box(f.frame_id, f.timestamp, x=10 + f.timestamp) for f in frames)
    rows = keyframe_budget_curve(gt, [f.frame_id for f in frames], evaluation_methods(frames), EvalConfig.load())
    assert {r["gap_s"] for r in rows} == {0.5, 1, 2, 4, 8}
    c = next(r for r in rows if r["method"] == "C" and r["gap_s"] == 8 and r["level"] == "strict" and r["group"] == "all")
    b = next(r for r in rows if r["method"] == "B" and r["gap_s"] == 8 and r["level"] == "strict" and r["group"] == "all")
    assert c["n_auto_ok"] == 37
    assert b["n_auto_ok"] == 0
