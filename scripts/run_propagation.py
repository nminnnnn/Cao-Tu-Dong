"""Run A/baseline/B/C from keyframe-only JSON and Thinh's frame manifest."""
from __future__ import annotations

import argparse
from bisect import bisect_left
from dataclasses import asdict
import datetime as dt
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from run_eval import _write_csv, git_commit, load_boxes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.scoring import DEFAULT_CONFIG, GROUPS, EvalConfig, evaluate
from propagation.methods import FrameContext, METHODS, propagate_tracks, validate_frames


def load_manifest(path: Path, data: Path | None = None) -> list[FrameContext]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    names = [row.get("lidar_path") for row in rows]
    if any(names):
        if not all(names):
            raise ValueError("Manifest must specify lidar_path for every frame")
        repo = Path(__file__).resolve().parents[1]
        roots = [data] if data is not None else [path.parent, repo/"data/openscene", repo/"data/nuscenes"]
        data = next((root for root in roots if all((root/name).is_file() for name in names)), None)
        if data is None:
            raise FileNotFoundError("Missing LiDAR files for C. Specify the scan root with --data.")
    frames = [FrameContext(row["frame_id"], row["timestamp_us"] / 1e6,
                           np.asarray(row["global_from_lidar"], dtype=float),
                           data / row["lidar_path"] if row.get("lidar_path") else None) for row in rows]
    validate_frames(frames)
    return frames


