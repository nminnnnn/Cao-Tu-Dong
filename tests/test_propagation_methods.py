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
    assert after["car", "1"].center_x == 15
    assert after["car", "3"].center_x == 17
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
        propagate_tracks({}, [frame("a", 0)], "E")  # "D" became the experimental Hermite method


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


# ---- D (experimental, 08/12): cubic Hermite through neighbouring keyframes ----
from propagation.methods import ALL_METHODS, hermite_between_keyframes  # noqa: E402


def test_d_is_opt_in_and_keeps_keyframes():
    assert "D" not in METHODS and "D" in ALL_METHODS
    frames = [frame(f, t) for f, t in zip("abcde", (0, 1, 2, 3, 4))]
    keys = [box("a", 0), box("c", 2, x=14, yaw=0.3), box("e", 4, x=22, yaw=0.5)]
    pred = propagate_tracks({"car": keys}, frames, "D")
    assert [pred["car", k.frame_id] for k in keys] == keys
    assert pred["car", "b"].source == "interpolation"


def test_d_equals_c_with_two_keyframes():
    frames = [frame("a", 0), frame("b", 0.5), frame("c", 2)]
    keys = {"car": [box("a", 0, yaw=math.radians(179)), box("c", 2, x=18, yaw=math.radians(-179))]}
    c, d = propagate_tracks(keys, frames, "C")["car", "b"], propagate_tracks(keys, frames, "D")["car", "b"]
    assert (d.center_x, d.center_y, d.center_z) == pytest.approx((c.center_x, c.center_y, c.center_z))
    assert d.yaw == pytest.approx(c.yaw)


def test_d_follows_constant_acceleration_where_c_cuts_the_corner():
    times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0]
    frames = [frame(f"f{i}", t) for i, t in enumerate(times)]
    truth = {t: 2.0 * t + 0.5 * 1.5 * t * t for t in times}  # braking reversed: 1.5 m/s^2
    keys = [box(f"f{i}", t, x=truth[t]) for i, t in enumerate(times) if i % 4 == 0]  # every 2 s
    c, d = propagate_tracks({"car": keys}, frames, "C"), propagate_tracks({"car": keys}, frames, "D")
    inner = "f6"  # t = 3 s, between keyframes 2 s and 4 s: both neighbours exist
    assert abs(c["car", inner].center_x - truth[3.0]) == pytest.approx(0.75)  # a * h^2 / 8 = 1.5 * 4 / 8
    assert d["car", inner].center_x == pytest.approx(truth[3.0])


def test_d_bends_through_a_turn_and_wraps_yaw():
    radius, rate = 20.0, math.radians(30)  # 30 deg/s around the origin, heading along the circle
    times = [0.5 * i for i in range(17)]
    frames = [frame(f"f{i}", t) for i, t in enumerate(times)]

    def on_circle(i, t):
        a = math.pi * 0.9 + rate * t  # crosses +-180 deg heading
        return box(f"f{i}", t, x=radius * math.cos(a), center_y=radius * math.sin(a), yaw=a + math.pi / 2)
    gt = [on_circle(i, t) for i, t in enumerate(times)]
    keys = [b for i, b in enumerate(gt) if i % 4 == 0]
    c, d = propagate_tracks({"car": keys}, frames, "C"), propagate_tracks({"car": keys}, frames, "D")
    err = lambda p, g: math.hypot(p.center_x - g.center_x, p.center_y - g.center_y)
    inner = "f6"  # t = 3 s, between keyframes 2 s and 4 s
    assert err(c["car", inner], gt[6]) == pytest.approx(radius * (1 - math.cos(math.radians(30))))  # chord sag
    assert err(d["car", inner], gt[6]) < 0.25 * err(c["car", inner], gt[6])  # 0.51 m vs 2.68 m with 60 deg between keyframes
    yaw_gap = d["car", inner].yaw - gt[6].yaw
    assert abs(math.degrees(math.atan2(math.sin(yaw_gap), math.cos(yaw_gap)))) < 1.0


def test_hermite_rejects_a_timestamp_outside_the_segment():
    with pytest.raises(ValueError):
        hermite_between_keyframes([0.0, 1.0], [0.0, 1.0], 0, 1.5)
