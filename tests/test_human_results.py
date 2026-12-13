from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.validate_human_results import (
    MANUAL_FIELDS,
    USER_TEST_FIELDS,
    validate_file,
)

ROOT = Path(__file__).resolve().parents[1]
MANUAL_TEMPLATE = ROOT / "results" / "manual_baseline.csv"
USER_TEMPLATE = ROOT / "results" / "user_test.csv"


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def manual_row(**overrides: str) -> dict[str, str]:
    row = {field: "" for field in MANUAL_FIELDS}
    row.update(
        record_id="m-1",
        record_status="measured",
        measurement_status="measured",
        participant_id="p-1",
        task_id="T06",
        scene_id="scene-0655",
        object_id="object-1",
        frame_start="0",
        frame_end="40",
        keyframe_count="11",
        duration_s="42.5",
        drawn_frames="41",
        edited_frames="7",
        evidence_path="evidence/p-1/t06.json",
        label_class="measured",
    )
    row.update(overrides)
    return row


def user_row(condition: str, **overrides: str) -> dict[str, str]:
    row = {field: "" for field in USER_TEST_FIELDS}
    row.update(
        test_id=f"u-{condition}",
        record_status="measured",
        measurement_status="measured",
        participant_id="p-1",
        task_id="T16",
        condition=condition,
        order_index="1" if condition == "manual" else "2",
        repetition="1",
        scene_id="scene-0655",
        object_id="object-1",
        frame_start="0",
        frame_end="40",
        keyframe_count="11",
        duration_s="30.0" if condition == "tool" else "50.0",
        drawn_frames="11" if condition == "tool" else "41",
        edited_frames="3" if condition == "tool" else "8",
        accepted_auto_frames="30" if condition == "tool" else "0",
        rejected_auto_frames="0" if condition == "tool" else "0",
        correction_actions="3" if condition == "tool" else "8",
        evidence_path="evidence/p-1/t16.json",
        quality_check_ref="sheet/p-1-t16",
        label_class="measured",
    )
    row.update(overrides)
    return row


def test_committed_templates_are_explicitly_blocked_and_valid() -> None:
    manual_rows, manual_errors = validate_file(MANUAL_TEMPLATE, "manual")
    user_rows, user_errors = validate_file(USER_TEMPLATE, "user_test")
    assert len(manual_rows) == 4
    assert len(user_rows) == 8
    assert manual_errors == []
    assert user_errors == []


def test_header_must_match_exactly(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    write_csv(path, MANUAL_FIELDS[:-1], [])
    _, errors = validate_file(path, "manual")
    assert errors and "header must exactly match" in errors[0]


def test_blocked_row_cannot_contain_measurement(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    row = {field: "" for field in MANUAL_FIELDS}
    row.update(record_id="blocked", record_status="blocked", measurement_status="blocked", duration_s="2")
    write_csv(path, MANUAL_FIELDS, [row])
    _, errors = validate_file(path, "manual")
    assert any("duration_s" in error for error in errors)


def test_timestamps_must_be_a_complete_ordered_pair(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    row = manual_row(start_timestamp="20", end_timestamp="10", duration_s="")
    write_csv(path, MANUAL_FIELDS, [row])
    _, errors = validate_file(path, "manual")
    assert any("start_timestamp must be <= end_timestamp" in error for error in errors)


def test_measured_row_requires_evidence_and_nonnegative_counts(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    row = manual_row(evidence_path="", edited_frames="-1")
    write_csv(path, MANUAL_FIELDS, [row])
    _, errors = validate_file(path, "manual")
    assert any("evidence_path" in error for error in errors)
    assert any("edited_frames" in error for error in errors)


def test_frame_range_and_absolute_evidence_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    row = manual_row(frame_start="40", frame_end="0", evidence_path=r"C:\secret\recording.json")
    write_csv(path, MANUAL_FIELDS, [row])
    _, errors = validate_file(path, "manual")
    assert any("frame_start" in error for error in errors)
    assert any("relative" in error for error in errors)


def test_duplicate_record_ids_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "manual.csv"
    write_csv(path, MANUAL_FIELDS, [manual_row(), manual_row()])
    _, errors = validate_file(path, "manual")
    assert any("duplicate record_id" in error for error in errors)


def test_complete_user_test_pair_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "user.csv"
    write_csv(path, USER_TEST_FIELDS, [user_row("manual"), user_row("tool")])
    _, errors = validate_file(path, "user_test")
    assert errors == []


def test_user_test_requires_both_conditions(tmp_path: Path) -> None:
    path = tmp_path / "user.csv"
    write_csv(path, USER_TEST_FIELDS, [user_row("manual")])
    _, errors = validate_file(path, "user_test")
    assert any("missing manual/tool pair" in error for error in errors)


def test_excluded_counterpart_can_explain_missing_pair(tmp_path: Path) -> None:
    path = tmp_path / "user.csv"
    excluded = user_row(
        "tool",
        test_id="u-tool-excluded",
        record_status="excluded",
        measurement_status="excluded",
        label_class="",
        duration_s="",
        drawn_frames="",
        edited_frames="",
        accepted_auto_frames="",
        rejected_auto_frames="",
        correction_actions="",
        evidence_path="",
        quality_check_ref="",
        notes="Tool arm unavailable on this machine.",
    )
    write_csv(path, USER_TEST_FIELDS, [user_row("manual"), excluded])
    _, errors = validate_file(path, "user_test")
    assert errors == []


def test_unknown_condition_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "user.csv"
    write_csv(path, USER_TEST_FIELDS, [user_row("automatic")])
    _, errors = validate_file(path, "user_test")
    assert any("invalid condition" in error for error in errors)


def test_measured_pair_summary_keeps_pairwise_and_ratio_metrics() -> None:
    from scripts.summarize_human_results import summarize_rows

    rows = [
        user_row("manual", test_id="u1-manual", duration_s="100"),
        user_row("tool", test_id="u1-tool", duration_s="60"),
    ]
    result = summarize_rows(rows)
    assert result["pair_count"] == 1
    assert result["pairs"][0]["saving_s"] == 40.0
    assert result["pairs"][0]["saving_pct"] == 40.0
    assert result["saving_pct"]["mean_pairwise"] == 40.0
    assert result["saving_pct"]["ratio_of_means"] == 40.0


def test_summary_ignores_planned_rows() -> None:
    from scripts.summarize_human_results import summarize_rows

    rows = [user_row("manual"), user_row("tool")]
    rows[0]["record_status"] = "planned"
    rows[0]["measurement_status"] = "blocked"
    rows[0]["duration_s"] = ""
    rows[0]["drawn_frames"] = ""
    rows[0]["edited_frames"] = ""
    rows[0]["accepted_auto_frames"] = ""
    rows[0]["rejected_auto_frames"] = ""
    rows[0]["correction_actions"] = ""
    with pytest.raises(ValueError, match="no complete"):
        summarize_rows(rows)
