#!/usr/bin/env python3
"""Make the V3 challenge pages (v3/challenge.py). Same seeds, same pages.

  python scripts/v3/make_challenge.py development      60 pages with truth: v3data/challenge-development/{images,manifest.jsonl}, results/v3/challenge_development.json
  python scripts/v3/make_challenge.py locked           120 pages, pictures only: v3data/challenge-locked/{images,seals.json}, results/v3/challenge_locked.json. Nothing about their content is kept or shown,
                                                       only the fingerprints of picture and truth. After the freeze of V3 the truth is drawn again and must fit its fingerprint (``truths``)
  python scripts/v3/make_challenge.py print            24 sheets: v3data/print/{print-these.pdf,seals.json}, results/v3/challenge_print.json
  python scripts/v3/make_challenge.py photos           names the photos in v3data/print/incoming by the mark on the sheet: v3data/challenge-print/{images,photos.json}
                                                       Folders say who and how: incoming/1/flat, incoming/1/careless, incoming/2/flat, incoming/2/careless
  python scripts/v3/make_challenge.py check            draws three development pages again and compares; checks every picture on the disk against its fingerprint

A part that exists is not made again: ``--again`` for the development part only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "v3"), str(ROOT / "src")]

import challenge                                                                   # noqa: E402

DATA, RESULTS = ROOT / "v3data", ROOT / "results/v3"
PHOTO = {".jpg", ".jpeg", ".png", ".webp"}
SYNTH = ["src/aushank/synth/bills.py", "src/aushank/synth/damage.py", "src/aushank/synth/fonts.py", "data/registry/shapes_of_invented_pages.json.gz"]


def folder(part: str) -> Path:
    return DATA / f"challenge-{part}"


def _write(f: Path, x) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(x, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _sha(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def _made_with() -> dict:
    import cv2
    import numpy
    import PIL
    from aushank.synth import fonts
    if missing := fonts.using_fallback():
        sys.exit(f"The fonts of the generator are missing: {missing}. Other fonts would make other pages.")
    return {"version": challenge.VERSION, "script": _sha(ROOT / "v3/challenge.py"), **{f: _sha(ROOT / f) for f in SYNTH}, "pillow": PIL.__version__, "numpy": numpy.__version__, "opencv": cv2.__version__}


def _one(job: tuple[str, int]) -> dict:
    import cv2
    cv2.setNumThreads(1)
    part, k = job
    img, t = challenge.page(part, k, sealing=True)
    f = folder(part) / "images" / f"{t['doc_id']}.png"
    img.save(f)
    row = {"doc_id": t["doc_id"], "image": f"images/{f.name}", "pixels": challenge.mark(img), "truth_mark": challenge.mark(t)}
    return {**row, "truth": t} if part == "development" else row


def _pages(part: str) -> list[dict]:
    (folder(part) / "images").mkdir(parents=True, exist_ok=True)
    jobs = [(part, k) for k in range(challenge.PARTS[part][1])]
    with get_context("spawn").Pool(2) as pool:
        return pool.map(_one, jobs, chunksize=2)


def _whole(rows: list[dict]) -> str:
    """One fingerprint for a part: of all pictures and truths, in their order."""
    return hashlib.sha256("\n".join(f"{r['doc_id']} {r['pixels']} {r['truth_mark']}" for r in rows).encode()).hexdigest()


def development() -> None:
    rows = _pages("development")
    f = folder("development") / "manifest.jsonl"
    f.write_text("".join(json.dumps({"split": "development", "group": r["truth"]["layout"], "recipe": f"{r['truth']['family']}:{r['truth']['variant']}", **r}, ensure_ascii=False) + "\n" for r in rows),
                 encoding="utf-8", newline="\n")
    T = [r["truth"] for r in rows]
    L = [x for t in T for x in t["lines"]]
    _write(RESULTS / "challenge_development.json", {
        "what": "V3 challenge pages, development part. Invented bills, exact truth", "pages": len(T), "seeds": "20270000 to 20270479", "families": dict(sorted(Counter(t["family"] for t in T).items())),
        "variants": dict(sorted(Counter(f"{t['family']}:{t['variant']}" for t in T).items())), "layouts": dict(Counter(t["layout"] for t in T)), "masked": sum(t["masked"] for t in T),
        "pages_with_printed_count": sum(t["item_count"] is not None for t in T), "lines": len(L), "free_lines": sum(x["free"] for x in L), "lines_nobody_can_read": sum(x["legible"] == "no" for x in L),
        "of_these_not_even_visible": sum(not x["visible"] for x in L), "rule": {"GREY": challenge.GREY, "TIMES_NOISE": challenge.TIMES_NOISE, "HIGH": challenge.HIGH, "SEEN": challenge.SEEN},
        "manifest_sha256": _sha(f), "all": _whole(rows), "made_with": _made_with()})
    print(f"{len(T)} pages, {len(L)} lines, {sum(x['legible'] == 'no' for x in L)} of them unreadable -> {f}")


def locked() -> None:
    rows = _pages("locked")
    plan = challenge.plan("locked")
    seal = {"what": "V3 challenge pages, locked part. Fingerprints only: the truth is not on this disk", "pages": len(rows), "seeds": "20271000 to 20271959", "families": dict(sorted(Counter(f for f, _ in plan).items())),
            "order": "blocks of twelve, one page of each family in each; inside a block by SHA-256", "all": _whole(rows), "made_with": _made_with(), "rows": rows}
    _write(folder("locked") / "seals.json", seal)
    _write(RESULTS / "challenge_locked.json", {k: v for k, v in seal.items() if k != "rows"})
    print(f"{len(rows)} pages, {seal['families']}, all {seal['all']}")


def print_part() -> None:
    import pypdfium2 as pdfium
    f = DATA / "print/print-these.pdf"
    f.parent.mkdir(parents=True, exist_ok=True)
    sheets, rows, kinds = [], [], Counter()
    for k in range(challenge.SHEETS):
        img, t = challenge.sheet(k, sealing=True)
        sheets.append(img)
        rows.append({"doc_id": t["doc_id"], "pixels": challenge.mark(img), "truth_mark": challenge.mark(t)})
        kinds["long bill" if t["family"] == "long" else f"{t['family']}:{t['variant']}" if t["family"] == "hard_codes" else t["family"]] += 1
    sheets[0].save(f, save_all=True, append_images=sheets[1:], resolution=300, quality=92)
    doc = pdfium.PdfDocument(f)
    n, size = len(doc), [round(x / 72 * 25.4) for x in doc[0].get_size()]
    marks = [challenge.sheet_number(doc[i].render(scale=150 / 72).to_pil()) for i in range(n)]
    doc.close()
    if n != challenge.SHEETS or marks != list(range(1, n + 1)) or size != [210, 297]:
        sys.exit(f"The PDF is wrong: {n} pages of {size} mm, marks {marks}")
    seal = {"what": "V3 sheets to print and photograph. Fingerprints only: the truth is not on this disk", "pages": n, "seeds": "20272000 to 20272095", "families": dict(sorted(kinds.items())),
            "marks_read_by_program_from_the_pdf": n, "pdf_sha256": _sha(f), "all": _whole(rows), "made_with": _made_with(), "rows": rows}
    _write(DATA / "print/seals.json", seal)
    _write(RESULTS / "challenge_print.json", {k: v for k, v in seal.items() if k != "rows"})
    print(f"{n} pages A4, every mark read from the PDF, {seal['families']} -> {f} ({f.stat().st_size / 1e6:.1f} MB)")


def photos() -> int:
    """Names the photos by their marks. Prints numbers of sheets and nothing of their content. Every photo is saved again without the place and time that the phone wrote into it."""
    from aushank import page
    base, out, bad, used = DATA / "print/incoming", [], [], Counter()
    to = folder("print")
    (to / "images").mkdir(parents=True, exist_ok=True)
    for f in sorted(p for p in base.rglob("*") if p.is_file() and not p.name.startswith(".")):
        way = f.relative_to(base).parts
        who, how = (way[0], way[1].lower()) if len(way) == 3 else ("?", "?")
        if f.suffix.lower() not in PHOTO:
            bad.append(f"{f.relative_to(base)}: no JPG, PNG or WEBP. Set the phone to JPG, or convert it")
            continue
        try:
            img = page.load(f)
        except page.NotAPage as e:
            bad.append(f"{f.relative_to(base)}: {e}")
            continue
        n = challenge.sheet_number(img)
        if n is None and f.stem.upper().startswith("SHEET") and f.stem[5:].strip(" -_")[:2].isdigit():
            n = int(f.stem[5:].strip(" -_")[:2])                       # named by hand
            n = n if 1 <= n <= challenge.SHEETS else None
        if n is None or who not in ("1", "2") or how not in ("flat", "careless"):
            bad.append(f"{f.relative_to(base)}: " + ("no mark could be read. Look at the number on the sheet and name the file SHEET07.jpg" if n is None else "put it into 1/flat, 1/careless, 2/flat or 2/careless"))
            continue
        name = f"v3p-{n:02d}-{who}-{how}"
        used[name] += 1
        name += f"-{used[name]}" if used[name] > 1 else ""
        img.save(to / "images" / f"{name}.jpg", quality=95)
        out.append({"doc_id": name, "sheet": n, "who": who, "how": how, "image": f"images/{name}.jpg", "file": _sha(to / "images" / f"{name}.jpg"), "counts": used[f"v3p-{n:02d}-{who}-{how}"] == 1})
    _write(to / "photos.json", {"what": "photos of the printed sheets. counts: the first photo of a sheet by this person in this way; later ones are spare", "rows": out})
    missing = [f"{n:02d}-{w}-{h}" for n in range(1, challenge.SHEETS + 1) for w in "12" for h in ("flat", "careless") if not used[f"v3p-{n:02d}-{w}-{h}"]]
    print(f"{len(out)} photos named, {len(bad)} not, {len(missing)} of {challenge.SHEETS * 4} missing" + (": " + " ".join(missing) if missing and len(missing) <= 40 else ""))
    print("\n".join(bad))
    return 1 if bad else 0


def truths(part: str) -> dict[str, dict]:
    """The truth of every page of a part, by name. Locked and print parts: only after the freeze, drawn again from their seeds and compared with the fingerprints made before it."""
    if part == "development":
        return {r["doc_id"]: r["truth"] for r in map(json.loads, (folder(part) / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    challenge.must_be_frozen(part)
    seal = json.loads((ROOT / challenge.SEALS[part]).read_text(encoding="utf-8"))["rows"]
    out = {}
    for k, r in enumerate(seal):
        _, t = challenge.page(part, k) if part == "locked" else challenge.sheet(k)
        if challenge.mark(t) != r["truth_mark"] or t["doc_id"] != r["doc_id"]:
            raise SystemExit(f"{r['doc_id']}: the truth differs from its fingerprint. Another version of a library or of the generator?")
        out[r["doc_id"]] = t
    return out


def check() -> int:
    from PIL import Image
    wrong = []
    rows = [json.loads(x) for x in (folder("development") / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    for k in (0, 25, 47):
        img, t = challenge.page("development", k)
        wrong += [f"{t['doc_id']} drawn again: {x}" for x, a, b in (("picture", challenge.mark(img), rows[k]["pixels"]), ("truth", challenge.mark(t), rows[k]["truth_mark"])) if a != b]
    for part in ("development", "locked"):
        f = folder(part) / "seals.json"
        for r in rows if part == "development" else json.loads(f.read_text(encoding="utf-8"))["rows"] if f.exists() else []:
            p = folder(part) / r["image"]
            if p.exists() and challenge.mark(Image.open(p)) != r["pixels"]:
                wrong.append(f"{r['doc_id']}: the picture on the disk differs")
    print("\n".join(wrong) or "everything fits")
    return 1 if wrong else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["development", "locked", "print", "photos", "check"])
    ap.add_argument("--again", action="store_true")
    a = ap.parse_args()
    if a.what in ("photos", "check"):
        return photos() if a.what == "photos" else check()
    there = {"development": folder("development") / "manifest.jsonl", "locked": ROOT / challenge.SEALS["locked"], "print": ROOT / challenge.SEALS["print"]}[a.what]
    if there.exists() and not (a.again and a.what == "development"):
        sys.exit(f"{there.relative_to(ROOT)} exists. It is not made again" + (": --again" if a.what == "development" else ""))
    _made_with()
    {"development": development, "locked": locked, "print": print_part}[a.what]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
