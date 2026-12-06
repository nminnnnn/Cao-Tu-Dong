"""T15: green/yellow/red review level for every propagated box (OpenScene clips).

Input is the output of run_openscene_demo.py. For each clip, object, keyframe gap and method the
script proposes boxes (propagate_tracks), counts LiDAR points inside them and writes one row per
non-keyframe box. Levels never use intermediate GT. GT is used only afterwards, in
level_vs_error.csv, to check whether the levels point at the boxes that need editing.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import datetime as dt
import json
import math
import os
from pathlib import Path

from run_eval import _write_csv, git_commit
from run_propagation import load_manifest, select_timestamp_keyframes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.geometry import wrap_angle
from evaluation.scoring import DEFAULT_CONFIG, EvalConfig, evaluate
from propagation.confidence import (DEFAULT_CONFIG as CONFIDENCE_CONFIG, LEVELS, ConfidenceConfig,
                                    PointIndex, assess, keyframe_context)
from propagation.methods import METHODS, propagate_tracks
from propagation.openscene_loader import read_pcd_xyz

CATEGORIES = ("vehicle", "pedestrian", "bicycle", "all")


def _geometry_key(box: Cuboid) -> tuple:
    return tuple(round(v, 6) for v in (box.center_x, box.center_y, box.center_z, box.yaw,
                                       box.dimension_length, box.dimension_width, box.dimension_height))


def score_clip(folder: Path, data_root: Path, cfg: EvalConfig, conf: ConfidenceConfig,
               gaps: tuple[float, ...], methods: tuple[str, ...]) -> tuple[list[dict], list[dict]]:
    """Return (confidence rows, validation rows) for one clip."""
    frames = load_manifest(folder / "manifest.json")
    manifest = {row["frame_id"]: row for row in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))}
    ids = [f.frame_id for f in frames]
    index = {f.frame_id: PointIndex(read_pcd_xyz(data_root / manifest[f.frame_id]["lidar_path"]),
                                    f.global_from_lidar) for f in frames}
    cache: dict[tuple, int] = {}

    def count(box: Cuboid) -> int:
        key = (box.frame_id, _geometry_key(box))
        if key not in cache:
            cache[key] = index[box.frame_id].count(box)
        return cache[key]

    tracks: dict[str, list[Cuboid]] = defaultdict(list)
    for row in json.loads((folder / "scene_gt.json").read_text(encoding="utf-8")):
        tracks[row["object_id"]].append(Cuboid.from_dict(row))
    conf_rows, check_rows = [], []
    for obj, track in tracks.items():
        gt = index_boxes(track)
        for gap in gaps:
            keys = select_timestamp_keyframes(track, frames, gap, cfg.frame_period_s)
            key_ids = {obj: {b.frame_id for b in keys[obj]}}
            key_points = {b.frame_id: count(b) for b in keys[obj]}
            for method in methods:
                pred = propagate_tracks(keys, frames, method)
                report = evaluate(gt, pred, key_ids, ids, cfg)
                for result in report.boxes:
                    box = pred.get((obj, result.frame_id))
                    if box is None or result.status == "keyframe":
                        continue  # no proposal (outside the keyframe span) or drawn by hand
                    context = keyframe_context(keys[obj], box.timestamp)
                    near = context.nearest_keyframe
                    points = count(box)
                    reference = key_points[near.frame_id]
                    level, reasons = assess(box.category, points, reference, context, conf)
                    conf_rows.append(dict(
                        clip_id=folder.name, method=method, gap_s=gap, frame_id=box.frame_id,
                        object_id=obj, category=box.category, level=level, reasons=";".join(reasons),
                        lidar_points=points, reference_points=reference,
                        nearest_keyframe_s=round(context.nearest_keyframe_s, 3),
                        center_shift_m=round(((box.center_x - near.center_x) ** 2 + (box.center_y - near.center_y) ** 2
                                              + (box.center_z - near.center_z) ** 2) ** 0.5, 3),
                        yaw_shift_deg=round(abs(math.degrees(wrap_angle(box.yaw - near.yaw))), 2)))
                    check_rows.append(dict(clip_id=folder.name, method=method, gap_s=gap, category=box.category,
                                           level=level, status=result.status, ok=result.ok,
                                           center_error_m=result.center_error_m))
    return conf_rows, check_rows


def validate(check_rows: list[dict], cfg: EvalConfig) -> list[dict]:
    """Share of boxes passing the strict/loose test per level: do red boxes need editing more often?"""
    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in check_rows:
        head = r["category"].split(".")[-1]
        for category in {head, "all"}:
            cells[category, r["gap_s"], r["method"], r["level"]].append(r)
    out = []
    for (category, gap, method, level), rows in sorted(cells.items()):
        if category not in CATEGORIES:
            continue
        errors = [r["center_error_m"] for r in rows if r["status"] == "predicted"]
        for name in cfg.levels:
            out.append(dict(category=category, gap_s=gap, method=method, level=level, threshold=name,
                            n_boxes=len(rows), n_missing_gt=sum(r["status"] == "missing" for r in rows),
                            n_pass=sum(r["status"] == "predicted" and r["ok"][name] for r in rows),
                            pass_rate=(sum(r["status"] == "predicted" and r["ok"][name] for r in rows)
                                       / max(1, sum(r["status"] == "predicted" for r in rows))),
                            mean_center_error_m=sum(errors) / len(errors) if errors else None))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="run_openscene_demo.py output")
    parser.add_argument("--data", type=Path, required=True, help="Data root, e.g. data/openscene")
    parser.add_argument("--out", type=Path, required=True, help="New run directory")
    parser.add_argument("--clip", action="append", help="Clip name; repeatable. Default: all clips")
    parser.add_argument("--gap", type=float, nargs="*", help="Keyframe gaps in seconds. Default: eval config")
    parser.add_argument("--method", nargs="*", choices=METHODS, default=list(METHODS))
    parser.add_argument("--jobs", type=int, help="Parallel clips. Default: one per clip, up to the CPU count")
    parser.add_argument("--eval-config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--config", type=Path, default=CONFIDENCE_CONFIG)
    args = parser.parse_args()
    cfg, conf = EvalConfig.load(args.eval_config), ConfidenceConfig.load(args.config)
    gaps = tuple(args.gap or cfg.keyframe_gaps_s)
    clips = sorted(p for p in args.input.iterdir() if (p / "scene_gt.json").is_file())
    if args.clip:
        if unknown := set(args.clip) - {p.name for p in clips}:
            parser.error(f"Unknown clip {sorted(unknown)}")
        clips = [p for p in clips if p.name in args.clip]
    if not clips:
        parser.error("No clip folders with scene_gt.json under --input")
    args.out.mkdir(parents=True, exist_ok=False)
    rows, checks = [], []
    jobs = max(1, min(args.jobs or os.cpu_count() or 1, len(clips)))
    methods = tuple(args.method)
    with ProcessPoolExecutor(max_workers=jobs) as pool:  # results come back in clip order
        for clip, (clip_rows, clip_checks) in zip(clips, pool.map(
                score_clip, clips, *([x] * len(clips) for x in (args.data, cfg, conf, gaps, methods)))):
            rows += clip_rows
            checks += clip_checks
            print(f"{clip.name}: {len(clip_rows)} proposed boxes", flush=True)
    _write_csv(args.out / "confidence.csv", rows)
    _write_csv(args.out / "level_vs_error.csv", validate(checks, cfg))
    counts = {lv: sum(r["level"] == lv for r in rows) for lv in LEVELS}
    (args.out / "meta.json").write_text(json.dumps(dict(
        clips=[c.name for c in clips], input=str(args.input), gaps_s=gaps, methods=args.method,
        level_counts=counts, confidence_config=json.loads(args.config.read_text(encoding="utf-8")),
        eval_config=json.loads(args.eval_config.read_text(encoding="utf-8")),
        git_commit=git_commit(), time_utc=dt.datetime.now(dt.timezone.utc).isoformat()), indent=2),
        encoding="utf-8")
    print(f"{len(rows)} rows {counts}; wrote {args.out}")


if __name__ == "__main__":
    main()
