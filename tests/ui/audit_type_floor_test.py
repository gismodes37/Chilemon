"""The dashboard never sets functional text below the 11px legibility floor."""

import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)
FLOOR_PX = 11


def test_no_absolute_font_size_below_floor() -> None:
    too_small = []
    for line_no, line in enumerate(CSS.splitlines(), 1):
        for value, unit in re.findall(r"font-size:\s*([\d.]+)(px|rem)\b", line):
            px = float(value) * (16 if unit == "rem" else 1)
            if px < FLOOR_PX:
                too_small.append(f"{line_no}: {line.strip()}")
    assert not too_small, "\n".join(too_small)
