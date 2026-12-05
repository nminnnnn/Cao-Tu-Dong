"""Cham mot lan chay: trang thai tung box, ty le box khong can ve/sua, ghost box, vong doi."""
from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping

from .cuboid import Cuboid, index_boxes
from .geometry import center_error_m, iou_3d, yaw_error_deg

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "evaluation.json"
GROUPS = ("all", "stationary", "moving")


@dataclass(frozen=True)
class LevelThresholds:
    center_m: float
    yaw_deg: float
    iou_vehicle: float
    iou_vulnerable: float


@dataclass(frozen=True)
class EvalConfig:
    levels: Mapping[str, LevelThresholds]
    vulnerable_prefixes: tuple[str, ...]
    regular_prefixes: tuple[str, ...]
    stationary_max_displacement_m: float
    keyframe_gaps_s: tuple[float, ...]
    frame_period_s: float

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CONFIG) -> "EvalConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            levels={k: LevelThresholds(**v) for k, v in raw["levels"].items()},
            vulnerable_prefixes=tuple(raw["vulnerable_category_prefixes"]),
            regular_prefixes=tuple(raw["regular_category_prefixes"]),
            stationary_max_displacement_m=float(raw["stationary_max_displacement_m"]),
            keyframe_gaps_s=tuple(float(g) for g in raw["keyframe_gaps_s"]),
            frame_period_s=float(raw["frame_period_s"]),
        )

    def is_vulnerable(self, category: str) -> bool:
        """Chon nhom nguong IoU theo ten nuScenes hoac nuPlan; ten la thi bao loi."""
        if not category:  # category la truong tuy chon trong contract: dung nguong o to
            return False

        def matches(prefixes: tuple[str, ...]) -> bool:
            # khop nguyen doan ten: "bicycle" khong duoc khop "bicycle_rack"
            return any(category == p or category.startswith(p + ".") for p in prefixes)

        if matches(self.vulnerable_prefixes):
            return True
        if matches(self.regular_prefixes):
            return False
        raise ValueError(f"category chua khai bao trong config: {category!r}")


@dataclass
class BoxResult:
    object_id: str
    frame_id: str
    motion: str                       # "stationary" | "moving"
    category: str
    status: str                       # "keyframe" | "missing" | "predicted"
    center_error_m: float | None = None
    yaw_error_deg: float | None = None
    iou_3d: float | None = None
    ok: dict[str, bool] = field(default_factory=dict)   # level -> khong can sua


@dataclass
class EvalReport:
    boxes: list[BoxResult]
    ghosts: list[tuple[str, str, str]]            # (object_id, frame_id, motion)
    dimension_cv: dict[str, float]                # object_id -> he so bien thien kich thuoc
    lifecycle: dict[str, tuple[int, int] | None]  # object_id -> (lech xuat hien, lech bien mat) theo frame
    config: EvalConfig

    def summary(self, level: str, group: str = "all") -> dict:
        """Tong hop cho mot muc nguong va mot nhom (all/stationary/moving)."""
        sel = [b for b in self.boxes if group == "all" or b.motion == group]
        n = len(sel)
        n_key = sum(b.status == "keyframe" for b in sel)
        n_ok = sum(b.status == "predicted" and b.ok[level] for b in sel)
        pred = [b for b in sel if b.status == "predicted"]
        objs = {b.object_id for b in sel}
        return {
            "level": level, "group": group,
            "n_objects": len(objs), "n_boxes": n,
            "n_hand_drawn": n_key, "n_auto_ok": n_ok,
            "n_needs_edit": n - n_key - n_ok,
            "n_missing": sum(b.status == "missing" for b in sel),
            "no_draw_no_edit_rate": (n_ok / n) if n else None,   # SO CHU DAO
            "mean_center_error_m": _mean(b.center_error_m for b in pred),
            "mean_yaw_error_deg": _mean(b.yaw_error_deg for b in pred),
            "mean_iou_3d": _mean(b.iou_3d for b in pred),
            "n_ghost_boxes": sum(g[2] == group or group == "all" for g in self.ghosts),
            "mean_dimension_cv": _mean(v for o, v in self.dimension_cv.items() if o in objs),
        }


