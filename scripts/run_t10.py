"""Audit the exported OpenScene clips and compare propagation on their target tracks."""
import argparse
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from run_eval import _write_csv, git_commit
from run_propagation import load_manifest, select_timestamp_keyframes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.geometry import bev_corners, center_error_m
from evaluation.scoring import DEFAULT_CONFIG, EvalConfig, evaluate
from propagation.methods import METHODS, propagate_tracks
from propagation.openscene_loader import count_points_in_boxes, read_pcd_xyz


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def inspect_landmark(track, frames, data, clip, out):
    """Recount returns and plot three observations relative to the first GT center."""
    first = Cuboid.from_dict(track[0])
    origin = np.array([first.center_x, first.center_y])
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.6), sharex=True, sharey=True)
    rows = []
    for ax, row in zip(axes, (track[0], track[len(track)//2], track[-1])):
        box = Cuboid.from_dict(row)
        item, frame = frames[box.frame_id]
        points = read_pcd_xyz(data / item["lidar"])
        matrix = frame.global_from_lidar
        count, = count_points_in_boxes(points, matrix, [row])
        if count != row["point_count"]:
            raise ValueError(f"Point count mismatch at {box.frame_id}/{box.object_id}")
        xyz = points @ matrix[:3, :3].T + matrix[:3, 3]
        # Display only returns in the height band of this cuboid.
        xy = xyz[np.abs(xyz[:, 2] - box.center_z) <= box.dimension_height / 2, :2] - origin
        radius = max(max(r["dimension_length"], r["dimension_width"]) +
                     np.hypot(r["center_x"]-origin[0], r["center_y"]-origin[1]) for r in track)
        xy = xy[np.max(np.abs(xy), axis=1) <= radius]
        corners = bev_corners(box) - origin
        ax.scatter(*xy.T, s=3, color="#24587a")
        outline = np.vstack([corners, corners[0]])
        ax.plot(*outline.T, color="#b64620")
        ax.plot(0, 0, "k+", markersize=8)
        ax.set(xlim=(-radius, radius), ylim=(-radius, radius), aspect="equal",
               title=f"Frame {item['index']} | {count} hits", xlabel="Global X offset (m)")
        rows.append(dict(clip=clip, category=box.category, track_token=box.object_id,
                         log_index=item["index"], frame_id=box.frame_id, timestamp_us=item["timestamp_us"],
                         dx_m=box.center_x-first.center_x, dy_m=box.center_y-first.center_y,
                         dz_m=box.center_z-first.center_z, drift_m=center_error_m(box, first),
                         lidar_hits=count, lidar_path=item["lidar"]))
    axes[0].set_ylabel("Global Y offset (m)")
    fig.suptitle(f"{clip} | {first.category} | {first.object_id}")
    fig.tight_layout()
    fig.savefig(out / f"{clip}-{first.category}.png", dpi=140)
    plt.close(fig)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path, help="run_openscene_demo.py output")
    parser.add_argument("--out", required=True, type=Path, help="New run directory")
    parser.add_argument("--gap", required=True, type=float, help="Keyframe budget in seconds")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    cfg = EvalConfig.load(args.config)
    demo = read_json(args.data / "demo_clips.json")
    if args.gap not in cfg.keyframe_gaps_s:
        parser.error("Select a keyframe gap from the evaluation config")
    args.out.mkdir(parents=True, exist_ok=False)
    logs, landmarks, scores, checks = [], [], [], []
    for clip in demo["clips"]:
        name, target = clip["name"], clip["track_token"]
        folder = args.input / name
        manifest = folder / "manifest.json"
        frames = load_manifest(manifest, args.data)
        paired = {}
        for item, row, frame in zip(clip["frames"], read_json(manifest), frames, strict=True):
            if (item["frame_id"], item["timestamp_us"], item["lidar"], item["cameras"]) != (
                    row["frame_id"], row["timestamp_us"], row["lidar_path"], row["cameras"]):
                raise ValueError(f"{name}: sensor/frame mismatch at {item['index']}")
            paired[frame.frame_id] = (item, frame)
        tracks = defaultdict(list)
        boxes = read_json(folder / "scene_gt.json")
        for row in boxes:
            item, _ = paired[row["frame_id"]]
            if row["coordinate_frame"] != "global" or round(row["timestamp"]*1e6) != item["timestamp_us"]:
                raise ValueError(f"{name}: annotation frame mismatch at {item['index']}")
            tracks[row["object_id"]].append(row)
        for rows in tracks.values():
            rows.sort(key=lambda r: r["timestamp"])
        ids = list(paired)
        target_rows = tracks[target]
        if [r["frame_id"] for r in target_rows] != ids:
            raise ValueError(f"{name}: incomplete target")
        gt = [Cuboid.from_dict(r) for r in target_rows]
        keys = select_timestamp_keyframes(gt, frames, args.gap, cfg.frame_period_s)
        key_ids = {target: {b.frame_id for b in keys[target]}}
        target_by_frame = {r["frame_id"]: r for r in target_rows}
        output = args.out / name
        output.mkdir()
        for method in METHODS:
            pred = propagate_tracks(keys, frames, method)
            report = evaluate(index_boxes(gt), pred, key_ids, ids, cfg)
            (output / f"pred_{method}.json").write_text(json.dumps([asdict(b) for b in pred.values()]))
            scores.extend(dict(clip=name, method=method, **report.summary(level)) for level in cfg.levels)
            for result in report.boxes:
                item, _ = paired[result.frame_id]
                row = target_by_frame[result.frame_id]
                logs.append(dict(clip=name, method=method, gap_s=args.gap, track_token=target,
                                 log_index=item["index"], frame_id=result.frame_id, timestamp_us=item["timestamp_us"],
                                 status=result.status, gt_drift_m=center_error_m(Cuboid.from_dict(row), gt[0]),
                                 gt_lidar_hits=row["point_count"], center_error_m=result.center_error_m,
                                 yaw_error_deg=result.yaw_error_deg, iou_3d=result.iou_3d,
                                 **{f"ok_{k}": result.ok.get(k) for k in cfg.levels}))
        for category in ("traffic_cone", "barrier"):
            candidates = [rows for rows in tracks.values() if rows[0]["category"] == category and len(rows) >= 3]
            if candidates:
                # Prefer coverage, then LiDAR support, then token for deterministic ties.
                chosen = max(candidates, key=lambda rows: (len(rows), sum(r["point_count"] for r in rows),
                                                           rows[0]["object_id"]))
                landmarks.extend(inspect_landmark(chosen, paired, args.data, name, output))
        delta = np.diff([i["timestamp_us"] for i, _ in paired.values()])
        meta = read_json(folder / "meta.json")
        checks.append(dict(clip=name, track=target, log_range=meta["log_frame_range"], frames=len(frames),
                           dt_us=[int(delta.min()), int(delta.max())], boxes=len(boxes),
                           zero_hits=sum(r["point_count"] == 0 for r in boxes),
                           keyframe_ids=[b.frame_id for b in keys[target]], points_frame=meta["points_frame"],
                           ego_travel_m=float(np.linalg.norm(np.diff([f.global_from_lidar[:3, 3]
                               for f in frames], axis=0), axis=1).sum()), **meta["checks"]))
    _write_csv(args.out / "propagation_log.csv", logs)
    _write_csv(args.out / "landmarks.csv", landmarks)
    _write_csv(args.out / "summary.csv", scores)
    metadata = dict(dataset=demo["dataset"], log=demo["log"], clips=checks, gap_s=args.gap,
                    config=read_json(args.config), methods=METHODS, git_commit=git_commit(),
                    time_utc=datetime.now(timezone.utc).isoformat())
    (args.out / "meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
