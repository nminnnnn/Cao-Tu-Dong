"""Export manifest and global GT for the OpenScene demo clips (output of setup_openscene_demo.py)."""
import argparse
import datetime
import json
from pathlib import Path
import pickle
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from propagation.openscene_loader import (FRAMES, choose_points_frame, count_points_in_boxes,
                                          heading_change_deg, load_frame, read_pcd_xyz, track_drift_m)
from run_eval import git_commit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True,
                        help="Data root holding demo_clips.json, e.g. data/openscene")
    parser.add_argument("--clip", action="append", help="Clip name; repeatable. Default: all clips")
    parser.add_argument("--points-frame", choices=FRAMES,
                        help="Frame of the PCD points. Default: decided from points inside GT boxes")
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory already exists; choose a new run directory")
    demo = json.loads((args.data / "demo_clips.json").read_text(encoding="utf-8"))
    clips = {clip["name"]: clip for clip in demo["clips"]}
    names = args.clip or list(clips)
    if unknown := set(names) - set(clips):
        parser.error(f"Unknown clip {sorted(unknown)}; choose {list(clips)}")
    # Pickle: only the log extracted by setup_openscene_demo.py, which checks the archive SHA-256.
    with (args.data / demo["metadata"]).open("rb") as file:
        records = pickle.load(file)

    loaded, totals, identical = {}, dict.fromkeys(FRAMES, 0), True
    for name in names:
        rows = []
        for item in clips[name]["frames"]:
            record = records[item["index"]]
            frame = load_frame(record)
            if frame.frame_id != item["frame_id"] or frame.timestamp_us != item["timestamp_us"]:
                raise ValueError(f"Metadata disagrees with demo_clips.json at index {item['index']}")
            points = read_pcd_xyz(args.data / item["lidar"])
            counts = {f: count_points_in_boxes(points, frame.global_from(f), frame.boxes) for f in FRAMES}
            for f in FRAMES:
                totals[f] += sum(counts[f])
            identical &= bool(np.allclose(frame.global_from_ego, frame.global_from_lidar, rtol=0, atol=1e-8))
            rows.append((record, item, frame, len(points), counts))
        loaded[name] = rows
    detected = None if args.points_frame else choose_points_frame(totals, identical)
    points_frame = args.points_frame or detected

    # Build every payload before writing, so bad input leaves no partial run.
    outputs, report = {}, []
    for name, rows in loaded.items():
        target = clips[name]["track_token"]
        manifest, scene_gt = [], []
        for record, item, frame, n_points, counts in rows:
            manifest.append(dict(
                frame_id=frame.frame_id, timestamp_us=frame.timestamp_us, lidar_path=item["lidar"],
                cameras=item["cameras"], points=n_points,
                # contract name: transform FROM the point-cloud frame to global
                global_from_lidar=frame.global_from(points_frame).tolist(),
                global_from_ego=frame.global_from_ego.tolist()))
            scene_gt.extend(dict(box, point_count=count)
                            for box, count in zip(frame.boxes, counts[points_frame]))
        gt = [box for box in scene_gt if box["object_id"] == target]
        if len(gt) != len(rows):
            raise ValueError(f"{name}: target track is missing from some frames")
        clip_records = [row[0] for row in rows]
        check = dict(target_drift_m_boxes_in_ego=track_drift_m(clip_records, target, "ego"),
                     target_drift_m_boxes_in_lidar=track_drift_m(clip_records, target, "lidar"),
                     ego_heading_change_deg=heading_change_deg(clip_records),
                     target_points_min=min(b["point_count"] for b in gt))
        indices = [row[1]["index"] for row in rows]
        meta = dict(scene=name, dataset=demo["dataset"], log=demo["log"], object_id=target,
                    sample_range=[0, len(rows) - 1], log_frame_range=[indices[0], indices[-1]],
                    box_frame="ego", points_frame=points_frame,
                    points_frame_source="argument" if args.points_frame else "detected",
                    points_in_boxes_all_clips=totals, checks=check, git_commit=git_commit(),
                    time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        outputs[name] = dict(manifest=manifest, scene_gt=scene_gt, gt=gt,
                             keyframes={target: [gt[0]["frame_id"]]}, meta=meta)
        report.append(f"{name}: {len(rows)} frames, {len({b['object_id'] for b in scene_gt})} tracks, "
                      f"{len(scene_gt)} boxes; target drift ego/lidar = "
                      f"{check['target_drift_m_boxes_in_ego']:.3f}/{check['target_drift_m_boxes_in_lidar']:.3f} m; "
                      f"ego heading change {check['ego_heading_change_deg']:.1f} deg")
    for name, files in outputs.items():
        folder = args.out / name
        folder.mkdir(parents=True)
        for stem, value in files.items():
            (folder / f"{stem}.json").write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    print(f"Points inside GT boxes by PCD frame: {totals}; using {points_frame!r}")
    print("\n".join(report))


if __name__ == "__main__":
    main()
