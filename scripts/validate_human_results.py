"""Validate the T06/T16 human-study CSV contracts without computing claims.

The validator intentionally accepts blocked/planned templates. It only checks
that measured rows carry enough provenance to be reviewed later; it never
calculates averages, savings, or edit-rate claims.
"""
from __future__ import annotations

import argparse
import csv
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Mapping

MANUAL_FIELDS = [
    "record_id",
    "record_status",
    "measurement_status",
    "participant_id",
    "task_id",
    "scene_id",
    "object_id",
    "frame_start",
    "frame_end",
    "keyframe_count",
    "start_timestamp",
    "end_timestamp",
    "duration_s",
    "drawn_frames",
    "edited_frames",
    "evidence_path",
    "label_class",
    "notes",
]

USER_TEST_FIELDS = [
    "test_id",
    "record_status",
    "measurement_status",
    "participant_id",
    "task_id",
    "condition",
    "order_index",
    "repetition",
    "scene_id",
    "object_id",
    "frame_start",
    "frame_end",
    "keyframe_count",
    "start_timestamp",
    "end_timestamp",
    "duration_s",
    "drawn_frames",
    "edited_frames",
    "accepted_auto_frames",
    "rejected_auto_frames",
    "correction_actions",
    "evidence_path",
    "quality_check_ref",
    "label_class",
    "notes",
]

STATUSES = {"planned", "blocked", "measured", "excluded"}
MEASUREMENT_STATUSES = {"planned", "blocked", "measured", "excluded"}
LABEL_CLASSES = {"measured", "assumed", "projected"}
CONDITIONS = {"manual", "tool"}
MEASUREMENT_FIELDS = {
    "start_timestamp",
    "end_timestamp",
    "duration_s",
    "drawn_frames",
    "edited_frames",
    "accepted_auto_frames",
    "rejected_auto_frames",
    "correction_actions",
}
COUNT_FIELDS = {
    "keyframe_count",
    "drawn_frames",
    "edited_frames",
    "accepted_auto_frames",
    "rejected_auto_frames",
    "correction_actions",
    "order_index",
    "repetition",
    "frame_start",
    "frame_end",
}
RELATIVE_PATH_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/])")


def _text(value: object) -> str:
    return str(value or "").strip()


def _blank(value: object) -> bool:
    return _text(value) == ""


def _numeric(value: str, field: str, line: int, errors: list[str]) -> float | None:
    if _blank(value):
        return None
    try:
        result = float(value)
    except ValueError:
        errors.append(f"line {line}: {field} must be numeric")
        return None
    if not math.isfinite(result) or result < 0:
        errors.append(f"line {line}: {field} must be finite and non-negative")
        return None
    return result


def _integer(value: str, field: str, line: int, errors: list[str]) -> int | None:
    if _blank(value):
        return None
    if not re.fullmatch(r"\d+", value.strip()):
        errors.append(f"line {line}: {field} must be a non-negative integer")
        return None
    return int(value)


def _timestamp(value: str, field: str, line: int, errors: list[str]) -> float | None:
    """Parse elapsed seconds or a compact M:SS timestamp from a task sheet."""
    if _blank(value):
        return None
    text = value.strip()
    if re.fullmatch(r"\d+(?::[0-5]\d){1,2}", text):
        parts = [int(part) for part in text.split(":")]
        seconds = 0
        for part in parts:
            seconds = seconds * 60 + part
        return float(seconds)
    return _numeric(text, field, line, errors)


def _relative_evidence(value: str, line: int, errors: list[str]) -> None:
    if _blank(value):
        errors.append(f"line {line}: measured rows require evidence_path")
        return
    path = value.strip().replace("\\", "/")
    if RELATIVE_PATH_RE.match(value.strip()) or any(part == ".." for part in path.split("/")):
        errors.append(f"line {line}: evidence_path must be relative to the repository")


def _validate_common(row: Mapping[str, str], line: int, errors: list[str], id_field: str) -> None:
    if _blank(row.get(id_field)):
        errors.append(f"line {line}: {id_field} is required")
    status = _text(row.get("record_status"))
    measurement_status = _text(row.get("measurement_status"))
    if status not in STATUSES:
        errors.append(f"line {line}: invalid record_status {status!r}")
    if measurement_status not in MEASUREMENT_STATUSES:
        errors.append(f"line {line}: invalid measurement_status {measurement_status!r}")
    if status == "measured" and measurement_status != "measured":
        errors.append(f"line {line}: measured record must have measurement_status=measured")
    if status == "planned" and measurement_status not in {"planned", "blocked"}:
        errors.append(f"line {line}: planned record must have measurement_status planned or blocked")
    if status == "blocked" and measurement_status != "blocked":
        errors.append(f"line {line}: blocked record must have measurement_status=blocked")
    if status == "excluded" and measurement_status != "excluded":
        errors.append(f"line {line}: excluded record must have measurement_status=excluded")
    label = _text(row.get("label_class"))
    if label and label not in LABEL_CLASSES:
        errors.append(f"line {line}: invalid label_class {label!r}")
    if status == "measured" and label != "measured":
        errors.append(f"line {line}: measured record must have label_class=measured")
    if status == "excluded" and _blank(row.get("notes")):
        errors.append(f"line {line}: excluded records require a reason in notes")

    for field in COUNT_FIELDS:
        if field in row:
            _integer(row.get(field, ""), field, line, errors)
    if "duration_s" in row:
        _numeric(row.get("duration_s", ""), "duration_s", line, errors)
    start_timestamp = _timestamp(row.get("start_timestamp", ""), "start_timestamp", line, errors)
    end_timestamp = _timestamp(row.get("end_timestamp", ""), "end_timestamp", line, errors)
    if (start_timestamp is None) != (end_timestamp is None):
        errors.append(f"line {line}: start_timestamp and end_timestamp must be supplied together")
    elif start_timestamp is not None and end_timestamp is not None and start_timestamp > end_timestamp:
        errors.append(f"line {line}: start_timestamp must be <= end_timestamp")
    if "frame_start" in row and "frame_end" in row:
        start = _integer(row.get("frame_start", ""), "frame_start", line, errors)
        end = _integer(row.get("frame_end", ""), "frame_end", line, errors)
        if start is not None and end is not None and start > end:
            errors.append(f"line {line}: frame_start must be <= frame_end")

    if status != "measured":
        for field in MEASUREMENT_FIELDS:
            if field in row and not _blank(row.get(field)):
                errors.append(f"line {line}: non-measured records must leave {field} blank")


