import pytest

from evaluation.cuboid import Cuboid, index_boxes
from evaluation.scoring import EvalConfig, evaluate, keyframe_budget_curve, select_keyframes

CFG = EvalConfig.load()
FRAMES = [f"f{i}" for i in range(9)]


def mk(obj, fid, x=0.0, y=0.0, yaw=0.0, cat="vehicle.car", l=4.0, w=2.0, h=1.5, src="ego_pose"):
    return Cuboid(obj, fid, x, y, 0.0, l, w, h, yaw, "global", src, category=cat)


def gt_static(obj="car", cat="vehicle.car"):
    return index_boxes(mk(obj, f, cat=cat, src="manual") for f in FRAMES)


def gt_moving(obj="mover"):
    return index_boxes(mk(obj, f, x=2.0 * i, src="manual") for i, f in enumerate(FRAMES))


def test_perfect_prediction_counts_only_keyframes_as_hand_drawn():
    gt = gt_static()
    rep = evaluate(gt, gt, {"car": {"f0"}}, FRAMES, CFG)
    s = rep.summary("strict")
    assert s["n_boxes"] == 9 and s["n_hand_drawn"] == 1 and s["n_auto_ok"] == 8
    assert s["no_draw_no_edit_rate"] == pytest.approx(8 / 9)
    assert s["mean_iou_3d"] == pytest.approx(1.0)


def test_missing_prediction_needs_edit():
    gt = gt_static()
    pred = index_boxes(b for k, b in gt.items() if k[1] in ("f0", "f1"))
    s = evaluate(gt, pred, {"car": {"f0"}}, FRAMES, CFG).summary("strict")
    assert s["n_auto_ok"] == 1 and s["n_missing"] == 7 and s["n_needs_edit"] == 7


def test_copy_box_on_moving_object_fails():
    gt = gt_moving()
    pred = index_boxes(mk("mover", f, x=0.0) for f in FRAMES)  # copy-box: dung yen o goc
    s = evaluate(gt, pred, {"mover": {"f0"}}, FRAMES, CFG).summary("strict")
    assert s["n_auto_ok"] == 0 and s["no_draw_no_edit_rate"] == 0.0


def test_strict_vs_loose_levels_differ():
    gt = gt_static()
    pred = index_boxes(mk("car", f, x=0.4) for f in FRAMES)  # lech 0,4 m: truot strict (0,3), dat loose (0,5)
    rep = evaluate(gt, pred, {"car": {"f0"}}, FRAMES, CFG)
    assert rep.summary("strict")["n_auto_ok"] == 0
    assert rep.summary("loose")["n_auto_ok"] == 8


def test_vulnerable_class_uses_lower_iou_threshold():
    # Hop 4x4x2 dich 1 m theo x: IoU = 3/5 = 0,6. O to can >= 0,7 (truot), nguoi di bo can >= 0,5 (dat).
    import dataclasses
    relaxed = dataclasses.replace(
        CFG, levels={"t": dataclasses.replace(CFG.levels["strict"], center_m=2.0, yaw_deg=90.0)}
    )
    pred = index_boxes(mk("p", f, x=1.0, l=4, w=4, h=2) for f in FRAMES)
    gt_car = index_boxes(mk("p", f, cat="vehicle.car", l=4, w=4, h=2, src="manual") for f in FRAMES)
    gt_ped = index_boxes(mk("p", f, cat="human.pedestrian.adult", l=4, w=4, h=2, src="manual") for f in FRAMES)
    assert evaluate(gt_car, pred, {"p": {"f0"}}, FRAMES, relaxed).summary("t")["n_auto_ok"] == 0
    assert evaluate(gt_ped, pred, {"p": {"f0"}}, FRAMES, relaxed).summary("t")["n_auto_ok"] == 8


