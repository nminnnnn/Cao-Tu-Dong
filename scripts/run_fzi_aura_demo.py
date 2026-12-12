"""Export one FZI-AURA vehicle track for the propagation benchmark."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from evaluation.cuboid import Cuboid
from evaluation.geometry import wrap_angle
from propagation.openscene_loader import count_points_in_boxes, read_pcd_xyz


def export_clip(data: Path, scene_id: str, lidar: str, track: str,
                start_frame: int | None, duration_s: float) -> dict:
    from fzi_aura import FZIAURADataset

    data = data.resolve()
    scene = FZIAURADataset(data).get_scene(scene_id)
    annotated = list(scene.frames(sample_filter="boxes_3d"))
    if not annotated:
        raise ValueError(f"Scene {scene_id} has no annotated frames")
    start = annotated[0] if start_frame is None else next(
        (frame for frame in annotated if frame.frame_index == start_frame), None
    )
    if start is None:
        raise ValueError(f"Frame {start_frame} has no 3D annotation")
    end_ns = start.timestamp_ns + round(duration_s * 1e9)
    frames = [frame for frame in annotated if start.timestamp_ns <= frame.timestamp_ns <= end_ns]
    if len(frames) < 2 or end_ns - frames[-1].timestamp_ns > 510_000_000:
        raise ValueError("Scene has insufficient annotation coverage for the requested duration")
    if any(not 490_000_000 <= next_frame.timestamp_ns - frame.timestamp_ns <= 510_000_000
           for frame, next_frame in zip(frames, frames[1:])):
        raise ValueError("Expected consecutive 2 Hz annotation frames")

    camera_ids = set(start.available_cameras())
    if len(camera_ids) != 8:
        raise ValueError(f"Frame {start.frame_index} must have eight camera channels")
    base_from_lidar = start.calibration().base_from_sensor(f"lidar/{lidar}")
    manifest, gt = [], []
    for frame in frames:
        if set(frame.available_cameras()) != camera_ids:
            raise ValueError(f"Missing or inconsistent camera channels at frame {frame.frame_index}")
        cameras = {camera: frame.camera_path(camera) for camera in sorted(camera_ids)}
        cloud = frame.lidar_path(lidar, stage="motion_compensated")
        for path in (*cameras.values(), cloud):
            if not path.is_file():
                raise FileNotFoundError(path)

        boxes = [box for box in frame.load_boxes(frame="base_link", strict=True)
                 if box.object_id == track]
        if len(boxes) != 1 or boxes[0].category != "car":
            raise ValueError(f"Expected one car box for {track} at frame {frame.frame_index}")
        odom_from_base = frame.load_ego_pose()
        odom_from_lidar = odom_from_base @ base_from_lidar
        box = boxes[0].transformed(odom_from_base, "odom")
        x, y, z = map(float, box.center)
        length, width, height = map(float, box.size_lwh)
        timestamp_us = frame.timestamp_ns // 1000
        frame_id = str(frame.frame_index)
        row = dict(object_id=track, frame_id=frame_id, timestamp=timestamp_us / 1e6,
                   center_x=x, center_y=y, center_z=z, dimension_length=length,
                   dimension_width=width, dimension_height=height, yaw=wrap_angle(box.yaw),
                   coordinate_frame="global", source="manual", category="vehicle.car")
        Cuboid.from_dict(row)
        points = read_pcd_xyz(cloud)
        row["point_count"] = count_points_in_boxes(points, odom_from_lidar, [row])[0]
        manifest.append(dict(frame_id=frame_id, timestamp_us=timestamp_us,
                             lidar_path=cloud.relative_to(data).as_posix(), points=len(points),
                             cameras={camera: path.relative_to(data).as_posix()
                                      for camera, path in cameras.items()},
                             global_from_lidar=odom_from_lidar.tolist(),
                             global_from_ego=odom_from_base.tolist()))
        gt.append(row)

    return dict(manifest=manifest, gt=gt, keyframes={track: [manifest[0]["frame_id"]]},
                meta=dict(dataset="FZI-AURA", scene=scene_id, sample_range=[0, len(frames) - 1],
                          source_frame_range=[frames[0].frame_index, frames[-1].frame_index],
                          duration_s=(frames[-1].timestamp_ns - start.timestamp_ns) / 1e9,
                          object_id=track, source_category="car", lidar=lidar, global_frame="odom"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--track", required=True, help="FZI-AURA car object_id")
    parser.add_argument("--lidar", default="top_left")
    parser.add_argument("--start-frame", type=int, help="Default: first annotated frame")
    parser.add_argument("--duration", type=float, default=20.0, help="Clip duration in seconds")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output directory")
    if not 0 < args.duration < float("inf"):
        parser.error("Duration must be positive and finite")

    payloads = export_clip(args.data, args.scene, args.lidar, args.track,
                           args.start_frame, args.duration)
    serialized = {name: json.dumps(value, indent=2, allow_nan=False) + "\n"
                  for name, value in payloads.items()}
    args.out.mkdir(parents=True)
    for name, value in serialized.items():
        (args.out / f"{name}.json").write_text(value, encoding="utf-8")
    print(f"{len(payloads['manifest'])} frames, {payloads['meta']['duration_s']:.2f} s: {args.out}")


if __name__ == "__main__":
    main()