def _validate_manual_row(row: Mapping[str, str], line: int, errors: list[str]) -> None:
    _validate_common(row, line, errors, "record_id")
    if _text(row.get("record_status")) != "measured":
        return
    for field in ("participant_id", "task_id", "scene_id", "object_id", "frame_start", "frame_end", "keyframe_count"):
        if _blank(row.get(field)):
            errors.append(f"line {line}: measured rows require {field}")
    if _blank(row.get("duration_s")) and (_blank(row.get("start_timestamp")) or _blank(row.get("end_timestamp"))):
        errors.append(f"line {line}: measured rows require duration_s or both timestamps")
    for field in ("drawn_frames", "edited_frames"):
        if _blank(row.get(field)):
            errors.append(f"line {line}: measured rows require {field}")
    _relative_evidence(row.get("evidence_path", ""), line, errors)


def _validate_user_row(row: Mapping[str, str], line: int, errors: list[str]) -> None:
    _validate_common(row, line, errors, "test_id")
    condition = _text(row.get("condition"))
    if condition not in CONDITIONS:
        errors.append(f"line {line}: invalid condition {condition!r}")
    if _text(row.get("record_status")) != "measured":
        return
    for field in (
        "participant_id",
        "task_id",
        "order_index",
        "repetition",
        "scene_id",
        "object_id",
        "frame_start",
        "frame_end",
        "keyframe_count",
        "duration_s",
        "drawn_frames",
        "edited_frames",
        "accepted_auto_frames",
        "rejected_auto_frames",
        "correction_actions",
        "quality_check_ref",
    ):
        if _blank(row.get(field)):
            errors.append(f"line {line}: measured rows require {field}")
    _relative_evidence(row.get("evidence_path", ""), line, errors)


def validate_rows(rows: list[dict[str, str]], kind: str) -> list[str]:
    """Return validation errors for already parsed rows."""
    errors: list[str] = []
    expected_id = "record_id" if kind == "manual" else "test_id"
    validator = _validate_manual_row if kind == "manual" else _validate_user_row
    seen_ids: set[str] = set()
    for line, row in enumerate(rows, start=2):
        identifier = _text(row.get(expected_id))
        if identifier in seen_ids and identifier:
            errors.append(f"line {line}: duplicate {expected_id} {identifier!r}")
        seen_ids.add(identifier)
        validator(row, line, errors)

    if kind == "user_test":
        groups: defaultdict[tuple[str, ...], set[str]] = defaultdict(set)
        all_group_rows: defaultdict[tuple[str, ...], list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            if _text(row.get("record_status")) not in {"measured", "excluded"}:
                continue
            key = tuple(_text(row.get(field)) for field in ("participant_id", "task_id", "scene_id", "object_id", "repetition"))
            all_group_rows[key].append(row)
            if _text(row.get("record_status")) == "measured":
                groups[key].add(_text(row.get("condition")))
        for key, conditions in groups.items():
            if conditions == CONDITIONS:
                continue
            excluded_conditions = {
                _text(row.get("condition"))
                for row in all_group_rows[key]
                if _text(row.get("record_status")) == "excluded"
            }
            if not ((CONDITIONS - conditions) <= excluded_conditions):
                errors.append(
                    "missing manual/tool pair for participant/task/scene/object/repetition "
                    + repr(key)
                )
    return errors


def validate_file(path: Path, kind: str) -> tuple[list[dict[str, str]], list[str]]:
    expected = MANUAL_FIELDS if kind == "manual" else USER_TEST_FIELDS
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            header = reader.fieldnames or []
            if header != expected:
                return [], [f"{path}: header must exactly match {expected!r}"]
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], [f"{path}: cannot read CSV: {exc}"]
    if not rows:
        return [], [f"{path}: CSV must contain at least one template or measurement row"]
    return rows, validate_rows(rows, kind)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual", type=Path, required=True, help="T06 manual_baseline.csv")
    parser.add_argument("--user-test", type=Path, required=True, help="T16 user_test.csv")
    args = parser.parse_args()
    failed = False
    for path, kind in ((args.manual, "manual"), (args.user_test, "user_test")):
        rows, errors = validate_file(path, kind)
        if errors:
            failed = True
            print(f"{kind}: INVALID")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"{kind}: valid ({len(rows)} row(s); no aggregates computed)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