def test_ghost_boxes_and_lifecycle_offsets():
    gt = index_boxes(mk("car", f, src="manual") for f in FRAMES[:5])          # vat bien mat sau f4
    pred = index_boxes(mk("car", f) for f in FRAMES[:7])                       # du doan con ton tai den f6
    rep = evaluate(gt, pred, {"car": {"f0"}}, FRAMES, CFG)
    assert [(o, f) for o, f, _ in rep.ghosts] == [("car", "f5"), ("car", "f6")]
    assert rep.lifecycle["car"] == (0, 2)
    assert rep.summary("strict")["n_ghost_boxes"] == 2


def test_stationary_and_moving_are_reported_separately():
    gt = {**gt_static("car"), **gt_moving("mover")}
    pred = index_boxes(list(gt_static("car").values()) + [mk("mover", f, x=0.0) for f in FRAMES])
    rep = evaluate(gt, pred, {"car": {"f0"}, "mover": {"f0"}}, FRAMES, CFG)
    assert rep.summary("strict", "stationary")["no_draw_no_edit_rate"] == pytest.approx(8 / 9)
    assert rep.summary("strict", "moving")["no_draw_no_edit_rate"] == 0.0
    assert rep.summary("strict", "all")["n_objects"] == 2


def test_motion_override_beats_inference():
    gt = gt_moving()
    rep = evaluate(gt, gt, {"mover": {"f0"}}, FRAMES, CFG, motion={"mover": "stationary"})
    assert rep.summary("strict", "stationary")["n_boxes"] == 9


def test_infer_motion_requires_global_frame():
    gt = index_boxes(Cuboid("a", f, 0, 0, 0, 4, 2, 1.5, 0, "lidar_t", "manual") for f in FRAMES)
    with pytest.raises(ValueError, match="global"):
        evaluate(gt, gt, {"a": {"f0"}}, FRAMES, CFG)


def test_unknown_keyframe_is_an_error():
    gt = gt_static()
    with pytest.raises(ValueError, match="Keyframe"):
        evaluate(gt, gt, {"car": {"f99"}}, FRAMES, CFG)


def test_dimension_consistency_detects_changing_size():
    gt = gt_static()
    steady = index_boxes(mk("car", f) for f in FRAMES)
    wobbly = index_boxes(mk("car", f, l=4.0 + 0.1 * i) for i, f in enumerate(FRAMES))
    assert evaluate(gt, steady, {"car": {"f0"}}, FRAMES, CFG).dimension_cv["car"] == pytest.approx(0.0)
    assert evaluate(gt, wobbly, {"car": {"f0"}}, FRAMES, CFG).dimension_cv["car"] > 0.05


def test_select_keyframes_includes_first_and_last():
    assert select_keyframes(FRAMES, 2) == {"f0", "f2", "f4", "f6", "f8"}
    assert select_keyframes(FRAMES[:8], 3) == {"f0", "f3", "f6", "f7"}
    assert select_keyframes(FRAMES, 16) == {"f0", "f8"}
    with pytest.raises(ValueError):
        select_keyframes(FRAMES, 0)


def test_keyframe_budget_curve_rises_with_gap_for_a_stationary_object():
    gt = gt_static()

    def hold_global(keyframes, frames):  # vat dung yen o global: giu nguyen box keyframe dau
        return {(o, f): mk(o, f) for o, boxes in keyframes.items() for f in frames}

    rows = keyframe_budget_curve(gt, FRAMES, {"hold": hold_global}, CFG)
    strict_all = {r["gap_s"]: r["no_draw_no_edit_rate"] for r in rows if r["level"] == "strict" and r["group"] == "all"}
    assert strict_all[0.5] == 0.0                      # moi frame deu la keyframe: khong tiet kiem gi
    gaps = sorted(strict_all)
    assert all(strict_all[a] <= strict_all[b] for a, b in zip(gaps, gaps[1:]))
    assert strict_all[8.0] == pytest.approx(7 / 9)     # chi con frame dau va cuoi la keyframe
