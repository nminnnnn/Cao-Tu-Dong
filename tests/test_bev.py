from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_bev import footprint
from evaluation.cuboid import Cuboid


def test_global_footprint_in_translated_and_rotated_lidar() -> None:
    # LiDAR is at (10, 20) with global heading +90°, box long axis is global X.
    box = Cuboid("car", "sample", 10, 23, 1, 4, 2, 2, 0, "global", "manual")
    global_from_lidar = np.array([
        [0, -1, 0, 10], [1, 0, 0, 20], [0, 0, 1, 1], [0, 0, 0, 1]
    ])
    corners = footprint(box, np.linalg.inv(global_from_lidar))
    np.testing.assert_allclose(corners, [[4, -2], [4, 2], [2, 2], [2, -2]])
