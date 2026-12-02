"""Load annotated nuScenes keyframes and retain their LiDAR metadata."""
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
from nuscenes.nuscenes import NuScenes
from nuscenes.utils.data_classes import LidarPointCloud

from evaluation.cuboid import Cuboid
from propagation.geometry import Pose


@dataclass(frozen=True)
class FrameData:
    frame_id: str
    timestamp_us: int
    lidar_token: str
    lidar_path: str
    ego_pose: Pose
    calibration: Pose
    boxes: tuple[dict, ...]

    def points(self, dataroot: Path) -> np.ndarray:
        return LidarPointCloud.from_file(str(dataroot / self.lidar_path)).points


def load_scene(nusc: NuScenes, scene_name: str) -> Iterator[FrameData]:
    scene = next((row for row in nusc.scene if row["name"] == scene_name), None)
    if scene is None:
        raise ValueError(f"Unknown scene: {scene_name}")
    token = scene["first_sample_token"]
    previous = -1
    while token:
        sample = nusc.get("sample", token)
        lidar = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        timestamp = lidar.get("timestamp")
        if not isinstance(timestamp, int) or timestamp <= previous:
            raise ValueError(f"Invalid LiDAR timestamp at {token}: {timestamp}")
        previous = timestamp
        boxes = []
        ids = set()
        for ann_token in sample["anns"]:
            ann = nusc.get("sample_annotation", ann_token)
            object_id = ann["instance_token"]
            if object_id in ids:
                raise ValueError(f"Duplicate object {object_id} in {token}")
            ids.add(object_id)
            width, length, height = ann["size"]
            x, y, z = ann["translation"]
            box = dict(object_id=object_id, frame_id=token, timestamp=timestamp / 1e6,
                       center_x=x, center_y=y, center_z=z, dimension_length=length,
                       dimension_width=width, dimension_height=height,
                       yaw=nusc.get_box(ann_token).orientation.yaw_pitch_roll[0],
                       coordinate_frame="global", source="manual",
                       category=ann["category_name"], lifecycle="present",
                       point_count=ann["num_lidar_pts"])
            Cuboid.from_dict(box)
            boxes.append(box)
        pose = nusc.get("ego_pose", lidar["ego_pose_token"])
        calibration = nusc.get("calibrated_sensor", lidar["calibrated_sensor_token"])
        yield FrameData(token, timestamp, lidar["token"], lidar["filename"],
                        Pose(tuple(pose["translation"]), tuple(pose["rotation"])),
                        Pose(tuple(calibration["translation"]), tuple(calibration["rotation"])),
                        tuple(boxes))
        token = sample["next"]
