"""Rigid transforms for nuScenes LiDAR and global coordinates."""
from dataclasses import dataclass

import numpy as np
from pyquaternion import Quaternion


@dataclass(frozen=True)
class Pose:
    translation: tuple[float, float, float]
    rotation: tuple[float, float, float, float]

    def matrix(self) -> np.ndarray:
        matrix = np.eye(4)
        matrix[:3, :3] = Quaternion(self.rotation).rotation_matrix
        matrix[:3, 3] = self.translation
        return matrix


def lidar_to_global(ego_pose: Pose, calibration: Pose) -> np.ndarray:
    return ego_pose.matrix() @ calibration.matrix()


def global_to_lidar(ego_pose: Pose, calibration: Pose) -> np.ndarray:
    return np.linalg.inv(lidar_to_global(ego_pose, calibration))


def reframe_box(center: np.ndarray, rotation: Quaternion,
                target_from_source: np.ndarray) -> tuple[np.ndarray, Quaternion]:
    return (target_from_source[:3, :3] @ center + target_from_source[:3, 3],
            Quaternion(matrix=target_from_source[:3, :3]) * rotation)
