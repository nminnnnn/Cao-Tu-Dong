import math

import pytest

from evaluation.cuboid import Cuboid, index_boxes
from evaluation.geometry import center_error_m, iou_3d, wrap_angle, yaw_error_deg


def box(x=0.0, y=0.0, z=0.0, l=4.0, w=2.0, h=1.5, yaw=0.0, frame="global", obj="o1", fid="f0", cat="vehicle.car"):
    return Cuboid(obj, fid, x, y, z, l, w, h, yaw, frame, "manual", category=cat)


def test_yaw_error_wraps_across_180():
    assert yaw_error_deg(math.radians(179), math.radians(-179)) == pytest.approx(2.0)


def test_yaw_error_opposite_direction_is_180():
    assert yaw_error_deg(0.0, math.pi) == pytest.approx(180.0)


def test_wrap_angle_range():
    for a in (-7.0, -math.pi, 0.0, math.pi, 7.0, 100.0):
        assert -math.pi - 1e-9 <= wrap_angle(a) <= math.pi + 1e-9


def test_center_error_is_3d_distance():
    assert center_error_m(box(x=3, y=4), box()) == pytest.approx(5.0)
    assert center_error_m(box(z=2), box()) == pytest.approx(2.0)


def test_iou_identical_is_one():
    assert iou_3d(box(yaw=0.7), box(yaw=0.7)) == pytest.approx(1.0)


def test_iou_half_shift_along_length_is_one_third():
    assert iou_3d(box(x=2.0), box()) == pytest.approx(1 / 3)


def test_iou_perpendicular_rectangles():
    # 4x2 va 2x4 giao nhau thanh hinh vuong 2x2: giao 4, hop 8+8-4=12.
    assert iou_3d(box(yaw=math.pi / 2), box()) == pytest.approx(4 / 12)


def test_iou_rotated_square_45deg():
    # Hai hinh vuong canh 2 chong len nhau, mot cai xoay 45 do: giao la bat giac deu dien tich 8(sqrt2-1).
    a = box(l=2, w=2, h=1)
    b = box(l=2, w=2, h=1, yaw=math.pi / 4)
    inter = 8 * (math.sqrt(2) - 1)
    assert iou_3d(a, b) == pytest.approx(inter / (4 + 4 - inter), rel=1e-6)


def test_iou_disjoint_and_height_gap_are_zero():
    assert iou_3d(box(x=10), box()) == 0.0
    assert iou_3d(box(z=5), box()) == 0.0


def test_iou_height_containment():
    assert iou_3d(box(h=1.0), box(h=2.0)) == pytest.approx(0.5)


def test_iou_is_symmetric():
    a, b = box(x=0.5, y=0.3, yaw=0.2), box(l=3, yaw=-0.4)
    assert iou_3d(a, b) == pytest.approx(iou_3d(b, a))


def test_iou_rejects_different_frames():
    with pytest.raises(ValueError, match="coordinate_frame"):
        iou_3d(box(frame="lidar_t"), box(frame="global"))


def test_cuboid_rejects_missing_field_and_bad_values():
    d = dict(object_id="a", frame_id="f", center_x=0, center_y=0, center_z=0, dimension_length=4,
             dimension_width=2, dimension_height=1.5, yaw=0, coordinate_frame="global", source="manual")
    assert Cuboid.from_dict(d).object_id == "a"
    with pytest.raises(ValueError, match="thieu"):
        Cuboid.from_dict({k: v for k, v in d.items() if k != "yaw"})
    with pytest.raises(ValueError, match="duong"):
        Cuboid.from_dict({**d, "dimension_width": -1})
    with pytest.raises(ValueError, match="source"):
        Cuboid.from_dict({**d, "source": "magic"})


def test_index_boxes_rejects_duplicates():
    with pytest.raises(ValueError, match="Trung"):
        index_boxes([box(), box()])