def _mean(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return statistics.fmean(vals) if vals else None


def infer_motion(gt_track: list[Cuboid], max_displacement_m: float) -> str:
    """Phan loai dung yen/di chuyen theo do dich tam lon nhat trong he global.

    Chi dung duoc khi GT o he 'global'; nuScenes co san thuoc tinh parked/stopped/moving,
    uu tien truyen `motion` truc tiep neu co.
    """
    if any(b.coordinate_frame != "global" for b in gt_track):
        raise ValueError("infer_motion can GT o he 'global'; hay truyen motion tu thuoc tinh nuScenes")
    spread = max(
        (math.dist((a.center_x, a.center_y, a.center_z), (b.center_x, b.center_y, b.center_z))
         for a in gt_track for b in gt_track),
        default=0.0,
    )
    return "stationary" if spread <= max_displacement_m else "moving"


def _passes(level: LevelThresholds, vulnerable: bool, c: float, y: float, iou: float) -> bool:
    need_iou = level.iou_vulnerable if vulnerable else level.iou_vehicle
    return c <= level.center_m and y <= level.yaw_deg and iou >= need_iou


def _dimension_cv(boxes: list[Cuboid]) -> float:
    if len(boxes) < 2:
        return 0.0
    cvs = []
    for attr in ("dimension_length", "dimension_width", "dimension_height"):
        vals = [getattr(b, attr) for b in boxes]
        cvs.append(statistics.pstdev(vals) / statistics.fmean(vals))
    return max(cvs)


def evaluate(
    gt: Mapping[tuple[str, str], Cuboid],
    pred: Mapping[tuple[str, str], Cuboid],
    keyframes: Mapping[str, set[str]],
    frames: list[str],
    cfg: EvalConfig,
    motion: Mapping[str, str] | None = None,
) -> EvalReport:
    """Cham du doan `pred` theo nhan chuan `gt`.

    - `frames`: thu tu frame cua sequence (dung de tinh lech vong doi va ghost).
    - `keyframes`: object_id -> cac frame do nguoi ve tay (tinh la 'phai ve').
    - Box GT khong co du doan o frame khong phai keyframe duoc tinh la 'missing' (can ve/sua).
    - Ghost: du doan ton tai o frame ma GT khong co box cua object do.
    """
    order = {f: i for i, f in enumerate(frames)}
    objects = sorted({o for (o, _f) in gt})
    boxes: list[BoxResult] = []
    ghosts: list[tuple[str, str, str]] = []
    dim_cv: dict[str, float] = {}
    lifecycle: dict[str, tuple[int, int] | None] = {}

    for obj in objects:
        track = sorted((b for (o, f), b in gt.items() if o == obj and f in order), key=lambda b: order[b.frame_id])
        if not track:
            continue
        kf = set(keyframes.get(obj, set()))
        unknown = kf - {b.frame_id for b in track}
        if unknown:
            raise ValueError(f"Keyframe {sorted(unknown)} cua object {obj} khong co trong GT")
        mot = (motion or {}).get(obj) or infer_motion(track, cfg.stationary_max_displacement_m)
        if mot not in ("stationary", "moving"):
            raise ValueError(f"motion cua {obj} phai la stationary hoac moving, nhan duoc {mot!r}")
        vulnerable = cfg.is_vulnerable(track[0].category)

        for g in track:
            r = BoxResult(obj, g.frame_id, mot, g.category, "keyframe" if g.frame_id in kf else "predicted")
            if r.status == "predicted":
                p = pred.get((obj, g.frame_id))
                if p is None:
                    r.status = "missing"
                else:
                    r.center_error_m = center_error_m(p, g)
                    r.yaw_error_deg = yaw_error_deg(p.yaw, g.yaw)
                    r.iou_3d = iou_3d(p, g)
                    r.ok = {name: _passes(lv, vulnerable, r.center_error_m, r.yaw_error_deg, r.iou_3d)
                            for name, lv in cfg.levels.items()}
            boxes.append(r)

        gt_frames = {b.frame_id for b in track}
        pred_track = sorted((b for (o, f), b in pred.items() if o == obj and f in order), key=lambda b: order[b.frame_id])
        ghosts += [(obj, b.frame_id, mot) for b in pred_track if b.frame_id not in gt_frames]
        dim_cv[obj] = _dimension_cv(pred_track)
        lifecycle[obj] = (
            (order[pred_track[0].frame_id] - order[track[0].frame_id],
             order[pred_track[-1].frame_id] - order[track[-1].frame_id])
            if pred_track else None
        )

    return EvalReport(boxes, ghosts, dim_cv, lifecycle, cfg)


def select_keyframes(track_frames: list[str], gap_frames: int, include_last: bool = True) -> set[str]:
    """Chon keyframe cach deu `gap_frames` frame, bat dau tu frame dau.

    `include_last=True` de moi phuong phap (ke ca noi suy can hai dau) dung cung mot tap keyframe.
    """
    if gap_frames < 1:
        raise ValueError("gap_frames phai >= 1")
    chosen = set(track_frames[::gap_frames])
    if include_last and track_frames:
        chosen.add(track_frames[-1])
    return chosen


Method = Callable[[dict[str, list[Cuboid]], list[str]], dict[tuple[str, str], Cuboid]]


def keyframe_budget_curve(
    gt: Mapping[tuple[str, str], Cuboid],
    frames: list[str],
    methods: Mapping[str, Method],
    cfg: EvalConfig,
    motion: Mapping[str, str] | None = None,
) -> list[dict]:
    """Cham tung phuong phap voi khoang cach keyframe 0,5/1/2/4/8 s.

    Moi `method(keyframe_boxes, frames)` chi nhan cac box keyframe (object_id -> danh sach box)
    va tra ve du doan cho cac frame con lai. Gap khong du dai cho doan se duoc ghi ro bang `n_keyframes`.
    """
    order = {f: i for i, f in enumerate(frames)}
    rows: list[dict] = []
    objects = sorted({o for (o, _f) in gt})
    for gap_s in cfg.keyframe_gaps_s:
        gap_frames = max(1, round(gap_s / cfg.frame_period_s))
        kf: dict[str, set[str]] = {}
        kf_boxes: dict[str, list[Cuboid]] = {}
        for obj in objects:
            track = sorted((b for (o, f), b in gt.items() if o == obj and f in order), key=lambda b: order[b.frame_id])
            kf[obj] = select_keyframes([b.frame_id for b in track], gap_frames)
            kf_boxes[obj] = [b for b in track if b.frame_id in kf[obj]]
        for name, method in methods.items():
            report = evaluate(gt, index_boxes(method(kf_boxes, frames).values()), kf, frames, cfg, motion)
            for level in cfg.levels:
                for group in GROUPS:
                    s = report.summary(level, group)
                    rows.append({"method": name, "gap_s": gap_s, **s})
    return rows
