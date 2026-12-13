"""Summarize measured, paired T16 manual/tool trials.

Only rows with record_status=measured are eligible. Planned, blocked, excluded,
rehearsal, and incomplete groups are never used in the paired aggregates.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path
from typing import Iterable, Mapping

try:
    from .validate_human_results import USER_TEST_FIELDS, validate_rows
except ImportError:  # direct execution from scripts/ or repository root
    from validate_human_results import USER_TEST_FIELDS, validate_rows

ROOT = Path(__file__).resolve().parents[1]
PAIR_FIELDS = ("participant_id", "task_id", "scene_id", "object_id", "repetition")
COUNT_FIELDS = (
    "drawn_frames",
    "edited_frames",
    "accepted_auto_frames",
    "rejected_auto_frames",
    "correction_actions",
)


def _float(row: Mapping[str, str], field: str) -> float:
    return float(row[field])


def _int(row: Mapping[str, str], field: str) -> int:
    return int(row[field])


def _key(row: Mapping[str, str]) -> tuple[str, ...]:
    return tuple(str(row[field]).strip() for field in PAIR_FIELDS)


def _summary(values: Iterable[float]) -> dict[str, float]:
    numbers = list(values)
    return {
        "n": len(numbers),
        "mean": statistics.fmean(numbers),
        "median": statistics.median(numbers),
        "min": min(numbers),
        "max": max(numbers),
    }


def _count_summary(rows: list[Mapping[str, str]], field: str) -> dict[str, float]:
    return _summary(float(_int(row, field)) for row in rows)


def summarize_rows(rows: list[dict[str, str]]) -> dict[str, object]:
    """Return reproducible paired aggregates from validated measured rows."""
    errors = validate_rows(rows, "user_test")
    structural = [error for error in errors if "missing manual/tool pair" not in error]
    if structural:
        raise ValueError("invalid user-test CSV:\n" + "\n".join(structural))

    groups: dict[tuple[str, ...], dict[str, list[dict[str, str]]]] = {}
    for row in rows:
        if row.get("record_status") != "measured":
            continue
        groups.setdefault(_key(row), {"manual": [], "tool": []})[row["condition"]].append(row)

    pairs: list[dict[str, object]] = []
    for key in sorted(groups):
        group = groups[key]
        if len(group["manual"]) != 1 or len(group["tool"]) != 1:
            continue
        manual, tool = group["manual"][0], group["tool"][0]
        manual_duration = _float(manual, "duration_s")
        tool_duration = _float(tool, "duration_s")
        saving_s = manual_duration - tool_duration
        pairs.append(
            {
                "participant_id": key[0],
                "task_id": key[1],
                "scene_id": key[2],
                "object_id": key[3],
                "repetition": key[4],
                "manual_test_id": manual["test_id"],
                "tool_test_id": tool["test_id"],
                "manual_duration_s": manual_duration,
                "tool_duration_s": tool_duration,
                "saving_s": saving_s,
                "saving_pct": saving_s / manual_duration * 100 if manual_duration else None,
                "manual": {field: _int(manual, field) for field in COUNT_FIELDS},
                "tool": {field: _int(tool, field) for field in COUNT_FIELDS},
            }
        )

    if not pairs:
        raise ValueError("no complete measured manual/tool pair found")

    manual_durations = [float(pair["manual_duration_s"]) for pair in pairs]
    tool_durations = [float(pair["tool_duration_s"]) for pair in pairs]
    savings = [float(pair["saving_s"]) for pair in pairs]
    percentages = [float(pair["saving_pct"]) for pair in pairs if pair["saving_pct"] is not None]
    result: dict[str, object] = {
        "pair_count": len(pairs),
        "pairs": pairs,
        "duration_s": {"manual": _summary(manual_durations), "tool": _summary(tool_durations)},
        "saving_s": _summary(savings),
        "saving_pct": {
            "mean_pairwise": statistics.fmean(percentages),
            "median_pairwise": statistics.median(percentages),
            "ratio_of_means": (statistics.fmean(manual_durations) - statistics.fmean(tool_durations))
            / statistics.fmean(manual_durations)
            * 100,
        },
        "counts": {
            condition: {field: _count_summary([pair[condition] for pair in pairs], field) for field in COUNT_FIELDS}
            for condition in ("manual", "tool")
        },
    }
    return result


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(USER_TEST_FIELDS):
            raise ValueError(f"header must exactly match {USER_TEST_FIELDS!r}")
        return list(reader)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-test", type=Path, default=ROOT / "results/user_test.csv")
    parser.add_argument("--out", type=Path, help="write JSON here; otherwise print it")
    args = parser.parse_args()
    try:
        result = summarize_rows(load_rows(args.user_test))
    except (OSError, UnicodeError, ValueError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
