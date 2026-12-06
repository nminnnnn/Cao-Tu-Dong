"""T15 review levels: rules, point counting parity and the CLI on a tiny synthetic clip."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
import pytest

from evaluation.cuboid import Cuboid
from propagation.confidence import ConfidenceConfig, KeyframeContext, PointIndex, assess, keyframe_context
from propagation.openscene_loader import count_points_in_boxes

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_t15  # noqa: E402

CONFIG = ConfidenceConfig.load()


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
                                      "--out", str(out), "--gap", "2", "--method", "C"])
    run_t15.main()
    rows = {r["frame_id"]: r for r in csv.DictReader((out / "confidence.csv").open(encoding="utf-8"))}
    assert set(rows) == {"f1", "f2", "f3", "f5", "f6", "f7"}  # f0, f4, f8 are keyframes
    assert (rows["f2"]["level"], rows["f2"]["reasons"]) == ("red", "ghost_suspect")
    assert rows["f1"]["level"] == "green" and rows["f1"]["reasons"] == ""
    assert rows["f2"]["clip_id"] == "clip" and rows["f2"]["method"] == "C" and rows["f2"]["object_id"] == "car"
    checks = list(csv.DictReader((out / "level_vs_error.csv").open(encoding="utf-8")))
    assert {r["level"] for r in checks} == {"green", "red"} and (out / "meta.json").is_file()
