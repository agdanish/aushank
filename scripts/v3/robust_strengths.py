#!/usr/bin/env python3
"""How strong is each simulated damage of v3/camera.py? Plain OCR on development pages only. No reply of Patram, no closed page.

  .venv/bin/python scripts/v3/robust_strengths.py [pages] [--only blur-strong,screen-mild]      results/v3/robust_strengths.json, and one picture of each kind in the folder given by --show
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def one(job) -> dict:
    os.environ["AUSHANK_OCR_THREADS"] = "1"
    from PIL import Image
    from aushank import codes, page, witness
    from v3 import camera
    name, truth, kind, level, show = job
    bill = Image.open(ROOT / f"v3data/challenge-development/images/{name}.png").convert("RGB")
    k = 2200 / bill.width                                                          # as on the sheets: the bill fills an A4 page at 300 dots an inch
    sheet = Image.new("RGB", (2480, 3508), "white")
    sheet.paste(bill.resize((2200, round(bill.height * k)), Image.LANCZOS), (140, 420))
    img = camera.take(sheet, kind, level, 20273000 + int(name[-3:]))
    if show:
        img.save(Path(show) / f"{kind}-{level}.jpg", quality=92)
    got = [codes.batch(x.get("batch")) for x in witness.read(page.straighten(img)[0])[0] if x.get("batch")]
    want = [codes.batch(b) for b in truth]
    return {"kind": kind, "level": level, "page": name, "right": sum(b in got for b in want), "printed": len(want)}


if __name__ == "__main__":
    n = int(next((a for a in sys.argv[1:] if a.isdigit()), 8))
    show = sys.argv[sys.argv.index("--show") + 1] if "--show" in sys.argv else None
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else []        # measure these again after a change of their strength; the others keep their figures
    from v3 import camera
    rows = [json.loads(x) for x in (ROOT / "v3data/challenge-development/manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    from PIL import Image
    rows = [r for r in rows if r["truth"]["family"] in ("clean", "repeated", "hard_codes", "free_row", "maker_beside") and (s := Image.open(ROOT / f"v3data/challenge-development/{r['image']}").size)[1] * 2200 / s[0] <= 2700][:n]
    jobs = [(r["doc_id"], [x["batch"] for x in r["truth"]["lines"] if x["legible"] == "yes" and x["batch"]], k, v, show if i == 0 else None)
            for i, r in enumerate(rows) for k, v in [("clean", ""), *((k, v) for k in camera.KINDS for v in camera.LEVELS)] if not only or f"{k}-{v}" in only]
    with ProcessPoolExecutor(3) as pool:
        got = list(pool.map(one, jobs))
    f = ROOT / "results/v3/robust_strengths.json"
    old = json.loads(f.read_text(encoding="utf-8")) if only else {}
    out = old.get("result", {})
    before = {k: dict(out[k.replace("-", " ")]) for k in only}
    for k, v in dict.fromkeys((g["kind"], g["level"]) for g in got):
        x = [g for g in got if (g["kind"], g["level"]) == (k, v)]
        out[f"{k} {v}".strip()] = {"batch_numbers_right_by_ocr": sum(g["right"] for g in x), "printed": sum(g["printed"] for g in x)}
    f.write_text(json.dumps({"what": __doc__.splitlines()[0], "pages": len(rows), "settings": camera.P, "result": out, **({"earlier_settings": [*old.get("earlier_settings", []), {k: {"setting": old["settings"][k.split("-")[0]][k.split("-")[1]], **before[k]} for k in only}]} if only else {})}, indent=1), encoding="utf-8")
    for k, v in out.items():
        print(f"{k:14s} {v['batch_numbers_right_by_ocr']:3d} of {v['printed']}")
