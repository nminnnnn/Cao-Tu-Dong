"""Native scale IoU is only comparable after alignment; posed boxes need vertex geometry."""
from dataclasses import replace
import math
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from verify_iou_devkit import aligned_scale_iou, devkit_geometry_iou
from evaluation.cuboid import Cuboid
from evaluation.geometry import iou_3d


BASE = Cuboid("car", "frame", 0, 0, 0, 4, 2, 1.5, 0, "global", "manual")


@pytest.mark.parametrize("pred,expected", [
    (BASE, 1), (replace(BASE, center_x=2), 1 / 3),
    (replace(BASE, yaw=math.pi / 2), 1 / 3),
    (replace(BASE, center_z=10), 0),
    (replace(BASE, dimension_height=3), 0.5),
])
def test_devkit_vertex_reference_matches_analytical_cases(pred, expected):
    assert devkit_geometry_iou(pred, BASE) == pytest.approx(expected)
    assert iou_3d(pred, BASE) == pytest.approx(expected)


def test_native_scale_iou_does_not_measure_position_or_yaw():
    disjoint = replace(BASE, center_x=20, yaw=0.7)
    aligned, native = aligned_scale_iou(disjoint, BASE)
    assert aligned == pytest.approx(1) and native == pytest.approx(1)
    assert devkit_geometry_iou(disjoint, BASE) == 0 and iou_3d(disjoint, BASE) == 0


def test_native_scale_iou_matches_different_dimensions_after_alignment():
    pred = replace(BASE, dimension_length=2, dimension_width=3, dimension_height=2)
    actual, native = aligned_scale_iou(pred, BASE)
    assert actual == pytest.approx(native, abs=1e-12)
