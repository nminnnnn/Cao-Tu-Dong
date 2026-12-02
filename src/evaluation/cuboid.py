"""Cuboid schema dung chung (JSON contract) va validate o bien."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

REQUIRED_KEYS = (
    "object_id", "frame_id", "center_x", "center_y", "center_z",
    "dimension_length", "dimension_width", "dimension_height", "yaw",
    "coordinate_frame", "source",
)
VALID_SOURCES = ("manual", "copy_box", "ego_pose", "interpolation")


@dataclass(frozen=True)
class Cuboid:
    """Don vi: met, radian. Yaw quanh truc z, tam la tam hop (convention nuScenes)."""

    object_id: str
    frame_id: str
    center_x: float
    center_y: float
    center_z: float
    dimension_length: float
    dimension_width: float
    dimension_height: float
    yaw: float
    coordinate_frame: str
    source: str
    category: str = ""
    timestamp: float | None = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Cuboid":
        missing = [k for k in REQUIRED_KEYS if k not in d]
        if missing:
            raise ValueError(f"Cuboid thieu truong: {missing} (object {d.get('object_id')})")
        box = cls(
            object_id=str(d["object_id"]),
            frame_id=str(d["frame_id"]),
            center_x=float(d["center_x"]),
            center_y=float(d["center_y"]),
            center_z=float(d["center_z"]),
            dimension_length=float(d["dimension_length"]),
            dimension_width=float(d["dimension_width"]),
            dimension_height=float(d["dimension_height"]),
            yaw=float(d["yaw"]),
            coordinate_frame=str(d["coordinate_frame"]),
            source=str(d["source"]),
            category=str(d.get("category", "")),
            timestamp=None if d.get("timestamp") is None else float(d["timestamp"]),
        )
        box.validate()
        return box

    def validate(self) -> None:
        dims = (self.dimension_length, self.dimension_width, self.dimension_height)
        if any(v <= 0 for v in dims):
            raise ValueError(f"Kich thuoc phai duong: {dims} (object {self.object_id}, frame {self.frame_id})")
        if self.source not in VALID_SOURCES:
            raise ValueError(f"source khong hop le: {self.source!r}, can mot trong {VALID_SOURCES}")


def index_boxes(boxes: Iterable[Cuboid]) -> dict[tuple[str, str], Cuboid]:
    """Dua danh sach cuboid vao dict (object_id, frame_id); bao loi neu trung."""
    out: dict[tuple[str, str], Cuboid] = {}
    for b in boxes:
        key = (b.object_id, b.frame_id)
        if key in out:
            raise ValueError(f"Trung cuboid cho object {b.object_id} tai frame {b.frame_id}")
        out[key] = b
    return out
