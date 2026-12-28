#!/usr/bin/env python3
"""Trade-off chart for the report, straight from results/summary.json. Plain SVG, no plotting library.

  python scripts/figures.py            writes docs/figures/tradeoff-<set>.svg
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from aushank import rules                                                          # noqa: E402
SHOW = {"near_expiry": ("Patram + fuzzy + expiry", "#8a8f98", "6 4"), "confidence": ("Patram + token confidence", "#b98a2f", "2 4"), "ocr": ("Plain OCR + fuzzy + expiry", "#5b7fb5", "8 3 2 3"),
        "lean": ("Aushank", "#0c5a43", "")}


def draw(name: str, s: dict, sim: bool) -> str:
    W, H, L, B, T, R = 760, 440, 70, 60, 50, 210
    cs = {k: s["curves"].get(k) or [] for k in SHOW}
    xm = 10.0
    ym = max(5.0, 1.1 * max((y for c in cs.values() for x, y in c if x <= xm), default=5))
    X, Y = lambda x: L + x / xm * (W - L - R), lambda y: H - B - y / ym * (H - B - T)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI,Arial,sans-serif" font-size="14" role="img" aria-label="Failed batches missed against eye checks">',
         f'<rect width="{W}" height="{H}" fill="#fff"/><text x="{L}" y="26" font-size="16" font-weight="600">Failed batches missed against lines a person must check: {name}{" (SIMULATED)" if sim else ""}</text>']
    for i in range(6):
        x, y = xm * i / 5, ym * i / 5
        o += [f'<line x1="{L}" x2="{W - R}" y1="{Y(y):.1f}" y2="{Y(y):.1f}" stroke="#e4e4de"/><text x="{L - 8}" y="{Y(y) + 5:.1f}" text-anchor="end" fill="#555">{y:.0f}</text>',
              f'<text x="{X(x):.1f}" y="{H - B + 20}" text-anchor="middle" fill="#555">{x:.0f}</text>']
    o += [f'<text x="{(L + W - R) / 2}" y="{H - 14}" text-anchor="middle">Innocent lines sent to a person, per 100</text>',
          f'<text transform="translate(20 {(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Failed batches missed, per 100</text>']
    ends = []
    for k, (lab, col, dash) in SHOW.items():
        pts = [(x, y) for x, y in cs[k] if x <= xm]
        if not pts:
            continue
        path = [pts[0]]
        for p in pts[1:]:                                              # a step: nothing improves until the next setting
            path += [(p[0], path[-1][1]), p]
        path.append((xm, path[-1][1]))
        o.append(f'<polyline fill="none" stroke="{col}" stroke-width="{3 if k == "lean" else 2}" stroke-dasharray="{dash}" points="{" ".join(f"{X(x):.1f},{Y(min(y, ym)):.1f}" for x, y in path)}"/>')
        ends.append([Y(path[-1][1]) + 5, lab, col])
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 18)
    o += [f'<text x="{W - R + 8}" y="{y:.1f}" fill="{c}" font-weight="600">{t}</text>' for y, t, c in ends]
    return "\n".join(o) + "\n</svg>\n"


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/summary.json"
    s = json.loads(src.read_text(encoding="utf-8"))
    if len(sys.argv) < 3 and (why := rules.not_the_report(s)):
        sys.exit(f"{src} is not the report: {why}. Its chart does not go into docs/figures: name another folder")
    d = ROOT / "docs/figures" if len(sys.argv) < 3 else Path(sys.argv[2])
    d.mkdir(parents=True, exist_ok=True)
    for n, x in s["sets"].items():
        (d / f"tradeoff-{n}.svg").write_text(draw(n, x, s.get("simulated", False)), encoding="utf-8")
        print("wrote", d / f"tradeoff-{n}.svg")
