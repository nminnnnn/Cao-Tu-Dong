"""Metric hinh hoc giua hai cuboid. Hai hop phai cung coordinate_frame."""
from __future__ import annotations

import math

import numpy as np

from .cuboid import Cuboid


def wrap_angle(a: float) -> float:
    """Dua goc (rad) ve khoang (-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def yaw_error_deg(pred_yaw: float, gt_yaw: float) -> float:
    """Sai lech yaw theo cung ngan nhat, don vi do, trong [0, 180]. Huong nguoc 180 do tinh la sai."""
    return abs(math.degrees(wrap_angle(pred_yaw - gt_yaw)))


def center_error_m(pred: Cuboid, gt: Cuboid) -> float:
    """Khoang cach Euclid 3D giua hai tam, don vi met."""
    return float(math.dist(
        (pred.center_x, pred.center_y, pred.center_z),
        (gt.center_x, gt.center_y, gt.center_z),
    ))


def bev_corners(b: Cuboid) -> np.ndarray:
    """4 dinh hinh chu nhat nhin tu tren xuong, nguoc chieu kim dong ho, shape (4, 2)."""
    hl, hw = b.dimension_length / 2, b.dimension_width / 2
    local = np.array([[hl, hw], [-hl, hw], [-hl, -hw], [hl, -hw]])
    c, s = math.cos(b.yaw), math.sin(b.yaw)
    rot = np.array([[c, -s], [s, c]])
    return local @ rot.T + np.array([b.center_x, b.center_y])


def _clip_convex(subject: np.ndarray, clip: np.ndarray) -> np.ndarray:
    """Sutherland-Hodgman: cat da giac loi `subject` boi da giac loi `clip` (ca hai nguoc chieu kim dong ho)."""
    output = [tuple(p) for p in subject]
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        edge = b - a

        def inside(p) -> bool:
            return edge[0] * (p[1] - a[1]) - edge[1] * (p[0] - a[0]) >= -1e-12

        def intersect(p, q):
            d = np.array(q) - np.array(p)
            denom = edge[0] * d[1] - edge[1] * d[0]
            if abs(denom) < 1e-15:
                return tuple(q)
            t = (edge[1] * (p[0] - a[0]) - edge[0] * (p[1] - a[1])) / denom
            return tuple(np.array(p) + t * d)

        inputs, output = output, []
        if not inputs:
            break
        prev = inputs[-1]
        for cur in inputs:
            if inside(cur):
                if not inside(prev):
                    output.append(intersect(prev, cur))
                output.append(cur)
            elif inside(prev):
                output.append(intersect(prev, cur))
            prev = cur
    return np.array(output) if output else np.zeros((0, 2))


def _polygon_area(poly: np.ndarray) -> float:
    if len(poly) < 3:
        return 0.0
    x, y = poly[:, 0], poly[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def iou_3d(pred: Cuboid, gt: Cuboid) -> float:
    """IoU 3D cua hai hop xoay quanh truc z: dien tich giao BEV nhan do cao chong len nhau."""
    if pred.coordinate_frame != gt.coordinate_frame:
        raise ValueError(
            f"Khac coordinate_frame: {pred.coordinate_frame!r} va {gt.coordinate_frame!r}; "
            "doi ve cung he truoc khi cham"
        )
    # Doi goc ve tam GT: toa do global lon (UTM cua nuPlan) lam cong thuc dien tich mat chinh xac.
    origin = np.array([gt.center_x, gt.center_y])
    inter_area = _polygon_area(_clip_convex(bev_corners(pred) - origin, bev_corners(gt) - origin))
    z_lo = max(pred.center_z - pred.dimension_height / 2, gt.center_z - gt.dimension_height / 2)
    z_hi = min(pred.center_z + pred.dimension_height / 2, gt.center_z + gt.dimension_height / 2)
    inter_vol = inter_area * max(0.0, z_hi - z_lo)
    vol_p = pred.dimension_length * pred.dimension_width * pred.dimension_height
    vol_g = gt.dimension_length * gt.dimension_width * gt.dimension_height
    union = vol_p + vol_g - inter_vol
    return float(inter_vol / union) if union > 0 else 0.0
