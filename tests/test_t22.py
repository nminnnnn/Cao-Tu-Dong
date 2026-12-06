"""Pooling used by the T22 keyframe curve."""
import json
from pathlib import Path
import sys

from matplotlib.figure import Figure
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_t22  # noqa: E402
from run_t22 import summarize  # noqa: E402


def row(status, ok=False, error=None):
    return dict(status=status, ok={"strict": ok} if status == "predicted" else {}, center_error_m=error)


def test_keyframes_and_missing_boxes_stay_in_the_denominator():
    got = summarize([row("keyframe"), row("predicted", True, 0.1), row("predicted", False, 0.5),
                     row("missing")], "strict")
    assert (got["n_hand_drawn"], got["n_auto_ok"], got["n_needs_edit"], got["n_missing"]) == (1, 1, 2, 1)
    assert got["no_draw_no_edit_rate"] == 0.25 and got["ceiling"] == 0.75
    assert got["mean_center_error_m"] == pytest.approx(0.3)


@pytest.mark.parametrize("n_clips", [1, 2])
def test_cli_handles_missing_groups_and_titles_the_real_clip_count(tmp_path, monkeypatch, n_clips):
    """Only a parked vehicle: no pedestrian and no moving group."""
    identity = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    for c in range(n_clips):
        clip = tmp_path / "in" / f"clip{c}"
        clip.mkdir(parents=True)
        manifest = [dict(frame_id=f"f{i}", timestamp_us=i * 500_000, global_from_lidar=identity) for i in range(5)]
        boxes = [dict(object_id="car", frame_id=f"f{i}", timestamp=i * 0.5, center_x=5.0, center_y=0.0,
                      center_z=0.0, dimension_length=4.0, dimension_width=2.0, dimension_height=1.5, yaw=0.0,
                      coordinate_frame="global", source="manual", category="vehicle") for i in range(5)]
        (clip / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (clip / "scene_gt.json").write_text(json.dumps(boxes), encoding="utf-8")
    titles = []
    original = Figure.suptitle
    monkeypatch.setattr(Figure, "suptitle", lambda fig, text, **kw: (titles.append(text), original(fig, text, **kw)))
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["run_t22.py", "--input", str(tmp_path / "in"), "--out", str(out)])
    run_t22.main()
    assert all((out / name).is_file() for name in ("meta.json", "curve_vehicle.png", "curve_pedestrian.png"))
    noun = "clip" if n_clips == 1 else "clips"
    assert titles and all(f"{n_clips} OpenScene {noun}," in title for title in titles)
