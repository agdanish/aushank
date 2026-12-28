"""What Patram 1.5 actually sees, and how to cut a page so that small codes survive.

The image processor in the released model covers a picture with overlapping tiles of 378 x 378
pixels and never uses more than 24 of them. Each extra tile adds 266 new pixels, so the page is
shrunk until it fits (cols * 266 + 112) x (rows * 266 + 112) with rows * cols <= 24. An A4 page
is therefore never seen wider than about 1,176 pixels, however good the camera. After 2 x 2
pooling one visual token covers 28 x 28 pixels: two or three characters of small print.

A wide, short strip can use the whole 24-tile budget on a few printed lines. The processor does
not enlarge a small picture by itself, so ``to_budget`` enlarges it before it is sent.

The numbers below come from the public preprocessor configuration (max_crops 24, size 378,
patch 14, overlap 4 + 4 patches, pooling 2 x 2). ``scripts/day0_probe.py`` checks them again
against the gated repository before anything depends on them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image

TILE = 378            # side of one tile
STEP = 266            # new pixels each extra tile adds: 378 - (4 + 4) * 14
EDGE = TILE - STEP    # 112
MAX_TILES = 24
TOKEN = 28            # pixels covered by one visual token after pooling


@dataclass(frozen=True)
class Seen:
    rows: int
    cols: int
    scale: float      # size at which the model sees the picture, relative to the picture sent

    @property
    def tiles(self) -> int:
        return self.rows * self.cols


def grids(max_tiles: int = MAX_TILES):
    return [(r, c) for r in range(1, max_tiles + 1) for c in range(1, max_tiles // r + 1)]


def _fit(w: float, h: float, r: int, c: int) -> float:
    return min((c * STEP + EDGE) / w, (r * STEP + EDGE) / h)


def seen(w: int, h: int, max_tiles: int = MAX_TILES) -> Seen:
    """Tiling the processor chooses: the fewest tiles that avoid shrinking, else the least shrinking."""
    ok = [(r * c, -_fit(w, h, r, c), r, c) for r, c in grids(max_tiles) if _fit(w, h, r, c) >= 1]
    if ok:
        _, _, r, c = min(ok)
        return Seen(r, c, 1.0)
    s, _, r, c = max((_fit(w, h, r, c), -r * c, r, c) for r, c in grids(max_tiles))
    return Seen(r, c, s)


def best_zoom(w: int, h: int, max_tiles: int = MAX_TILES) -> float:
    """Largest enlargement that still fits the tile budget without being shrunk again."""
    return max(_fit(w, h, r, c) for r, c in grids(max_tiles))


def to_budget(img: Image.Image, max_zoom: float = 3.0, max_tiles: int = MAX_TILES) -> Image.Image:
    """Enlarge (or shrink) a crop so that it fills the tile budget exactly once.

    Enlarging adds no detail that the camera did not record. It stops the model from spending one
    token on three characters. ``max_zoom`` stops tiny crops from being blown up into mush.
    """
    z = min(max_zoom, best_zoom(img.width, img.height, max_tiles))
    if abs(z - 1) < 0.02:
        return img.convert("RGB")
    size = (max(1, math.floor(img.width * z)), max(1, math.floor(img.height * z)))
    return img.convert("RGB").resize(size, Image.LANCZOS if z > 1 else Image.BOX if z < 0.5 else Image.LANCZOS)


def char_pixels(char_height: float, w: int, h: int) -> float:
    """Height in pixels at which the model sees a character printed ``char_height`` px tall in a w x h picture."""
    return char_height * seen(w, h).scale
