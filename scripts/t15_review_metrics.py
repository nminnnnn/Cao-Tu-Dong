"""Group-2 tables for a T15 run, under any confidence config, without re-reading LiDAR.

run_t15.py stores every signal in confidence.csv and the GT verdict in box_outcome.csv. This
script recomputes the levels from the signals with `--config` and scores them as a review
queue (evaluation/review_metrics.py). Use it to compare v1 and v2 on the same boxes.

    python scripts/t15_review_metrics.py --run results/t15v2 --config configs/confidence.json --out results/t15v2-as-v1
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.review_metrics import reason_table, review_table  # noqa: E402
from propagation.confidence import V2_CONFIG, BoxSignals, ConfidenceConfig, assess_signals  # noqa: E402

KEY = ("clip_id", "method", "gap_s", "object_id", "frame_id")


def _num(value, cast=float):
    """CSV cells arrive as strings, in-process rows as numbers; '' and None mean 'not available'."""
    return None if value in ("", None) else cast(value)


def _bool(value) -> bool | None:
    if value in ("", None):
        return None
    return value if isinstance(value, bool) else value == "True"


def signals_from_row(row: dict) -> BoxSignals:
    return BoxSignals(
        points=int(row["lidar_points"]), reference_points=int(row["reference_points"]),
        nearest_keyframe_s=float(row["nearest_keyframe_s_raw"]), speed_mps=float(row["implied_speed_mps"]),
        yaw_rate_deg_s=float(row["implied_yaw_rate_deg_s"]), fit_shift_m=_num(row["fit_shift_m"]),
        fit_dyaw_deg=_num(row["fit_dyaw_deg"]), motion_disagreement_m=_num(row["motion_disagreement_m"]),
        motion_disagreement_deg=_num(row["motion_disagreement_deg"]))


def scored_rows(rows: list[dict], outcomes: list[dict], conf: ConfidenceConfig,
                thresholds: tuple[str, ...]) -> list[dict]:
    """Join each proposal with its GT verdict and re-level it under `conf`.
    Proposals without GT (none on the OpenScene clips) cannot be scored and are left out."""
    verdict = {tuple(str(o[k]) for k in KEY): o for o in outcomes}
    out = []
    for r in rows:
        o = verdict.get(tuple(str(r[k]) for k in KEY))
        if o is None:
            continue
        level, reasons = assess_signals(r["category"], signals_from_row(r), conf)
        out.append(dict(clip_id=r["clip_id"], method=r["method"], gap_s=float(r["gap_s"]),
                        category=r["category"].split(".")[-1], motion=o["motion"], level=level, reasons=reasons,
                        ok={t: _bool(o[f"ok_{t}"]) for t in thresholds},
                        fix_ok={t: _bool(o[f"fix_ok_{t}"]) for t in thresholds}))
    return out


def write_review_tables(out: Path, rows: list[dict], outcomes: list[dict], conf: ConfidenceConfig,
                        thresholds: tuple[str, ...]) -> list[dict]:
    scored = scored_rows(rows, outcomes, conf, thresholds)
    with_all = scored + [{**r, "category": "all"} for r in scored]
    tables = {
        "review_metrics.csv": (review_table, ("category", "method", "gap_s"), with_all),
        "review_metrics_by_motion.csv": (review_table, ("motion", "category", "method", "gap_s"), with_all),
        "review_metrics_by_clip.csv": (review_table, ("clip_id", "category", "method", "gap_s"), with_all),
        "reason_metrics.csv": (reason_table, ("category", "method", "gap_s"), with_all),
    }
    main = []
    for name, (fn, keys, data) in tables.items():
        table = [row for t in thresholds for row in fn(data, t, keys)]
        _write(out / name, table)
        if name == "review_metrics.csv":
            main = table
    return main


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        if not rows:
            return
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True, help="run_t15.py output with box_outcome.csv")
    parser.add_argument("--config", type=Path, default=V2_CONFIG)
    parser.add_argument("--out", type=Path, required=True, help="New directory")
    args = parser.parse_args()
    rows = list(csv.DictReader((args.run / "confidence.csv").open(encoding="utf-8")))
    outcomes = list(csv.DictReader((args.run / "box_outcome.csv").open(encoding="utf-8")))
    thresholds = tuple(k[3:] for k in outcomes[0] if k.startswith("ok_"))
    args.out.mkdir(parents=True, exist_ok=False)
    conf = ConfidenceConfig.load(args.config)
    table = write_review_tables(args.out, rows, outcomes, conf, thresholds)
    (args.out / "meta.json").write_text(json.dumps(dict(
        run=str(args.run), confidence_config_path=str(args.config),
        confidence_config=json.loads(args.config.read_text(encoding="utf-8"))), indent=2), encoding="utf-8")
    print(f"{len(table)} rows; wrote {args.out}")


if __name__ == "__main__":
    main()
