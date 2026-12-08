"""T15 review levels: rules, point counting parity and the CLI on a tiny synthetic clip."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
import pytest

from evaluation.cuboid import Cuboid
from propagation.confidence import V1_CONFIG, ConfidenceConfig, KeyframeContext, PointIndex, assess, keyframe_context
from propagation.openscene_loader import count_points_in_boxes

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_t15  # noqa: E402

CONFIG = ConfidenceConfig.load(V1_CONFIG)  # v1 rules; v2 tests are at the end


def cuboid(frame="f0", t=0.0, x=0.0, y=0.0, yaw=0.0, category="vehicle", source="manual"):
    return Cuboid(object_id="car", frame_id=frame, center_x=x, center_y=y, center_z=0.0,
                  dimension_length=4.0, dimension_width=2.0, dimension_height=1.5, yaw=yaw,
                  coordinate_frame="global", source=source, category=category, timestamp=t)


def context(near_s=0.5, speed=0.0, yaw_rate=0.0):
    return KeyframeContext(near_s, cuboid(), speed, yaw_rate)


def test_point_index_matches_the_reference_counter_at_large_coordinates():
    rng = np.random.default_rng(1)
    origin = np.array([664000.0, 3998000.0, 600.0])
    pose = np.eye(4)
    pose[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    pose[:3, 3] = origin
    points = rng.uniform(-20, 20, (4000, 3))
    points[::7] = np.nan  # non-finite returns are ignored by both
    index = PointIndex(points, pose)
    boxes = [cuboid(x=origin[0] + dx, y=origin[1] + dy, yaw=yaw)
             for dx, dy, yaw in [(0, 0, 0.3), (-5, 4, 1.2), (9, -7, -2.0), (50, 50, 0.0)]]
    boxes = [Cuboid(**{**b.__dict__, "center_z": origin[2]}) for b in boxes]
    expected = count_points_in_boxes(points, pose, [
        dict(center_x=b.center_x, center_y=b.center_y, center_z=b.center_z, yaw=b.yaw,
             dimension_length=b.dimension_length, dimension_width=b.dimension_width,
             dimension_height=b.dimension_height) for b in boxes])
    assert [index.count(b) for b in boxes] == expected and sum(expected) > 0


@pytest.mark.parametrize("points,reference,ctx,level,reasons", [
    (40, 40, context(), "green", ()),
    (30, 40, context(), "green", ()),
    (0, 40, context(), "red", ("ghost_suspect",)),
    (3, 40, context(), "red", ("low_lidar_points", "lidar_drop")),   # 3/40 < 0.2
    (5, 40, context(), "red", ("lidar_drop",)),                      # 5/40 < 0.2, above the low-point cut
    (15, 40, context(), "yellow", ("lidar_drop",)),                  # 0.2 <= 0.375 < 0.5
    (3, 6, context(), "yellow", ("low_lidar_points",)),              # reference too small for a ratio
    (40, 40, context(speed=36.0), "yellow", ("fast_object",)),
    (40, 40, context(yaw_rate=91.0), "yellow", ("fast_turn",)),
    (40, 40, context(near_s=2.0), "yellow", ("far_from_keyframe",)),
])
def test_rules(points, reference, ctx, level, reasons):
    assert assess("vehicle", points, reference, ctx, CONFIG) == (level, reasons)


def test_level_is_the_worst_reason_and_green_has_no_reason():
    assert assess("vehicle", 40, 40, context(), CONFIG) == ("green", ())
    assert assess("vehicle", 2, 40, context(near_s=3.0), CONFIG)[0] == "red"
    level, reasons = assess("vehicle", 0, 40, context(near_s=3.0), CONFIG)
    assert level == "red" and "far_from_keyframe" in reasons and "lidar_drop" not in reasons


def test_speed_limit_uses_the_most_specific_segment():
    assert CONFIG.speed_limit("pedestrian") == 4.0
    assert CONFIG.speed_limit("human.pedestrian.adult") == 4.0
    assert CONFIG.speed_limit("vehicle.bicycle") == 15.0
    assert CONFIG.speed_limit("vehicle.car") == 35.0
    assert CONFIG.speed_limit("czone_sign") == 35.0
    assert assess("pedestrian", 40, 40, context(speed=5.0), CONFIG)[1] == ("fast_object",)


def test_keyframe_context_reads_speed_and_yaw_rate_between_keyframes():
    left, right = cuboid("a", 0.0, x=0.0, yaw=0.0), cuboid("b", 2.0, x=6.0, yaw=np.pi / 2)
    got = keyframe_context([right, left], 0.5)
    assert got.nearest_keyframe.frame_id == "a" and got.nearest_keyframe_s == pytest.approx(0.5)
    assert got.speed_mps == pytest.approx(3.0) and got.yaw_rate_deg_s == pytest.approx(45.0)
    alone = keyframe_context([left], 1.0)
    assert (alone.speed_mps, alone.yaw_rate_deg_s, alone.nearest_keyframe_s) == (0.0, 0.0, 1.0)


@pytest.mark.parametrize("edit", [
    lambda raw: raw["points"].update(red_max=5),
    lambda raw: raw["points"].update(ratio_red_below=0.9),
    lambda raw: raw["motion"]["max_speed_mps"].pop("default"),
])
def test_invalid_config_is_rejected(tmp_path, edit):
    raw = json.loads(Path(run_t15.CONFIDENCE_CONFIG).read_text(encoding="utf-8"))
    edit(raw)
    (tmp_path / "c.json").write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        ConfidenceConfig.load(tmp_path / "c.json")


def write_pcd(path, xyz):
    header = (f"VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH {len(xyz)}\n"
              f"HEIGHT 1\nPOINTS {len(xyz)}\nDATA binary\n")
    path.write_bytes(header.encode("ascii") + np.asarray(xyz, dtype="<f4").tobytes())


def test_cli_flags_the_box_without_lidar_and_keeps_keyframes_out(tmp_path, monkeypatch):
    clip, data = tmp_path / "in" / "clip", tmp_path / "data"
    clip.mkdir(parents=True)
    data.mkdir()
    identity = np.eye(4).tolist()
    rng = np.random.default_rng(0)
    manifest, boxes = [], []
    for i in range(9):
        inside = rng.uniform(-0.4, 0.4, (40, 3)) * [4.0, 2.0, 1.5] + [5.0, 0.0, 0.0]
        write_pcd(data / f"f{i}.pcd", np.array([[50.0, 50.0, 0.0]]) if i == 2 else inside)
        manifest.append(dict(frame_id=f"f{i}", timestamp_us=i * 500_000, lidar_path=f"f{i}.pcd",
                             global_from_lidar=identity))
        boxes.append(dict(object_id="car", frame_id=f"f{i}", timestamp=i * 0.5, center_x=5.0, center_y=0.0,
                          center_z=0.0, dimension_length=4.0, dimension_width=2.0, dimension_height=1.5,
                          yaw=0.0, coordinate_frame="global", source="manual", category="vehicle"))
    (clip / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (clip / "scene_gt.json").write_text(json.dumps(boxes), encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["run_t15.py", "--input", str(tmp_path / "in"), "--data", str(data),
                                      "--out", str(out), "--gap", "2", "--method", "C",
                                      "--config", str(V1_CONFIG)])
    run_t15.main()
    rows = {r["frame_id"]: r for r in csv.DictReader((out / "confidence.csv").open(encoding="utf-8"))}
    assert set(rows) == {"f1", "f2", "f3", "f5", "f6", "f7"}  # f0, f4, f8 are keyframes
    assert (rows["f2"]["level"], rows["f2"]["reasons"]) == ("red", "ghost_suspect")
    assert rows["f1"]["level"] == "green" and rows["f1"]["reasons"] == ""
    assert rows["f2"]["clip_id"] == "clip" and rows["f2"]["method"] == "C" and rows["f2"]["object_id"] == "car"
    checks = list(csv.DictReader((out / "level_vs_error.csv").open(encoding="utf-8")))
    assert {r["level"] for r in checks} == {"green", "red"} and (out / "meta.json").is_file()


# ---- v2: position checks (08/12) ----
from propagation.confidence import (V2_CONFIG, BoxSignals, apply_fit, assess_signals,  # noqa: E402
                                    fit_template, motion_disagreement)
from evaluation.review_metrics import reason_table, summarize  # noqa: E402

V2 = ConfidenceConfig.load(V2_CONFIG)


def car_outline(rng, n=150):
    """Returns from the rear face and left side of a 4 x 2 m car, in its own frame: what one LiDAR sees."""
    rear = np.column_stack((np.full(n // 2, -2.0), rng.uniform(-1, 1, n // 2)))
    side = np.column_stack((rng.uniform(-2, 2, n - n // 2), np.full(n - n // 2, 1.0)))
    return np.vstack((rear, side)) + rng.normal(0, 0.02, (n, 2))


def test_v2_config_keeps_v1_point_rules_and_drops_the_time_rule():
    assert run_t15.CONFIDENCE_CONFIG == V2_CONFIG  # run_t15 uses v2 unless --config says otherwise
    assert V2.gap_yellow_from_s is None and V2.fit is not None and V2.motion_check is not None
    for name in ("points_red_max", "points_yellow_max", "ratio_min_reference", "ratio_yellow_below", "ratio_red_below"):
        assert getattr(V2, name) == getattr(CONFIG, name)
    assert assess("vehicle", 40, 40, context(near_s=6.0), V2) == ("green", ())


def test_fit_recovers_how_far_the_box_is_off():
    rng = np.random.default_rng(3)
    template = car_outline(rng)
    angle = np.radians(3.0)
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    scene = car_outline(rng) @ rot.T + [0.8, -0.2]  # the object sits 0.8 m ahead, 0.2 m right of the box
    fit = fit_template(template, scene, V2.fit)
    assert fit.dx_m == pytest.approx(0.8, abs=0.08) and fit.dy_m == pytest.approx(-0.2, abs=0.08)
    assert fit.dyaw_deg == pytest.approx(3.0, abs=1.0) and fit.inlier_fraction > 0.9
    assert fit_template(template[:10], scene, V2.fit) is None  # too few points to say anything


def test_fit_through_the_point_index_suggests_the_right_edit():
    rng = np.random.default_rng(4)
    yaw, true_xy = 0.7, np.array([664010.0, 3998005.0])
    c, s = np.cos(yaw), np.sin(yaw)
    obj = car_outline(rng, 300) @ np.array([[c, -s], [s, c]]).T + true_xy
    ground = np.column_stack((rng.uniform(-8, 8, (500, 2)) + true_xy, np.full(500, -0.74)))
    points = np.vstack((np.column_stack((obj, rng.uniform(-0.4, 0.6, len(obj)))), ground))
    index = PointIndex(points, np.eye(4))
    truth = cuboid(x=true_xy[0], y=true_xy[1], yaw=yaw)
    slid = cuboid(x=true_xy[0] - 1.2 * c, y=true_xy[1] - 1.2 * s, yaw=yaw)  # 1.2 m behind, still on the rear face
    template = index.local_xy(truth, V2.fit.template_margin_m, V2.fit.ground_clearance_m)
    assert len(template) == len(obj)  # the ground ring is cut by the clearance
    fit = fit_template(template, index.local_xy(slid, V2.fit.search_margin_m, V2.fit.ground_clearance_m), V2.fit)
    assert fit.shift_m == pytest.approx(1.2, abs=0.1)
    fixed = apply_fit(slid, fit)
    assert np.hypot(fixed.center_x - truth.center_x, fixed.center_y - truth.center_y) < 0.1
    # v1 still calls it green: the slid box holds enough points
    assert index.count(slid) >= 0.5 * index.count(truth)
    signals = BoxSignals(index.count(slid), index.count(truth), 0.5, 0.0, 0.0, fit.shift_m, fit.dyaw_deg, 0.0, 0.0)
    assert assess_signals("vehicle", signals, CONFIG)[0] == "green"
    assert assess_signals("vehicle", signals, V2) == ("red", ("point_misfit",))


def test_motion_disagreement_compares_with_the_neighbouring_keyframe_pairs():
    straight = [cuboid(f"k{i}", 2.0 * i, x=6.0 * i) for i in range(4)]  # 3 m/s, keyframes every 2 s
    between = cuboid("p", 3.0, x=9.0)
    assert motion_disagreement(straight, between) == pytest.approx((0.0, 0.0), abs=1e-9)
    held = cuboid("p", 3.0, x=6.0)  # B: hold the left keyframe
    assert motion_disagreement(straight, held)[0] == pytest.approx(3.0)
    braking = [cuboid("k0", 0.0, x=0.0), cuboid("k1", 2.0, x=6.0), cuboid("k2", 4.0, x=8.0), cuboid("k3", 6.0, x=8.0)]
    interp = cuboid("p", 3.0, x=7.0)  # C between k1 and k2; the pair before says 9 m, the pair after 6 m
    assert motion_disagreement(braking, interp)[0] == pytest.approx(2.0)
    assert motion_disagreement(braking[:2], cuboid("p", 1.0, x=3.0)) == (0.0, 0.0)  # one pair: nothing to compare


@pytest.mark.parametrize("fit_shift,fit_rot,motion_m,motion_deg,level,reasons", [
    (0.1, 1.0, 0.1, 1.0, "green", ()),
    (0.31, 1.0, 0.1, 1.0, "yellow", ("point_misfit",)),
    (0.1, 6.0, 0.1, 1.0, "yellow", ("point_misfit",)),
    (1.01, 1.0, 0.1, 1.0, "red", ("point_misfit",)),
    (None, None, 0.31, 1.0, "yellow", ("motion_mismatch",)),
    (None, None, 0.1, 5.5, "yellow", ("motion_mismatch",)),
])
def test_v2_rules(fit_shift, fit_rot, motion_m, motion_deg, level, reasons):
    signals = BoxSignals(40, 40, 3.0, 0.0, 0.0, fit_shift, fit_rot, motion_m, motion_deg)
    assert assess_signals("vehicle", signals, V2) == (level, reasons)


def test_review_metrics_on_four_boxes():
    def row(level, ok, reasons=(), fix=None):
        return dict(level=level, reasons=reasons, ok={"strict": ok}, fix_ok={"strict": fix})
    rows = [row("green", True), row("green", False), row("yellow", False, ("point_misfit",), True),
            row("red", True, ("point_misfit",), False)]
    got = summarize(rows, "strict")
    assert (got["review_pct"], got["false_green_pct"], got["catch_pct"], got["flag_precision_pct"]) == (50.0, 50.0, 50.0, 50.0)
    assert (got["residual_error_pct"], got["error_rate_pct"], got["lift"]) == (25.0, 50.0, 1.0)
    assert (got["n_fix_suggested_wrong"], got["fix_success_pct"], got["fix_breaks_pct"]) == (1, 100.0, 100.0)
    reasons = reason_table([{**r, "g": 1} for r in rows], "strict", ("g",))
    assert reasons == [dict(g=1, threshold="strict", reason="point_misfit", n_flagged=2, precision_pct=50.0,
                            share_of_wrong_pct=50.0, only_this_reason_wrong=1)]


def test_cli_v2_writes_signals_outcomes_and_relevels_to_v1(tmp_path, monkeypatch):
    import t15_review_metrics
    clip, data = tmp_path / "in" / "clip", tmp_path / "data"
    clip.mkdir(parents=True)
    data.mkdir()
    rng = np.random.default_rng(5)
    manifest, boxes = [], []
    for i in range(9):
        x = 5.0 + 1.0 * i + (0.6 if i in (3, 5) else 0.0)  # the object brakes and surges around f4
        car = car_outline(rng, 120) + [x, 0.0]
        write_pcd(data / f"f{i}.pcd", np.column_stack((car, rng.uniform(-0.3, 0.6, len(car)))))
        manifest.append(dict(frame_id=f"f{i}", timestamp_us=i * 500_000, lidar_path=f"f{i}.pcd",
                             global_from_lidar=np.eye(4).tolist()))
        boxes.append(dict(object_id="car", frame_id=f"f{i}", timestamp=i * 0.5, center_x=x, center_y=0.0,
                          center_z=0.0, dimension_length=4.0, dimension_width=2.0, dimension_height=1.5,
                          yaw=0.0, coordinate_frame="global", source="manual", category="vehicle"))
    (clip / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (clip / "scene_gt.json").write_text(json.dumps(boxes), encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["run_t15.py", "--input", str(tmp_path / "in"), "--data", str(data),
                                      "--out", str(out), "--gap", "2", "--method", "B", "C",
                                      "--config", str(V2_CONFIG)])
    run_t15.main()
    rows = {(r["method"], r["frame_id"]): r for r in csv.DictReader((out / "confidence.csv").open(encoding="utf-8"))}
    assert all(r["fit_shift_m"] != "" for r in rows.values())
    assert "ok_strict" not in next(iter(rows.values()))  # GT stays out of the file the BEV reads
    # B holds f0 while the car drives away: both new checks see it
    assert {"point_misfit", "motion_mismatch"} <= set(rows["B", "f3"]["reasons"].split(";"))
    # C follows the LiDAR displacement at f3. The keyframe-only motion
    # hypothesis still disagrees, while ICP sees little residual shift.
    c3 = rows["C", "f3"]
    assert (c3["level"], c3["reasons"]) == ("yellow", "motion_mismatch")
    assert float(c3["fit_shift_m"]) < V2.fit.yellow_shift_m
    outcomes = list(csv.DictReader((out / "box_outcome.csv").open(encoding="utf-8")))
    c3_out = next(o for o in outcomes if (o["method"], o["frame_id"]) == ("C", "f3"))
    assert (c3_out["ok_strict"], c3_out["fix_ok_strict"]) == ("True", "True")
    for name in ("review_metrics.csv", "reason_metrics.csv", "review_metrics_by_clip.csv",
                 "review_metrics_by_motion.csv"):
        assert (out / name).is_file()
    v1 = tmp_path / "as_v1"
    monkeypatch.setattr(sys, "argv", ["t15_review_metrics.py", "--run", str(out), "--config",
                                      str(V1_CONFIG), "--out", str(v1)])
    t15_review_metrics.main()
    signals = [t15_review_metrics.signals_from_row(r) for r in rows.values()]
    v1_levels = [assess_signals(r["category"], s, CONFIG)[0] for r, s in zip(rows.values(), signals)]
    assert "point_misfit" not in str(v1_levels) and (v1 / "review_metrics.csv").is_file()
