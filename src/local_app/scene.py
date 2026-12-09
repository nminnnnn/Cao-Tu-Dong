"""Explicit CVAT frame mapping and local scene validation, independent of GT."""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from pyquaternion import Quaternion
from scipy.spatial.transform import Rotation

from evaluation.cuboid import Cuboid
from propagation.geometry import reframe_box
from propagation.methods import FrameContext, validate_frames
from propagation.openscene_loader import read_pcd_xyz


def read_points(path: Path) -> np.ndarray:
    if path.suffix.lower() == ".pcd":
        xyz = read_pcd_xyz(path)
    elif path.suffix.lower() == ".bin":
        from nuscenes.utils.data_classes import LidarPointCloud
        xyz = LidarPointCloud.from_file(str(path)).points[:3].T
    else:
        raise ValueError(f"Định dạng point cloud chưa hỗ trợ: {path.name}")
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not len(xyz) or not np.isfinite(xyz).all():
        raise ValueError(f"Point cloud rỗng hoặc có tọa độ lỗi: {path.name}")
    return xyz


def confined(root: Path, value: str) -> Path:
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Đường dẫn scene/PCD phải nằm trong scene-root đã cấu hình")
    return path


@dataclass
class Scene:
    name: str
    frames: list[FrameContext]
    mapping: list[dict]

    @classmethod
    def load(cls, root: Path, manifest: str, mapping: str, data_root: str,
             job: dict, task_meta: dict) -> "Scene":
        manifest_path = confined(root, manifest)
        raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, list) or not raw:
            raise ValueError("Manifest cần là danh sách frame không rỗng")
        rows = {}
        for row in raw:
            frame_id = str(row["frame_id"])
            if frame_id in rows:
                raise ValueError(f"Trùng frame_id trong manifest: {frame_id}")
            rows[frame_id] = row
        with confined(root, mapping).open(encoding="utf-8-sig", newline="") as stream:
            links = list(csv.DictReader(stream))
        if not links:
            raise ValueError("frames.csv rỗng")
        start = int(task_meta.get("start_frame", 0))
        frame_filter = task_meta.get("frame_filter", "")
        match = re.fullmatch(r"(?:step=([1-9]\d*))?", frame_filter)
        if match is None:
            raise ValueError(f"frame_filter chưa hỗ trợ: {frame_filter}")
        step = int(match.group(1) or 1)
        metadata = task_meta["frames"]
        included = set(job.get("included_frames") or range(job["start_frame"], job["stop_frame"] + 1))
        deleted = set(task_meta.get("deleted_frames", []))
        if job.get("type", "annotation") != "annotation":
            raise ValueError("MVP chỉ hỗ trợ job annotation liên tục")
        contexts, entries, seen_files, seen_numbers = [], [], set(), set()
        scan_root = confined(root, data_root)
        for link in links:
            number = int(link["cvat_frame"])
            frame_id = link.get("frame_id") or link.get("sample_token")
            if frame_id not in rows:
                raise ValueError(f"Frame {number}: frame_id/sample_token không có trong manifest")
            filename = link["file"].replace("\\", "/")
            if number in seen_numbers or filename in seen_files:
                raise ValueError(f"Frame {number}: trùng số frame hoặc tên PCD")
            seen_numbers.add(number)
            seen_files.add(filename)
            if number not in included or not job["start_frame"] <= number <= job["stop_frame"]:
                raise ValueError(f"Frame {number} không thuộc job đã chọn")
            if number in deleted:
                raise ValueError(f"Frame {number} đã bị xóa trong CVAT")
            # CVAT annotations/URLs use task-relative indices, even with source start/step.
            # metadata.frames is already sampled; applying frame_filter a second time is wrong.
            if not 0 <= number < len(metadata) or metadata[number]["name"].replace("\\", "/") != filename:
                raise ValueError(f"Frame {number}: tên PCD {filename} không khớp metadata CVAT")
            row = rows[frame_id]
            path = confined(scan_root, row["lidar_path"])
            read_points(path)  # Fail before generation/write, with the actual filename.
            context = FrameContext(frame_id, float(row["timestamp_us"]) / 1e6,
                                   np.asarray(row["global_from_lidar"]), path)
            contexts.append(context)
            entries.append(dict(frame_id=frame_id, cvat_frame=number, file=filename,
                                sample=int(link.get("sample") or len(entries)), timestamp=context.timestamp,
                                source_frame=start + number * step))
        if [e["cvat_frame"] for e in entries] != sorted(seen_numbers):
            raise ValueError("frames.csv phải có số frame CVAT tăng dần")
        if sorted(seen_numbers) != list(range(min(seen_numbers), max(seen_numbers) + 1)):
            raise ValueError("frames.csv thiếu frame ở giữa đoạn review")
        validate_frames(contexts)
        return cls(manifest_path.parent.name, contexts, entries)

    def fingerprint(self) -> str:
        geometry = [dict(frame_id=f.frame_id, timestamp=f.timestamp, pose=f.global_from_lidar.tolist(),
                         path=str(f.lidar_path), size=f.lidar_path.stat().st_size,
                         modified=f.lidar_path.stat().st_mtime_ns) for f in self.frames]
        return hashlib.sha256(json.dumps([self.mapping, geometry], sort_keys=True).encode()).hexdigest()

    def context(self, frame_id: str) -> FrameContext:
        return next(f for f in self.frames if f.frame_id == frame_id)


def shape_to_global(shape: dict, frame: FrameContext, track: dict, category: str) -> Cuboid:
    points = shape["points"]
    if shape["type"] != "cuboid" or len(points) not in {9, 16} or not np.isfinite(points).all():
        raise ValueError(f"Frame {shape['frame']}: cần cuboid CVAT 3D với 9 hoặc 16 giá trị hữu hạn")
    center, rotation = reframe_box(np.array(points[:3]),
        Quaternion(matrix=Rotation.from_euler("XYZ", points[3:6]).as_matrix()), frame.global_from_lidar)
    box = Cuboid(str(track["id"]), frame.frame_id, *map(float, center), *map(float, points[6:9]),
                 rotation.yaw_pitch_roll[0], "global", "manual", category, frame.timestamp)
    box.validate()
    return box


def global_to_shape(box: Cuboid, frame: FrameContext, number: int, template: dict) -> dict:
    center, rotation = reframe_box(np.array([box.center_x, box.center_y, box.center_z]),
        Quaternion(axis=[0, 0, 1], radians=box.yaw), np.linalg.inv(frame.global_from_lidar))
    return dict(type="cuboid", frame=number, outside=False,
                occluded=template.get("occluded", False), z_order=template.get("z_order", 0),
                rotation=0, attributes=template.get("attributes", []),
                points=[*center.tolist(), *Rotation.from_matrix(rotation.rotation_matrix).as_euler("XYZ").tolist(),
                        box.dimension_length, box.dimension_width, box.dimension_height,
                        *template.get("points", [])[9:]])
