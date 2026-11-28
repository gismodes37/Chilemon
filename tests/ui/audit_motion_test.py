"""Motion: no overshoot easing, and a reduced-motion alternative that keeps state."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8", errors="replace")


def reduced_motion_block() -> str:
    match = re.search(r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}", CSS, re.S)
    assert match, "dashboard.css has no prefers-reduced-motion block"
    return match.group(1)


def test_no_bounce_easing() -> None:
    for x1, y1, x2, y2 in re.findall(r"cubic-bezier\(([\d.]+),\s*([\d.-]+),\s*([\d.]+),\s*([\d.-]+)\)", CSS):
        assert float(y1) <= 1 and float(y2) <= 1, f"overshoot easing ({x1}, {y1}, {x2}, {y2})"


def test_scaling_pulses_stop_under_reduced_motion() -> None:
    block = reduced_motion_block()
    for selector in (".badge-activity-rx", ".badge-activity-tx", ".ptt-status-transmitting", ".btn-update-available"):
        assert selector in block
    assert "animation: none" in block


def test_modal_does_not_scale_under_reduced_motion() -> None:
    assert ".modal.fade .modal-dialog" in reduced_motion_block()


def test_row_change_feedback_is_kept() -> None:
    block = reduced_motion_block()
    assert "node-row-new" not in block and "node-row-active" not in block
