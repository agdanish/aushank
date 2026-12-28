"""Simulated ways in which a picture of a bill gets worse between paper and program. Simulation, not photography: docs/v3/ROBUST_PROTOCOL.md says what follows from that.

Written after V3 was frozen and without the code that made the damaged pages on which V1 and V3 were developed (src/aushank/synth/damage.py). Strengths were set on development pages with plain OCR only
(results/v3/robust_strengths.json). Every picture comes from its page and a seed, and from nothing else.

  sent     sent on by a messenger: made smaller, compressed twice
  blur     out of focus and a moving hand
  hand     held in the hand or lying on a table: angle, bent paper, shadow, a dark table around it
  dark     little light: low contrast, yellow cast, noise, the smoothing of a phone
  screen   shown on a screen and photographed: pixel grid, coloured stripes, beat patterns (moire), slight angle
"""
from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image

KINDS, LEVELS = ("sent", "blur", "hand", "dark", "screen"), ("mild", "strong")
P = {"sent": {"mild": (1500, 45), "strong": (1050, 25)},                           # longer side in pixels, quality of the second compression
     "blur": {"mild": (3.2, 5), "strong": (4.2, 8)},                              # spread of the focus and length of the movement, pixels at 300 dots an inch
     "hand": {"mild": (0.035, 0.012, 0.62), "strong": (0.085, 0.03, 0.36)},        # shift of the corners, height of the bend, light left in the shadow
     "dark": {"mild": (0.42, 9.0), "strong": (0.20, 15.0)},                        # contrast that is left, noise
     "screen": {"mild": (2100, 0.6), "strong": (1080, 1.0)}}                       # pixels of the screen over the height of the sheet, strength of the grid
PHOTO = 3200                                                                       # longer side of a photograph


def _size(a: np.ndarray, longer: int) -> np.ndarray:
    k = longer / max(a.shape[:2])
    return cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)


def _jpeg(a: np.ndarray, quality: int) -> np.ndarray:
    b = io.BytesIO()
    Image.fromarray(a).save(b, "JPEG", quality=quality)
    return np.asarray(Image.open(io.BytesIO(b.getvalue())).convert("RGB"))


def _byte(x: np.ndarray) -> np.ndarray:
    return np.clip(x, 0, 255).astype(np.uint8)


def _tilt(a: np.ndarray, shift: float, r: np.random.Generator, ground: tuple[int, int, int], border: float) -> np.ndarray:
    """The page seen from the side, with a border of the ground around it."""
    h, w = a.shape[:2]
    bx, by = border * w, border * h
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src * [1, 1] + [bx, by] + (r.uniform(-shift, shift, (4, 2)) * [w, h]).astype(np.float32)
    return cv2.warpPerspective(a, cv2.getPerspectiveTransform(src, np.float32(dst)), (int(w + 2 * bx), int(h + 2 * by)), flags=cv2.INTER_AREA, borderValue=ground)


def sent(a, p, r):
    side, q = p
    return _jpeg(_jpeg(_size(a, side), min(90, q + 25)), q)


def blur(a, p, r):
    focus, move = p
    x = cv2.GaussianBlur(a, (0, 0), focus)
    n = int(move) * 2 + 1
    k, t = np.zeros((n, n), np.float32), r.uniform(0, np.pi)
    for s in np.linspace(-move / 2, move / 2, 4 * n):
        k[int(round(n // 2 + s * np.sin(t))), int(round(n // 2 + s * np.cos(t)))] = 1
    return _jpeg(_size(cv2.filter2D(x, -1, k / k.sum()), PHOTO), 88)


def hand(a, p, r):
    shift, bend, light = p
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    phase = r.uniform(0, np.pi)
    a = cv2.remap(a, xx, yy + bend * h * np.sin(np.pi * xx / w * r.uniform(0.8, 1.3) + phase), cv2.INTER_LINEAR, borderValue=(255, 255, 255))      # paper that does not lie flat
    x = _tilt(a, shift, r, tuple(int(v) for v in r.integers(40, 95, 3)), 0.05).astype(np.float32)
    H, W = x.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t, at = r.uniform(0, 2 * np.pi), r.uniform(-0.15, 0.15)
    side = ((xx / W - 0.5) * np.cos(t) + (yy / H - 0.5) * np.sin(t) - at) / 0.06                       # an edge of shadow across the page
    x *= (light + (1 - light) / (1 + np.exp(-side)))[..., None]
    return _jpeg(_size(_byte(x + r.normal(0, 2.5, x.shape)), PHOTO), 85)


def dark(a, p, r):
    left, noise = p
    x = _size(a, PHOTO).astype(np.float32) / 255
    x = (0.16 + left * x) * np.float32([1.0, 0.90, 0.70])
    x = 255 * x + cv2.GaussianBlur(r.normal(0, 1, x.shape).astype(np.float32), (0, 0), 0.8) * noise * 1.6
    return _jpeg(cv2.bilateralFilter(_byte(x), 5, 1.6 * noise, 2), 80)                                 # a phone smooths the noise and some of the print with it


def screen(a, p, r):
    rows, grid = p
    k = rows / a.shape[0]
    small = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA).astype(np.float32)           # what the screen can show of the sheet
    n = 6                                                                                              # one pixel of the screen on 6 by 6 points: three coloured stripes and dark lines between
    cell = np.zeros((n, n, 3), np.float32)
    for c in range(3):
        cell[:n - 1, 2 * c:2 * c + 2, c] = 1.0
    cell = (1 - grid) * cell.mean((0, 1)) + grid * cell
    cell /= cell.mean((0, 1))
    side, out = PHOTO / (a.shape[0] * k), []
    t = np.radians(r.uniform(-2.5, 2.5))
    H, W = int(small.shape[0] * side), int(small.shape[1] * side)
    px, py = r.uniform(-0.03, 0.03, 2)                                                                 # seen slightly from the side
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    acc = np.zeros((H, W, 3), np.float32)
    for dy in (-0.25, 0.25):                                                                           # a point of the sensor gathers light from four places
        for dx in (-0.25, 0.25):
            u, v = (xx + dx) / side, (yy + dy) / side
            u, v = u - small.shape[1] / 2, v - small.shape[0] / 2
            z = 1 + px * u / small.shape[1] + py * v / small.shape[0]
            u, v = (np.cos(t) * u - np.sin(t) * v) / z + small.shape[1] / 2, (np.sin(t) * u + np.cos(t) * v) / z + small.shape[0] / 2
            pic = cv2.remap(small, np.floor(u).astype(np.float32), np.floor(v).astype(np.float32), cv2.INTER_NEAREST, borderValue=(18, 18, 18))
            acc += pic * cell[(np.floor(v * n).astype(int) % n), (np.floor(u * n).astype(int) % n)]
    x = cv2.GaussianBlur(acc / 4, (0, 0), 0.7)                                                         # the lens
    x = 255 * np.power(np.clip(x / 255, 0, 1), 0.95) * r.uniform(0.86, 0.96)
    return _jpeg(_byte(x + r.normal(0, 2.0, x.shape)), 88)


WAYS = {"sent": sent, "blur": blur, "hand": hand, "dark": dark, "screen": screen}


def take(img: Image.Image, kind: str, level: str, seed: int) -> Image.Image:
    """The picture that arrives. ``clean`` is the sheet itself at the size of a photograph."""
    a = np.asarray(img.convert("RGB"))
    if kind == "clean":
        return Image.fromarray(_size(a, PHOTO))
    r = np.random.default_rng([seed, KINDS.index(kind), LEVELS.index(level)])
    return Image.fromarray(WAYS[kind](a, P[kind][level], r))
