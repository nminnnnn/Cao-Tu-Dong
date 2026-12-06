"""Pooling used by the T22 keyframe curve."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_t22 import summarize  # noqa: E402


def row(status, ok=False, error=None):
    return dict(status=status, ok={"strict": ok} if status == "predicted" else {}, center_error_m=error)


def test_keyframes_and_missing_boxes_stay_in_the_denominator():
    got = summarize([row("keyframe"), row("predicted", True, 0.1), row("predicted", False, 0.5),
                     row("missing")], "strict")
    assert (got["n_hand_drawn"], got["n_auto_ok"], got["n_needs_edit"], got["n_missing"]) == (1, 1, 2, 1)
    assert got["no_draw_no_edit_rate"] == 0.25 and got["ceiling"] == 0.75
    assert got["mean_center_error_m"] == pytest.approx(0.3)
