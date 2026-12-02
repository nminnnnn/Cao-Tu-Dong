"""Cham mot phuong phap: python scripts/run_eval.py --gt gt.json --pred pred.json --keyframes kf.json --method C --run-id r001

Dau vao la JSON (xem docs/evaluation.md). Ket qua ghi vao results/<run-id>/ (khong commit).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.cuboid import Cuboid, index_boxes  # noqa: E402
from evaluation.scoring import DEFAULT_CONFIG, GROUPS, EvalConfig, evaluate  # noqa: E402


def load_boxes(path: Path) -> list[Cuboid]:
    return [Cuboid.from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:  # khong co git: ghi ro thay vi bo qua im lang
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--keyframes", type=Path, required=True, help='JSON {"object_id": ["frame_id", ...]}')
    ap.add_argument("--motion", type=Path, help='JSON {"object_id": "stationary"|"moving"}; thieu thi suy ra tu GT global')
    ap.add_argument("--frames", type=Path, help="JSON danh sach frame_id theo thu tu; thieu thi lay theo thu tu xuat hien trong GT")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--method", required=True, help="ten phuong phap, vd A, baseline, B, C")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    cfg = EvalConfig.load(args.config)
    gt_list, pred_list = load_boxes(args.gt), load_boxes(args.pred)
    frames = json.loads(args.frames.read_text(encoding="utf-8")) if args.frames else list(dict.fromkeys(b.frame_id for b in gt_list))
    keyframes = {o: set(f) for o, f in json.loads(args.keyframes.read_text(encoding="utf-8")).items()}
    motion = json.loads(args.motion.read_text(encoding="utf-8")) if args.motion else None

    report = evaluate(index_boxes(gt_list), index_boxes(pred_list), keyframes, frames, cfg, motion)

    out = args.out / args.run_id / args.method
    out.mkdir(parents=True, exist_ok=True)
    summaries = [report.summary(level, g) for level in cfg.levels for g in GROUPS]
    _write_csv(out / "summary.csv", summaries)
    _write_csv(out / "boxes.csv", [
        {"object_id": b.object_id, "frame_id": b.frame_id, "motion": b.motion, "status": b.status,
         "center_error_m": b.center_error_m, "yaw_error_deg": b.yaw_error_deg, "iou_3d": b.iou_3d,
         **{f"ok_{k}": b.ok.get(k) for k in cfg.levels}} for b in report.boxes])
    _write_csv(out / "ghosts.csv", [{"object_id": o, "frame_id": f, "motion": m} for o, f, m in report.ghosts],
               fieldnames=["object_id", "frame_id", "motion"])
    (out / "meta.json").write_text(json.dumps({
        "method": args.method, "run_id": args.run_id, "git_commit": git_commit(),
        "time_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "gt": str(args.gt), "pred": str(args.pred), "config": cfg.__dict__ | {"levels": {k: v.__dict__ for k, v in cfg.levels.items()}},
        "dimension_cv": report.dimension_cv, "lifecycle_offsets_frames": report.lifecycle,
    }, indent=2, default=list), encoding="utf-8")

    for s in summaries:
        rate = s["no_draw_no_edit_rate"]
        print(f"[{args.method}] {s['level']:6s} {s['group']:10s} boxes={s['n_boxes']:4d} "
              f"hand={s['n_hand_drawn']:3d} ok={s['n_auto_ok']:4d} rate={'n/a' if rate is None else f'{rate:.3f}'} "
              f"ghost={s['n_ghost_boxes']}")
    print(f"Da ghi {out}")


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    names = fieldnames or (list(rows[0]) if rows else [])
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=names)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
