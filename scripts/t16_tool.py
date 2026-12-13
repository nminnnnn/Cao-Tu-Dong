"""T16 tool arm: turn 6 CVAT keyframes into 41 method-C boxes, or count edits afterwards.

    python scripts/t16_tool.py --clip moving-vehicle --keyframes <CVAT export.zip> --out <new folder>
    python scripts/t16_tool.py --clip moving-vehicle --final <CVAT export.zip> --out <same folder>

Exports must be CVAT "Datumaro 3D 1.0". No ground truth is used for any box.
"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cvat.export_track import export_track
from evaluation.cuboid import Cuboid

KEYFRAMES = (0, 8, 16, 24, 32, 40)


def read_export(path: Path) -> dict[int, list[dict]]:
    """Cuboids per CVAT frame from a Datumaro 3D export."""
    frames = {}
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not (name.startswith("annotations/") and name.endswith(".json")):
                continue
            for item in json.loads(archive.read(name))["items"]:
                digits = re.search(r"(\d+)(\.pcd)?$", item["id"])
                if not digits:
                    raise SystemExit(f"Cannot read the frame number from item {item['id']!r}")
                boxes = [a for a in item.get("annotations", []) if a["type"] == "cuboid_3d"]
                if boxes:
                    frames[int(digits.group(1))] = boxes
    if not frames:
        raise SystemExit("No 3D cuboid in this export")
    return frames


def propagate(args, run: Path, frames: list[dict], target: str) -> None:
    exported = read_export(args.keyframes)
    boxes = []
    for index in KEYFRAMES:
        found = exported.get(index, [])
        if len(found) != 1:
            raise SystemExit(f"Frame {index} needs exactly one cuboid, found {len(found)}")
        frame, box = frames[index], found[0]
        matrix = np.asarray(frame["global_from_lidar"])
        center = matrix[:3, :3] @ box["position"] + matrix[:3, 3]
        rotation = matrix[:3, :3] @ Rotation.from_euler("XYZ", box["rotation"]).as_matrix()
        length, width, height = box["scale"]
        boxes.append(Cuboid(
            object_id=target, frame_id=frame["frame_id"], timestamp=frame["timestamp_us"] / 1e6,
            center_x=float(center[0]), center_y=float(center[1]), center_z=float(center[2]),
            dimension_length=length, dimension_width=width, dimension_height=height,
            yaw=float(np.arctan2(rotation[1, 0], rotation[0, 0])), coordinate_frame="global", source="manual"))
    args.out.mkdir(parents=True, exist_ok=False)
    keyfile = args.out / "keyframe_boxes.json"
    keyfile.write_text(json.dumps([asdict(b) for b in boxes], indent=2), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "scripts/run_propagation.py"), "--data", str(args.data),
                    "--manifest", str(run / "manifest.json"), "--keyframes", str(keyfile),
                    "--out", str(args.out / "propagation")], check=True, stdout=subprocess.DEVNULL)
    export_track(run, args.data, args.out / "cvat", args.out / "propagation/fixed", "C")
    print(f"Upload this file to the same CVAT task (Datumaro 3D 1.0): {args.out / 'cvat/pred_c.zip'}")


def count_edits(args) -> None:
    before = read_export(args.out / "cvat/pred_c.zip")
    after = read_export(args.final)
    kept = edited = removed = 0
    for index, (old,) in before.items():
        if index in KEYFRAMES:
            continue
        new = after.get(index, [])
        if not new:
            removed += 1
            continue
        turn = np.subtract(new[0]["rotation"], old["rotation"])
        turn = (turn + np.pi) % (2 * np.pi) - np.pi  # -pi and pi are the same angle
        same = bool(np.abs(turn).max() <= 0.011 and all(
            np.allclose(old[k], new[0][k], atol=0.011, rtol=0) for k in ("position", "scale")))
        kept, edited = kept + same, edited + (not same)
    print("Answers for t16_run.py:")
    print(f"  Frames drawn from scratch: {len(KEYFRAMES)}")
    print(f"  Existing boxes you changed: {edited}")
    print(f"  Tool boxes kept unchanged: {kept}")
    print(f"  Tool boxes deleted or redrawn: {removed}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", required=True,
                        choices=("ego-stationary", "ego-turn", "moving-vehicle", "near-stationary-vehicle"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--keyframes", type=Path, help="export holding your 6 keyframes")
    mode.add_argument("--final", type=Path, help="export after review, to count edits")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=ROOT / "data/openscene")
    args = parser.parse_args()
    args.out, args.data = args.out.resolve(), args.data.resolve()
    run = ROOT / "results/openscene" / args.clip
    frames = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    target = next(iter(json.loads((run / "keyframes.json").read_text(encoding="utf-8"))))
    if args.keyframes:
        propagate(args, run, frames, target)
    else:
        count_edits(args)


if __name__ == "__main__":
    main()
