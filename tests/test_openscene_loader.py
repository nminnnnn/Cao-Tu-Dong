"""OpenScene loader on synthetic records built with the converter's global -> ego formula."""
import json
import math
from pathlib import Path
import pickle
import subprocess
import sys

import numpy as np
from pyquaternion import Quaternion
import pytest

from evaluation.cuboid import Cuboid
from evaluation.geometry import iou_3d
from evaluation.scoring import EvalConfig
from propagation.openscene_loader import (choose_points_frame, count_points_in_boxes, load_frame,
                                          read_pcd_xyz, track_drift_m)

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = np.array([664000.0, 3998000.0, 600.0])  # nuPlan-sized UTM coordinates
LIDAR2EGO = np.eye(4)
LIDAR2EGO[:3, :3] = Quaternion(axis=[0, 0, 1], degrees=-90).rotation_matrix
LIDAR2EGO[:3, 3] = [1.5, 0.0, 1.8]
CAR = (ORIGIN + [20, 5, 1], (4.5, 1.9, 1.6), math.radians(170), "vehicle", "car")
WALKER = (ORIGIN + [8, -4, 1], (0.7, 0.6, 1.7), math.radians(-30), "pedestrian", "walker")


def record(index, ego_xy, ego_yaw_deg, objects=(CAR, WALKER)):
    ego_yaw = math.radians(ego_yaw_deg)
    ego2global = np.eye(4)
    ego2global[:3, :3] = Quaternion(axis=[0, 0, 1], radians=ego_yaw).rotation_matrix
    ego2global[:3, 3] = ORIGIN + [*ego_xy, 0]
    boxes = [[*(ego2global[:3, :3].T @ (center - ego2global[:3, 3])), *size, yaw - ego_yaw]
             for center, size, yaw, _, _ in objects]
    return dict(token=f"f{index}", timestamp=1_000_000_000 + index * 500_000,
                ego2global=ego2global, lidar2ego=LIDAR2EGO, lidar2global=ego2global @ LIDAR2EGO,
                anns=dict(gt_boxes=np.array(boxes), gt_names=[o[3] for o in objects],
                          track_tokens=[o[4] for o in objects]))


def records():
    """Ego drives forward, then turns 90 degrees; both objects are parked in global."""
    return [record(0, (0, 0), 0), record(1, (4, 0), 0), record(2, (8, 1), 45), record(3, (10, 5), 90)]


def write_pcd(path, xyz):
    header = (f"VERSION 0.7\nFIELDS x y z intensity ring\nSIZE 4 4 4 1 1\nTYPE F F F U U\n"
              f"COUNT 1 1 1 1 1\nWIDTH {len(xyz)}\nHEIGHT 1\nPOINTS {len(xyz)}\nDATA binary\n")
    data = np.zeros(len(xyz), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("i", "u1"), ("r", "u1")])
    data["x"], data["y"], data["z"] = xyz.T
    path.write_bytes(header.encode("ascii") + data.tobytes())


def points_in_frame(row, frame):
    """Sample returns well inside every object, expressed in the requested sensor frame."""
    rng = np.random.default_rng(0)
    cloud = []
    for center, size, yaw, _, _ in (CAR, WALKER):
        local = rng.uniform(-0.4, 0.4, (50, 3)) * size
        cloud.append(local @ Quaternion(axis=[0, 0, 1], radians=yaw).rotation_matrix.T + center)
    target_from_global = np.linalg.inv(row["ego2global"] if frame == "ego" else row["lidar2global"])
    return np.vstack(cloud) @ target_from_global[:3, :3].T + target_from_global[:3, 3]


def test_boxes_return_to_global_when_ego_moves_and_turns():
    for row in records():
        boxes = {b["object_id"]: b for b in load_frame(row).boxes}
        for center, size, yaw, name, track in (CAR, WALKER):
            box = boxes[track]
            np.testing.assert_allclose([box["center_x"], box["center_y"], box["center_z"]], center, atol=1e-6)
            assert math.isclose(math.remainder(box["yaw"] - yaw, math.tau), 0, abs_tol=1e-9)
            assert (box["dimension_length"], box["dimension_width"], box["dimension_height"]) == size
            assert box["category"] == name and box["coordinate_frame"] == "global"


def test_drift_check_separates_the_two_box_frames():
    assert track_drift_m(records(), "car", "ego") < 1e-6
    assert track_drift_m(records(), "car", "lidar") > 1.0
    with pytest.raises(ValueError, match="absent"):
        track_drift_m(records(), "nobody", "ego")


def test_invalid_annotations_are_rejected():
    row = record(0, (0, 0), 0)
    row["anns"]["track_tokens"] = ["car", "car"]
    with pytest.raises(ValueError, match="Duplicate"):
        load_frame(row)
    row["anns"]["track_tokens"] = ["car"]
    with pytest.raises(ValueError, match="Inconsistent"):
        load_frame(row)


