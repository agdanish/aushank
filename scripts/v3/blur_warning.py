#!/usr/bin/env python3
"""Does the app's own warning "This photo is blurred" come on the pictures where failed batches slip by?

  .venv/bin/python scripts/v3/blur_warning.py          results/v3/blur_warning.json. No model runs

The warning and its limit (app/server.py: sharpness, SHARP = 0.17) are from 25 December, set on 10 tuning pages with plain OCR, and are not changed here, whatever comes out. It is advice to take
another photo and changes no answer, so the slips of the damage test (results/v3/robust.json) stay as they are. This question was put after that test had been scored: described, not registered.

Counted: pictures of the damage test in blocks that all 24 bills have, and the 340 bills of the main test, where a warning is a false alarm unless the page is really poor.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "scripts/v3"), str(ROOT), str(ROOT / "src")]
OUT = ROOT / "results/v3/blur_warning.json"


def warned(picture) -> bool:
    import server
    from aushank import page
    s = server.sharpness(page.load(picture))
    return s is None or s < server.SHARP


def main() -> None:
    import server
    import v3_read
    r = json.loads((ROOT / "results/v3/robust.json").read_text(encoding="utf-8"))
    kinds: dict[str, dict] = {}
    for p in r["pictures_one_by_one"]:
        block = f"{p['kind']} {p['level']}".strip()
        if block in r["blocks_not_whole"]:
            continue
        x, w = kinds.setdefault(block, {"pictures": 0, "warned": 0, "recalls": 0, "slips": 0, "slips_on_warned_pictures": 0}), warned(ROOT / f"v3data/robust/images/{p['page']}.jpg")
        x["pictures"] += 1
        x["warned"] += w
        x["recalls"] += p["recalls"]
        x["slips"] += int(p["simple"]["slips"])
        x["slips_on_warned_pictures"] += int(p["simple"]["slips"]) if w else 0
    damaged = {k: sum(x[k] for b, x in kinds.items() if b != "clean") for k in kinds["clean"]}
    slips = {k: v["Aushank"][0] for k, v in json.loads((ROOT / "results/v3/eligible.json").read_text(encoding="utf-8"))["pages_one_by_one"].items()}
    main_ = [(f"{part}:{name}", warned(picture)) for part in ("locked", "reserved") for name, picture in v3_read.docs(part)]
    out = {"what": __doc__.splitlines()[0], "kind": "described afterwards; the warning is unchanged since 25 December", "limit": server.SHARP, "by_kind": kinds, "damaged": damaged,
           "main_test": {"pages": len(main_), "warned": sum(w for _, w in main_), "slips": int(sum(slips.values())), "slips_on_warned_pages": int(sum(slips[p] for p, w in main_ if w)), "pages_warned": [p for p, w in main_ if w]}}
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
