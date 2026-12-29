"""How the cameras are arranged on the page."""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .db import Database

WIDE = 2.2  # a picture this many times as wide as it's high is from a camera with two lenses


class Layout(BaseModel):
    order: list[int]
    widths: dict[int, Literal["normal", "half", "wide", "full"]] = {}


def arranged(db: Database, cameras: list[dict]) -> list[dict]:
    """In the chosen order. Until there is one, extra-wide cameras come last, so they share a row."""
    saved = Layout(**db.get_setting("layout", {"order": []}))
    place = {camera: i for i, camera in enumerate(saved.order)}

    def key(c: dict):
        return place.get(c["id"], len(place)), bool(not place and (c["shape"] or 0) >= WIDE), c["id"]

    return [{**c, "width": saved.widths.get(c["id"], "normal")} for c in sorted(cameras, key=key)]


def shape(picture: Path) -> float | None:
    """How many times as wide as high a JPEG is."""
    try:
        with picture.open("rb") as file:
            data = file.read(65536)
    except OSError:
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        kind, size = data[at + 1], int.from_bytes(data[at + 2:at + 4], "big")
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            high, wide = (int.from_bytes(data[at + i:at + i + 2], "big") for i in (5, 7))
            return round(wide / high, 3) if high and wide else None
        at += 2 + size
    return None