def test_frame_without_objects_loads():
    assert load_frame(record(0, (0, 0), 0, objects=())).boxes == ()


@pytest.mark.parametrize("stored", ["ego", "lidar"])
def test_points_frame_is_recovered_from_hits(tmp_path, stored):
    row = record(0, (3, 2), 30)
    write_pcd(tmp_path / "a.pcd", points_in_frame(row, stored))
    points = read_pcd_xyz(tmp_path / "a.pcd")
    frame = load_frame(row)
    totals = {f: sum(count_points_in_boxes(points, frame.global_from(f), frame.boxes)) for f in ("ego", "lidar")}
    assert totals[stored] == 100
    assert choose_points_frame(totals, identical=False) == stored


def test_unclear_points_frame_is_an_error():
    for totals in ({"ego": 10, "lidar": 8}, {"ego": 0, "lidar": 0}):
        with pytest.raises(ValueError, match="points-frame"):
            choose_points_frame(totals, identical=False)


def test_categories_from_both_datasets_pick_the_right_threshold():
    cfg = EvalConfig.load()
    for name in ("pedestrian", "bicycle", "human.pedestrian.adult", "vehicle.motorcycle", "vehicle.bicycle"):
        assert cfg.is_vulnerable(name), name
    for name in ("vehicle", "vehicle.car", "traffic_cone", "barrier", "static_object.bicycle_rack", ""):
        assert not cfg.is_vulnerable(name), name
    with pytest.raises(ValueError, match="category"):
        cfg.is_vulnerable("Pedestrian")


def test_iou_stays_exact_at_large_global_coordinates():
    for yaw in np.linspace(-3, 3, 200):
        box = Cuboid("o", "f", 664000.37, 3998000.91, 1.0, 0.7, 0.6, 1.7, float(yaw), "global", "manual")
        assert iou_3d(box, box) == pytest.approx(1.0, abs=1e-7)


def test_script_output_runs_through_propagation_and_scoring(tmp_path):
    data, log = tmp_path / "data", records()
    data.mkdir()
    items = []
    for i, row in enumerate(log):
        write_pcd(data / f"{i}.pcd", points_in_frame(row, "ego"))
        items.append(dict(index=i, frame_id=row["token"], timestamp_us=row["timestamp"],
                          cameras={}, lidar=f"{i}.pcd"))
    (data / "log.pkl").write_bytes(pickle.dumps(log))
    (data / "demo_clips.json").write_text(json.dumps(dict(
        dataset="OpenScene v1.1 Mini", log="test", metadata="log.pkl",
        clips=[dict(name="turn", track_token="car", frames=items)])), encoding="utf-8")

    def run(*args):
        subprocess.run([sys.executable, str(ROOT / "scripts" / args[0]), *map(str, args[1:])], check=True)

    run("run_openscene_demo.py", "--data", data, "--out", tmp_path / "out")
    clip = tmp_path / "out" / "turn"
    meta = json.loads((clip / "meta.json").read_text(encoding="utf-8"))
    assert meta["points_frame"] == "ego" and meta["checks"]["target_points_min"] == 50
    run("run_propagation.py", "--data", data, "--manifest", clip / "manifest.json", "--gt", clip / "scene_gt.json",
        "--benchmark", "--out", tmp_path / "bench")
    rows = json.loads((tmp_path / "bench" / "gap-8s" / "details_B.json").read_text(encoding="utf-8"))["boxes"]
    predicted = [r for r in rows if r["status"] == "predicted"]
    # parked objects: holding the global pose must reproduce the labels
    assert predicted and all(r["ok"]["strict"] and r["iou_3d"] > 0.999999 for r in predicted)

    gt = json.loads((clip / "gt.json").read_text(encoding="utf-8"))
    keyfile = tmp_path / "keys.json"
    keyfile.write_text(json.dumps([dict(row, source="manual") for row in (gt[0], gt[-1])]))
    run("run_propagation.py", "--data", data, "--manifest", clip / "manifest.json", "--keyframes", keyfile,
        "--out", tmp_path / "review")
    html = tmp_path / "bev.html"
    run("build_bev.py", "--data", data, "--run", clip, "--predictions",
        tmp_path / "review" / "fixed", "--out", html)
    payload = html.read_text(encoding="utf-8").split('<script id="dataset" type="application/json">')[1].split('</script>')[0]
    frames = json.loads(payload)["frames"]
    assert len(frames) == 4
    first_corners = frames[0]["boxes"]["GT"]
    for frame in frames:
        np.testing.assert_allclose(frame["boxes"]["C"], first_corners, atol=1e-8)
        assert len(frame["vehicleIndices"]) == 50
    np.testing.assert_allclose(frames[-1]["ego"]["xy"], [10, 5], atol=1e-8)
    assert frames[-1]["ego"]["yaw"] == pytest.approx(math.pi / 2)
