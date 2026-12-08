"""T22: keyframe budget curve over the clips exported by run_openscene_demo.py."""
import argparse
from collections import defaultdict
import datetime as dt
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from run_eval import _write_csv, git_commit
from run_propagation import load_manifest, select_timestamp_keyframes
from evaluation.cuboid import Cuboid, index_boxes
from evaluation.scoring import DEFAULT_CONFIG, GROUPS, EvalConfig, evaluate
from propagation.methods import METHODS, propagate_tracks

CATEGORIES = ("vehicle", "pedestrian", "bicycle", "all")
# label, colour (fixed order), marker: identity never relies on colour alone
STYLE = {"A": ("A copy-box", "#257de0", "o"), "baseline": ("Baseline", "#f47230", "s"),
         "B": ("B ego-pose", "#00b894", "^"), "C": ("C ego-pose + interp.", "#f2a600", "D")}


def spread_m(track: list[Cuboid]) -> float:
    """Largest distance between any two global centers of one GT track."""
    centers = [(b.center_x, b.center_y, b.center_z) for b in track]
    return max(math.dist(a, b) for a in centers for b in centers)


def summarize(rows: list[dict], level: str) -> dict:
    """Pool scored boxes. Keyframes stay in the denominator (project definition)."""
    n = len(rows)
    keys = sum(r["status"] == "keyframe" for r in rows)
    ok = sum(r["status"] == "predicted" and r["ok"][level] for r in rows)
    errors = [r["center_error_m"] for r in rows if r["status"] == "predicted"]
    return dict(n_boxes=n, n_hand_drawn=keys, n_auto_ok=ok, n_needs_edit=n - keys - ok,
                n_missing=sum(r["status"] == "missing" for r in rows),
                no_draw_no_edit_rate=ok / n if n else None,
                ceiling=(n - keys) / n if n else None,
                mean_center_error_m=sum(errors) / len(errors) if errors else None)


def score_clip(folder: Path, cfg: EvalConfig, data: Path | None = None) -> list[dict]:
    """One row per (box, gap, method); evaluation is run track by track."""
    frames = load_manifest(folder / "manifest.json", data)
    ids = [f.frame_id for f in frames]
    tracks: dict[str, list[Cuboid]] = defaultdict(list)
    for row in json.loads((folder / "scene_gt.json").read_text(encoding="utf-8")):
        tracks[row["object_id"]].append(Cuboid.from_dict(row))
    rows = []
    for obj, track in tracks.items():
        gt, spread = index_boxes(track), spread_m(track)
        for gap in cfg.keyframe_gaps_s:
            keys = select_timestamp_keyframes(track, frames, gap, cfg.frame_period_s)
            key_ids = {obj: {b.frame_id for b in keys[obj]}}
            for method in METHODS:
                report = evaluate(gt, propagate_tracks(keys, frames, method), key_ids, ids, cfg)
                rows.extend(dict(clip=folder.name, object_id=obj, category=b.category, gap_s=gap,
                                 method=method, motion=b.motion, spread_m=spread, status=b.status,
                                 ok=b.ok, center_error_m=b.center_error_m) for b in report.boxes)
    return rows


