"""Fonts for rendering. Downloads OFL fonts from the google/fonts repository on first use.

If the download is not possible, falls back to whatever system fonts exist, so that
generation never fails; the fallback is recorded in the manifest because it changes pixels.
"""
from __future__ import annotations

import os
import urllib.request
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

_BASE = "https://raw.githubusercontent.com/google/fonts/main/"
_FILES = {
    "sans": "ofl/lato/Lato-Regular.ttf",
    "sans_bold": "ofl/lato/Lato-Bold.ttf",
    "serif": "ofl/crimsontext/CrimsonText-Regular.ttf",
    "serif_bold": "ofl/crimsontext/CrimsonText-Bold.ttf",
    "mono": "ofl/courierprime/CourierPrime-Regular.ttf",
    "mono_bold": "ofl/courierprime/CourierPrime-Bold.ttf",
    "hand": "ofl/kalam/Kalam-Regular.ttf",            # Indian handwriting face, Latin and Devanagari
    "hand_bold": "ofl/kalam/Kalam-Bold.ttf",
    "hindi": "ofl/poppins/Poppins-Regular.ttf",       # Latin and Devanagari
    "hindi_bold": "ofl/poppins/Poppins-SemiBold.ttf",
}
_FALLBACK = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
             "/Library/Fonts/Arial.ttf", "C:/Windows/Fonts/arial.ttf"]
CACHE = Path(os.environ.get("AUSHANK_FONT_DIR", Path(__file__).parent / "_fonts"))


@lru_cache(maxsize=None)
def path(name: str) -> str:
    target = CACHE / Path(_FILES[name]).name
    if not target.exists():
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(_BASE + _FILES[name], timeout=30) as r:
                data = r.read()
            if len(data) < 10_000:
                raise OSError("font file too small")
            target.write_bytes(data)
        except OSError:
            for f in _FALLBACK:
                if Path(f).exists():
                    return f
            raise
    return str(target)


@lru_cache(maxsize=512)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path(name), size)


def using_fallback() -> list[str]:
    return [n for n in _FILES if Path(path(n)).name != Path(_FILES[n]).name]
