import numpy as np
import pytest
from pyquaternion import Quaternion

from propagation.geometry import Pose, global_to_lidar, lidar_to_global, reframe_box


IDENTITY = Pose((0, 0, 0), (1, 0, 0, 0))


@pytest.mark.parametrize(("ego", "expected"), [
    (IDENTITY, [10, 0, 0]),
    (Pose((2, 0, 0), (1, 0, 0, 0)), [8, 0, 0]),
    (Pose((0, 0, 0), tuple(Quaternion(axis=[0, 0, 1], degrees=90))), [0, -10, 0]),
])
def test_stationary_box(ego, expected):
    center = np.array([10, 0, 0])
    rotation = Quaternion()
    local, local_rotation = reframe_box(center, rotation, global_to_lidar(ego, IDENTITY))
    np.testing.assert_allclose(local, expected, atol=1e-9)
    restored, restored_rotation = reframe_box(local, local_rotation, lidar_to_global(ego, IDENTITY))
    np.testing.assert_allclose(restored, center, atol=1e-9)
    np.testing.assert_allclose(restored_rotation.rotation_matrix, rotation.rotation_matrix, atol=1e-9)