def plot(table: list[dict], category: str, groups: tuple[str, ...], levels: list[str],
         gaps: tuple[float, ...], n_clips: int, path: Path) -> None:
    fig, axes = plt.subplots(len(levels), len(groups), figsize=(max(7.5, 4.2 * len(groups)), max(4.2, 3.2 * len(levels))),
                             sharex=True, sharey=True, squeeze=False)
    for i, level in enumerate(levels):
        for j, group in enumerate(groups):
            ax = axes[i][j]
            sel = [r for r in table if (r["category"], r["group"], r["level"]) == (category, group, level)]
            for method, (label, color, marker) in STYLE.items():
                line = [r for r in sel if r["method"] == method]
                if line:
                    ax.plot([gaps.index(r["gap_s"]) for r in line],
                            [100 * r["no_draw_no_edit_rate"] for r in line], color=color, marker=marker,
                            linewidth=2, markersize=6, label=label)
            ceiling = [r for r in sel if r["method"] == "C"]
            if ceiling:
                ax.plot([gaps.index(r["gap_s"]) for r in ceiling], [100 * r["ceiling"] for r in ceiling],
                        "--", color="#8a8a8a", linewidth=1.2, label="Ceiling (all non-keyframes pass)")
            else:
                ax.text(0.5, 0.5, "No data", transform=ax.transAxes, ha="center", color="#666666")
            # positions come from the config so that empty panels keep the shared axis intact
            ax.set_xticks(range(len(gaps)), [f"{g:g}" for g in gaps])
            ax.set_xlim(-0.2, len(gaps) - 0.8)
            ax.set_ylim(0, 100)
            ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
            ax.spines[["top", "right"]].set_visible(False)
            n_boxes = ceiling[0]["n_boxes"] if ceiling else 0
            ax.set_title(f"{group} · {level} (n={n_boxes:,})", fontsize=10)
            if j == 0:
                ax.set_ylabel("No draw, no edit (% of boxes)")
            if i == len(levels) - 1:
                ax.set_xlabel("Keyframe gap (s)")
    # collect from every panel: the first one may be empty
    entries = {label: handle for ax in axes.flat for handle, label in zip(*ax.get_legend_handles_labels())}
    fig.legend(list(entries.values()), list(entries), loc="lower center", ncol=3, frameon=False, fontsize=9)
    note = " · stationary/moving comes from GT spread (circular)" if len(groups) > 1 else ""
    noun = "clip" if n_clips == 1 else "clips"
    fig.suptitle(f"Keyframe budget, {category}: {n_clips} OpenScene {noun}, auto labels{note}", fontsize=11)
    fig.tight_layout(rect=(0, 0.1 if len(levels) > 1 else 0.18, 1, 0.95))
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="run_openscene_demo.py output")
    parser.add_argument("--out", type=Path, required=True, help="New run directory")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--sensitivity-m", type=float, nargs="*", default=[1.0, 2.0],
                        help="Extra stationary thresholds, reported separately; config is unchanged")
    parser.add_argument("--data", type=Path, help="LiDAR root for method C")
    args = parser.parse_args()
    cfg = EvalConfig.load(args.config)
    clips = sorted(p for p in args.input.iterdir() if (p / "scene_gt.json").is_file())
    if not clips:
        parser.error("No clip folders with scene_gt.json under --input")
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [row for clip in clips for row in score_clip(clip, cfg, args.data)]

    cells: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        for category in {r["category"], "all"}:
            for group in ("all", r["motion"]):
                cells[category, group, r["gap_s"], r["method"]].append(r)
    table, per_clip = [], []
    for category in CATEGORIES:
        for group in GROUPS:
            for gap in cfg.keyframe_gaps_s:
                for method in METHODS:
                    sel = cells.get((category, group, gap, method))
                    if sel:
                        table.extend(dict(category=category, group=group, gap_s=gap, method=method,
                                          level=level, **summarize(sel, level)) for level in cfg.levels)
    for clip in clips:
        for gap in cfg.keyframe_gaps_s:
            for method in METHODS:
                sel = [r for r in cells["vehicle", "all", gap, method] if r["clip"] == clip.name]
                per_clip.extend(dict(clip=clip.name, category="vehicle", gap_s=gap, method=method,
                                     level=level, **summarize(sel, level)) for level in cfg.levels if sel)
    sensitivity = []
    for threshold in [cfg.stationary_max_displacement_m, *args.sensitivity_m]:
        for gap in cfg.keyframe_gaps_s:
            for method in METHODS:
                for group in ("stationary", "moving"):
                    sel = [r for r in cells["vehicle", "all", gap, method]
                           if (r["spread_m"] <= threshold) == (group == "stationary")]
                    sensitivity.extend(dict(stationary_threshold_m=threshold, group=group, gap_s=gap,
                                            method=method, level=level, **summarize(sel, level))
                                       for level in cfg.levels if sel)
    _write_csv(args.out / "curve.csv", table)
    _write_csv(args.out / "per_clip_vehicle.csv", per_clip)
    _write_csv(args.out / "motion_sensitivity_vehicle.csv", sensitivity)
    levels = list(cfg.levels)
    plot(table, "vehicle", GROUPS, levels, cfg.keyframe_gaps_s, len(clips), args.out / "curve_vehicle.png")
    plot(table, "pedestrian", ("all",), levels[:1], cfg.keyframe_gaps_s, len(clips),
         args.out / "curve_pedestrian.png")
    (args.out / "meta.json").write_text(json.dumps(dict(
        clips=[c.name for c in clips], input=str(args.input), methods=METHODS,
        config=json.loads(args.config.read_text(encoding="utf-8")), sensitivity_m=args.sensitivity_m,
        git_commit=git_commit(), time_utc=dt.datetime.now(dt.timezone.utc).isoformat()), indent=2),
        encoding="utf-8")
    print(f"{len(clips)} clips; wrote {args.out}")


if __name__ == "__main__":
    main()
