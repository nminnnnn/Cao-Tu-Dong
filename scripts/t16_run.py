"""Time one T16 trial and write it to results/user_test.csv with its evidence.

Run from the repository root, once per arm:
    python scripts/t16_run.py --participant p-02 --clip moving-vehicle --condition manual --order 1
    python scripts/t16_run.py --participant p-02 --clip moving-vehicle --condition tool --order 2

Press Enter to start and to stop. Nothing is written until the stop and the questions are done.
"""
import argparse
import csv
import datetime as dt
import json
from pathlib import Path
import shutil
import time

from validate_human_results import USER_TEST_FIELDS, validate_rows

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "results/user_test.csv"
CLIPS = {
    "ego-stationary": "c9d09ed9289659c3",
    "ego-turn": "284e02c314dc5d3b",
    "moving-vehicle": "d5338ab6d5255f2a",
    "near-stationary-vehicle": "b3ac1610e15b54fa",
}
CHECKLIST = """# Quality check {test_id}

Tick every line before pressing Enter to stop (same list for both arms).

- [ ] Correct target vehicle ({object_id}) on all 41 frames
- [ ] Every frame 0-40 has exactly one cuboid
- [ ] Frames 0, 8, 16, 24, 32, 40 looked at again in BEV and side view
- [ ] Result saved and exported
"""


def ask_count(label: str) -> int:
    while True:
        text = input(f"{label}: ").strip()
        if text.isdigit():
            return int(text)
        print("  Enter a whole number (0 or more).")


def stamp(seconds: float) -> str:
    return dt.datetime.fromtimestamp(seconds).astimezone().isoformat(timespec="seconds")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--participant", required=True, help="pseudonym such as p-02")
    parser.add_argument("--clip", required=True, choices=CLIPS)
    parser.add_argument("--condition", required=True, choices=("manual", "tool"))
    parser.add_argument("--order", required=True, type=int, choices=(1, 2), help="1 = this arm was done first")
    parser.add_argument("--repetition", type=int, default=1)
    args = parser.parse_args()

    with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    same = dict(participant_id=args.participant, scene_id=args.clip, condition=args.condition,
                repetition=str(args.repetition))
    if any(all(r[k] == v for k, v in same.items()) for r in rows):
        raise SystemExit("This trial is already recorded. Use another --repetition.")

    row = next((r for r in rows if r["scene_id"] == args.clip and r["condition"] == args.condition
                and r["record_status"] == "planned"), None)
    if row is None:
        row = dict.fromkeys(USER_TEST_FIELDS, "")
        row["test_id"] = f"T16-{args.clip}-{args.condition}-{args.participant}-r{args.repetition}"
        rows.append(row)
    test_id = row["test_id"]
    folder = ROOT / "evidence/human-test" / args.participant / f"{test_id}-r{args.repetition}"
    folder.mkdir(parents=True, exist_ok=False)
    checklist = folder / "quality_check.md"
    checklist.write_text(CHECKLIST.format(test_id=test_id, object_id=CLIPS[args.clip]), encoding="utf-8")

    input(f"\n{test_id} | {args.participant}\nOpen the task, then press Enter to START. ")
    start, clock, lap = time.time(), time.perf_counter(), None
    if args.condition == "tool":
        input("Press Enter when your 6 keyframes (0,8,16,24,32,40) are saved. ")
        lap = time.perf_counter() - clock
    input("Press Enter to STOP (after the quality check and export). ")
    duration, end = time.perf_counter() - clock, time.time()

    drawn = ask_count("Frames drawn from scratch (include keyframes)")
    edited = ask_count("Existing boxes you changed (frames)")
    if args.condition == "tool":
        accepted = ask_count("Tool boxes kept unchanged (frames)")
        rejected = ask_count("Tool boxes deleted or redrawn (frames)")
    else:
        accepted = rejected = 0
    actions = ask_count("Correction actions (one per centre/yaw/size change on one frame)")
    export = input("Path of the exported annotation file (blank if none): ").strip().strip('"')
    notes = input("Interruptions or problems (blank if none): ").strip()
    if export:
        source = Path(export).expanduser()
        if source.is_file():
            shutil.copy2(source, folder / source.name)
        else:
            notes = f"{notes}; export file not found: {source.name}".strip("; ")
    if lap is not None:
        notes = f"keyframe drawing {lap:.0f} s of total; {notes}".strip("; ")

    log = folder / "timing.json"
    log.write_text(json.dumps(dict(test_id=test_id, participant=args.participant, start=stamp(start),
                                   end=stamp(end), duration_s=round(duration, 1),
                                   keyframe_lap_s=None if lap is None else round(lap, 1),
                                   timing="script stopwatch"), indent=2), encoding="utf-8")
    row.update(
        record_status="measured", measurement_status="measured", label_class="measured",
        participant_id=args.participant, task_id="T16", condition=args.condition,
        order_index=str(args.order), repetition=str(args.repetition), scene_id=args.clip,
        object_id=CLIPS[args.clip], frame_start="0", frame_end="40", keyframe_count="6",
        start_timestamp=f"{start:.0f}", end_timestamp=f"{end:.0f}", duration_s=f"{duration:.1f}",
        drawn_frames=str(drawn), edited_frames=str(edited), accepted_auto_frames=str(accepted),
        rejected_auto_frames=str(rejected), correction_actions=str(actions),
        evidence_path=log.relative_to(ROOT).as_posix(),
        quality_check_ref=checklist.relative_to(ROOT).as_posix(), notes=notes,
    )
    # The other arm of the pair may not exist yet; every other rule must pass.
    errors = [e for e in validate_rows(rows, "user_test") if not e.startswith("missing manual/tool pair")]
    if errors:
        raise SystemExit("Not saved:\n" + "\n".join(errors) + f"\nTiming kept in {log}")
    with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=USER_TEST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {test_id}: {duration:.0f} s. Evidence in {folder.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