def select_timestamp_keyframes(
    gt: list[Cuboid], frames: list[FrameContext], gap_s: float,
    frame_period_s: float | None = None,
) -> dict[str, list[Cuboid]]:
    """Benchmark sampler only: expose sampled annotations, not intermediate GT, to methods."""
    import math
    if not math.isfinite(gap_s) or gap_s <= 0:
        raise ValueError("Keyframe gap must be finite and positive")
    if frame_period_s is not None and (not math.isfinite(frame_period_s) or frame_period_s <= 0):
        raise ValueError("Nominal frame period must be finite and positive")
    metadata = validate_frames(frames)
    index_boxes(gt)
    tracks: dict[str, list[Cuboid]] = {}
    for box in gt:
        if box.frame_id not in metadata:
            raise ValueError(f"GT frame missing from manifest: {box.frame_id}")
        tracks.setdefault(box.object_id, []).append(box)
    selected: dict[str, list[Cuboid]] = {}
    for obj, boxes in tracks.items():
        boxes.sort(key=lambda b: metadata[b.frame_id].timestamp)
        if frame_period_s is not None and gap_s <= frame_period_s:
            # The protocol defines the sensor-rate budget as the dense/manual
            # reference, even when real timestamps drift off a perfect grid.
            selected[obj] = boxes
            continue
        times = [metadata[box.frame_id].timestamp for box in boxes]
        chosen = [boxes[0]]
        # Sensor samples jitter around 2 Hz. Use the nearest observed frame on
        # an anchored time grid, rather than skipping a 0.499 s sample at gap 0.5.
        step = 1
        while times[0] + step * gap_s < times[-1] - 1e-6:
            target = times[0] + step * gap_s
            right = bisect_left(times, target)
            candidates = {max(0, right - 1), min(right, len(boxes) - 1)}
            index = min(candidates, key=lambda i: (abs(times[i] - target), times[i]))
            if chosen[-1].frame_id != boxes[index].frame_id:
                chosen.append(boxes[index])
            step += 1
        if chosen[-1].frame_id != boxes[-1].frame_id:
            chosen.append(boxes[-1])
        selected[obj] = chosen
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data", type=Path, help="Root of LiDAR files referenced by the manifest")
    parser.add_argument("--sequence", help="Scene/sequence identifier for run metadata")
    parser.add_argument("--keyframes", type=Path, help="JSON array of global keyframe cuboids; not the ID-only mapping")
    parser.add_argument("--gt", type=Path, help="Optional GT for evaluation; required for --benchmark")
    parser.add_argument("--benchmark", action="store_true", help="Sample GT at config gaps, then compare all methods")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path, required=True, help="New output directory; existing directory is rejected")
    args = parser.parse_args()
    if args.benchmark and (not args.gt or args.keyframes):
        parser.error("--benchmark requires --gt and cannot use --keyframes")
    if not args.benchmark and not args.keyframes:
        parser.error("Provide --keyframes or --benchmark --gt")
    if args.out.exists():
        parser.error("Output directory already exists; choose a new run directory")
    started = perf_counter()
    frames = load_manifest(args.manifest, args.data)
    frame_ids = [f.frame_id for f in frames]
    cfg = EvalConfig.load(args.config)
    gt_list = load_boxes(args.gt) if args.gt else []
    gt = index_boxes(gt_list)
    if any(box.frame_id not in set(frame_ids) for box in gt_list):
        raise ValueError("Every GT frame must exist in the manifest")
    if args.benchmark:
        runs = [(f"gap-{gap:g}s", select_timestamp_keyframes(gt_list, frames, gap, cfg.frame_period_s), gap)
                for gap in cfg.keyframe_gaps_s]
    else:
        keyframe_boxes = load_boxes(args.keyframes)
        index_boxes(keyframe_boxes)
        tracks: dict[str, list[Cuboid]] = {}
        for box in keyframe_boxes:
            tracks.setdefault(box.object_id, []).append(box)
        if not tracks:
            raise ValueError("At least one keyframe is required")
        runs = [("fixed", tracks, None)]
    if args.benchmark and not gt:
        raise ValueError("Benchmark GT must not be empty")
    # Validate and compute before creating output, so invalid input leaves no partial run.
    payloads: dict[str, object] = {}
    summaries: list[dict] = []
    for run, tracks, gap in runs:
        ids = {obj: {b.frame_id for b in boxes} for obj, boxes in tracks.items()}
        payloads[f"{run}/keyframes.json"] = {obj: sorted(fs, key=frame_ids.index) for obj, fs in ids.items()}
        payloads[f"{run}/keyframe_boxes.json"] = [asdict(b) for boxes in tracks.values() for b in boxes]
        for method in METHODS:
            pred = propagate_tracks(tracks, frames, method)
            payloads[f"{run}/pred_{method}.json"] = [asdict(b) for b in pred.values()]
            if gt:
                report = evaluate(gt, pred, ids, frame_ids, cfg)
                payloads[f"{run}/details_{method}.json"] = dict(
                    boxes=[asdict(b) for b in report.boxes], ghosts=report.ghosts,
                    dimension_cv=report.dimension_cv, lifecycle=report.lifecycle)
                for level in cfg.levels:
                    for group in GROUPS:
                        summaries.append(dict(method=method, gap_s=gap, **report.summary(level, group)))
    args.out.mkdir(parents=True, exist_ok=False)
    for relative, payload in payloads.items():
        path = args.out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    if summaries:
        _write_csv(args.out / "summary.csv", summaries)
    metadata = dict(
        c_algorithm="pchip_template" if frames[0].lidar_path else "pchip_xy",
        methods=METHODS, manifest=str(args.manifest.resolve()),
        sequence=args.sequence,
        frame_range=[frame_ids[0], frame_ids[-1]],
        timestamp_range_s=[frames[0].timestamp, frames[-1].timestamp],
        gt=str(args.gt.resolve()) if args.gt else None,
        keyframes=str(args.keyframes.resolve()) if args.keyframes else None,
        config=json.loads(args.config.read_text(encoding="utf-8")),
        git_commit=git_commit(), time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        seconds=perf_counter() - started, benchmark=args.benchmark,
        dimensions_policy="first keyframe per track", lifecycle_policy="first to last keyframe only",
    )
    (args.out / "meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"{len(frames)} frames; methods={','.join(METHODS)}; runs={len(runs)}; output={args.out}")


if __name__ == "__main__":
    main()
