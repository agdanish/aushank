"""Damage that paper bills in India really suffer, applied to a drawn bill. Severity 1 mild, 2 usual, 3 hard.

Sizes scale with the picture, so a phone photo and a small scan are treated alike. Boxes follow
the page through rotation and perspective.
"""
from __future__ import annotations

import io
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .bills import Drawn
from .fonts import font


def _arr(p: Drawn) -> np.ndarray:
    return np.asarray(p.image.convert("RGB")).copy()


def _new(p: Drawn, a: np.ndarray, boxes=None) -> Drawn:
    return Drawn(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), dict(boxes or p.boxes))


def _warp(p: Drawn, m: np.ndarray, size: tuple[int, int], fill) -> Drawn:
    a = cv2.warpPerspective(_arr(p), m, size, flags=cv2.INTER_AREA, borderValue=fill)
    boxes = {}
    for k, (x0, y0, x1, y1) in p.boxes.items():
        q = cv2.perspectiveTransform(np.float32([[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]), m.astype(np.float32))[0]
        boxes[k] = (int(q[:, 0].min()), int(q[:, 1].min()), int(q[:, 0].max()) + 1, int(q[:, 1].max()) + 1)
    return _new(p, a, boxes)


def scan(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Office scan: 1,450 to 1,650 px wide, slight tilt, half a page of paper on a full white page."""
    w = {1: 1650, 2: 1450, 3: 1240}[sev]
    s = w / p.image.width
    h = int(p.image.height * s)
    a = math.radians(rng.uniform(-0.8, 0.8) * sev)
    pad = int(h * rng.uniform(0.02, 0.45))
    m = np.array([[s * math.cos(a), -s * math.sin(a), max(0, h * math.sin(a))], [s * math.sin(a), s * math.cos(a), pad], [0, 0, 1]])
    q = _warp(p, m, (w, h + 2 * pad), (254, 254, 254))
    a = _arr(q).astype(np.int16) + np.random.default_rng(rng.randrange(1 << 30)).normal(0, 2 * sev, (q.image.height, q.image.width, 1)).astype(np.int16)
    return _new(q, a)


def phone(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Phone photo: perspective, rotation, shadow, table top at the edges, a little defocus."""
    w = 3000
    s = w / p.image.width * 0.94
    pw, ph = p.image.width * s, p.image.height * s
    h = int(ph * 1.12)
    j = (0.010, 0.022, 0.036)[sev - 1]
    ox, oy = (w - pw) / 2, (h - ph) / 2
    src = np.float32([[0, 0], [p.image.width, 0], [p.image.width, p.image.height], [0, p.image.height]])
    dst = np.float32([[ox + (x > 0) * pw + rng.uniform(-j, j) * w, oy + (y > 0) * ph + rng.uniform(-j, j) * h] for x, y in src])
    m = cv2.getPerspectiveTransform(src, dst)
    r = np.vstack([cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-1, 1) * (0.8, 2.0, 3.2)[sev - 1], 0.985), [0, 0, 1]])
    q = _warp(p, r @ m, (w, h), (rng.randint(90, 150), rng.randint(75, 125), rng.randint(60, 110)))
    a = _arr(q).astype(np.float32)
    yy, xx = np.mgrid[0:h:16, 0:w:16].astype(np.float32)
    t = rng.uniform(0, 6.28)
    ramp = np.cos(t) * xx / w + np.sin(t) * yy / h
    sh = 1 - (0.14, 0.28, 0.42)[sev - 1] / (1 + np.exp(-(ramp - rng.uniform(-0.2, 0.6)) * 9))
    a *= cv2.resize(sh, (w, h), interpolation=cv2.INTER_LINEAR)[..., None]
    a = cv2.GaussianBlur(a, (0, 0), (0.8, 1.5, 2.6)[sev - 1])
    n = np.random.default_rng(rng.randrange(1 << 30)).normal(0, 3.0 * sev, (h // 2, w // 2)).astype(np.float32)
    return _new(q, a + cv2.resize(n, (w, h))[..., None])


def blur(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    return _new(p, cv2.GaussianBlur(_arr(p), (0, 0), (0.7, 1.05, 1.5)[sev - 1] * p.image.width / 1450))


def carbon(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Second or third carbon copy: blue-violet, soft, uneven, with smears. Lawful and routine for medicine bills."""
    g = np.asarray(p.image.convert("L")).astype(np.float32) / 255
    k = p.image.width / 1450
    ink = cv2.GaussianBlur(1 - g, (0, 0), (0.6, 0.95, 1.3)[sev - 1] * k)
    r = np.random.default_rng(rng.randrange(1 << 30))
    h, w = g.shape
    patch = cv2.resize(r.uniform(0.35, 1.0, (max(2, h // 90), max(2, w // 90))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    grain = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 0.8 * k)
    ink = np.clip(ink * (0.95, 0.75, 0.6)[sev - 1] * (0.55 + 0.45 * patch) * (1 + 0.35 * grain), 0, 1)
    for _ in range(sev):                                    # hand smears
        y, x = rng.randrange(h), rng.randrange(w)
        cv2.ellipse(ink, (x, y), (int(w * 0.06), int(h * 0.015)), rng.uniform(-20, 20), 0, 360, 0.10, -1) if sev > 1 else None
    col = np.array(rng.choice([(62, 58, 140), (48, 66, 150), (84, 52, 128)]), np.float32)
    paper = np.array(rng.choice([(250, 246, 226), (247, 232, 236), (240, 246, 250)]), np.float32)
    return _new(p, paper * (1 - ink[..., None]) + col * ink[..., None])


def ribbon(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Worn dot-matrix ribbon or thermal fade: pale print, paler in a band."""
    a = _arr(p).astype(np.float32)
    h = a.shape[0]
    y = np.arange(h, dtype=np.float32)
    c, wd = rng.uniform(0.25, 0.7) * h, rng.uniform(0.12, 0.3) * h
    k = (0.42, 0.62, 0.76)[sev - 1] * (0.6 + 0.4 * np.exp(-((y - c) / wd) ** 2))
    return _new(p, a + (252 - a) * k[:, None, None])


def photocopy(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    g = np.asarray(p.image.convert("L")).astype(np.float32)
    r = np.random.default_rng(rng.randrange(1 << 30))
    k = p.image.width / 1450
    for _ in range(sev):
        g = cv2.GaussianBlur(g, (0, 0), 0.6 * k)
        g = 255 / (1 + np.exp(-(g + r.normal(0, 13, g.shape).astype(np.float32) - rng.uniform(135, 168)) / 17))
    g[cv2.dilate((r.random(g.shape) < 0.0005 * sev / k ** 2).astype(np.uint8), np.ones((max(2, int(2 * k)),) * 2, np.uint8)) > 0] = 45
    return _new(p, np.repeat(np.clip(g, 0, 255)[..., None], 3, axis=2))


def forwarded(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Sent over a messaging app: shrunk to about 1,280 to 1,600 px and compressed twice."""
    w = {1: 1600, 2: 1280, 3: 1080}[sev]
    s = w / p.image.width
    img = p.image.convert("RGB")
    if s < 1:
        img = img.resize((w, int(p.image.height * s)), Image.BILINEAR)
    else:
        s = 1.0
    for q in ((55, 60), (38, 45), (24, 30))[sev - 1]:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return Drawn(img, {k: tuple(int(v * s) for v in b) for k, b in p.boxes.items()})


def pen(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """What a storekeeper adds: ticks beside lines, circled numbers, a signature, sometimes a stroke across a batch number."""
    img = p.image.convert("RGB").copy()
    d = ImageDraw.Draw(img)
    k = p.image.width / 1450
    col = rng.choice([(25, 45, 150), (30, 30, 40), (170, 30, 45)])
    wd = max(2, int(2.6 * k))
    rows = [v for n, v in p.boxes.items() if n.startswith("row:")]
    x_tick = rng.uniform(0.03, 0.55) * img.width
    for x0, y0, x1, y1 in rows:
        if rng.random() < 0.7:
            h = y1 - y0
            d.line([(x_tick, y0 + 0.5 * h), (x_tick + 0.35 * h, y1 - 0.1 * h), (x_tick + 1.3 * h, y0 - 0.2 * h)], fill=col, width=wd)
    f = font("hand_bold", int(34 * k))
    for _ in range(1 + sev):
        x, y = rng.uniform(0.35, 0.85) * img.width, rng.uniform(0.02, 0.16) * img.height
        t = str(rng.randint(100, 2400))
        d.text((x, y), t, font=f, fill=col)
        if rng.random() < 0.5:
            d.ellipse([x - 12 * k, y - 4 * k, x + f.getlength(t) + 12 * k, y + 50 * k], outline=col, width=wd)
    cells = [v for n, v in p.boxes.items() if n.startswith("batch:")]
    for x0, y0, x1, y1 in rng.sample(cells, min(len(cells), {1: 0, 2: 1, 3: 2}[sev])):
        ym = (y0 + y1) / 2 + rng.uniform(-0.2, 0.2) * (y1 - y0)
        d.line([(x0 + rng.uniform(0, .5) * (x1 - x0), ym + 4 * k), (x1 + 10 * k, ym - 6 * k)], fill=col, width=wd)
    return Drawn(img, dict(p.boxes))


def stamp(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    """Rubber stamp that lands on the table, over one batch number when severity is 2 or more."""
    k = p.image.width / 1450
    f = font("sans_bold", int((22 + 3 * sev) * k))
    word = rng.choice(["RECEIVED", "STOCK ENTERED", "NO EXPIRY NO RETURN", "CHECKED"])
    tw = int(f.getlength(word) + 30 * k)
    lay = Image.new("RGBA", (tw, int(52 * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = (*rng.choice([(70, 50, 160), (30, 60, 170), (165, 35, 60)]), (110, 150, 190)[sev - 1])
    d.rounded_rectangle((2, 2, lay.width - 3, lay.height - 3), int(8 * k), outline=c, width=max(2, int(3 * k)))
    d.text((lay.width // 2, lay.height // 2), word, font=f, fill=c, anchor="mm")
    lay = lay.rotate(rng.uniform(-16, 16), expand=True, resample=Image.BICUBIC)
    cells = [v for n, v in p.boxes.items() if n.startswith("batch:")]
    x0, y0, x1, y1 = rng.choice(cells) if sev > 1 and cells else p.boxes["foot"]
    img = p.image.convert("RGBA")
    at = (int(min(max(0, (x0 + x1) / 2 - lay.width / 2), img.width - lay.width)), int(min(max(0, (y0 + y1) / 2 - lay.height / 2), img.height - lay.height)))
    img.alpha_composite(lay, at)
    return Drawn(img.convert("RGB"), dict(p.boxes))


def fold(p: Drawn, sev: int, rng: random.Random) -> Drawn:
    a = _arr(p).astype(np.float32)
    h, w = a.shape[:2]
    t = max(2, int(2 * w / 1450))
    for _ in range(sev):
        if rng.random() < 0.6:
            y = rng.randint(h // 5, 4 * h // 5)
            a[y - t:y + t] = a[y - t:y + t] * 0.35 + 150
            e = min(h, y + 30 * t)
            a[y:e] *= np.linspace(0.8, 1, e - y)[:, None, None]
        else:
            x = rng.randint(w // 5, 4 * w // 5)
            a[:, x - t:x + t] = a[:, x - t:x + t] * 0.35 + 150
            e = min(w, x + 30 * t)
            a[:, x:e] *= np.linspace(0.8, 1, e - x)[None, :, None]
    return _new(p, a)


STEP = {"scan": scan, "phone": phone, "blur": blur, "carbon": carbon, "ribbon": ribbon, "photocopy": photocopy, "forwarded": forwarded,
        "pen": pen, "stamp": stamp, "fold": fold}

# What a bill goes through, in order: something happens to the paper, then it is captured.
RECIPES = {
    "clean_scan": [("scan", 1)],
    "worn_scan": [("pen", 2), ("scan", 2)],
    "carbon_scan": [("carbon", 2), ("pen", 1), ("scan", 2)],
    "faded_scan": [("ribbon", 2), ("scan", 2)],
    "photocopy": [("pen", 1), ("photocopy", 1), ("scan", 2)],
    "phone": [("pen", 1), ("phone", 1)],
    "phone_hard": [("fold", 1), ("stamp", 2), ("phone", 2)],
    "carbon_phone": [("carbon", 2), ("stamp", 1), ("phone", 2)],
    "forwarded": [("pen", 1), ("phone", 1), ("forwarded", 2)],
    "blurred": [("phone", 2), ("forwarded", 2), ("blur", 3)],          # meant to be refused, not read
}


def apply(p: Drawn, recipe: str, seed: int) -> Drawn:
    rng = random.Random(seed)
    for name, sev in RECIPES[recipe]:
        p = STEP[name](p, sev, rng)
    return p
