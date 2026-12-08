"""Check the new C against a translated scan without any intermediate box labels."""
from pathlib import Path

import numpy as np
import pytest

from evaluation.cuboid import Cuboid
from propagation.methods import FrameContext, propagate_tracks


@pytest.mark.parametrize("empty_middle", [False, True])
def test_c_refines_midpoint_from_lidar(tmp_path: Path, empty_middle):
    frames = []
    for i, x in enumerate([0, 2, 2]):
        path = tmp_path / f"{i}.bin"
        points = np.array([[x, 0, 0, 1, 0], [x+.2, .4, .2, 1, 0]], dtype="<f4")
        if empty_middle and i == 1:
            points = points[:0]
        points.tofile(path)
        frames.append(FrameContext(str(i), float(i), np.eye(4), path))
    keys = [Cuboid("car", str(i), float(i), 0, 0, 4, 2, 2, 0, "global",
                   "manual", "vehicle.car", float(i)) for i in (0, 2)]
    pred = propagate_tracks({"car": keys}, frames, "C")
    assert pred["car", "1"].center_x == pytest.approx(1 if empty_middle else 2)
    assert pred["car", "1"].center_y == pytest.approx(0)
    assert pred["car", "0"] == keys[0]
    assert pred["car", "2"] == keys[1]
