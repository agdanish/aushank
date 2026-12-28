#!/usr/bin/env python3
"""Part D and the end of the gate (docs/rigour/V2_PRIVACY_GATE.md). It can only take pages away.

  python scripts/rigour/v2_gate_apply.py sheets       pages that passed A to C, four on a sheet, into v2/look/ (never in git). For the separate reader
  python scripts/rigour/v2_gate_apply.py close EYES   EYES: {"looked_at": [names], "out": {"v2-017": "handwriting", ...}} -> results/rigour/v2_gate.json, and the list of pages keeps only what passed
  python scripts/rigour/v2_gate_apply.py check        do the list and the pictures fit results/rigour/v2_gate.json? The night job asks this before the first question to Patram
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2, GATE, SCAN = ROOT / "v2", ROOT / "results/rigour/v2_gate.json", ROOT / "results/rigour/v2_gate_scan.json"
LIST, ALL = V2 / "bills/manifest.jsonl", V2 / "bills/masked_before_the_gate.jsonl"
REASONS = ("stamp or signature with a name", "handwriting", "name, address or letterhead", "not a trade invoice", "cannot be judged")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()                         # noqa: E731


def passed() -> list[dict]:
    return [r for r in json.loads(SCAN.read_text(encoding="utf-8"))["pages"] if not (r["A"] or r["B"] or r["C"])]


def sheets() -> None:
    from PIL import Image, ImageDraw, ImageFont
    out = V2 / "look"
    out.mkdir(exist_ok=True)
    ids = [r["doc_id"] for r in passed()]
    font = ImageFont.load_default(28)
    for k in range(0, len(ids), 4):
        sheet = Image.new("RGB", (1560, 1560), "white")
        d = ImageDraw.Draw(sheet)
        for i, name in enumerate(ids[k:k + 4]):
            im = Image.open(V2 / f"bills/images/{name}.png").convert("RGB")
            box = im.convert("L").point(lambda v: 255 if v < 225 else 0).getbbox()
            im = im.crop(box) if box else im
            im.thumbnail((760, 720), Image.LANCZOS)
            x, y = 780 * (i % 2) + 10, 780 * (i // 2) + 45
            sheet.paste(im, (x, y))
            d.rectangle((x - 5, y - 40, x + 765, y + 725), outline="blue")
            d.text((x + 5, y - 38), name, fill="blue", font=font)
        sheet.save(out / f"sheet-{k // 4 + 1:02d}.png")
    print(f"{len(ids)} pages on {-(-len(ids) // 4)} sheets in {out}")


def close(eyes: dict) -> None:
    if (V2 / "recordings").exists():
        sys.exit("REFUSED: Patram has read a page already")
    if GATE.exists():
        sys.exit("REFUSED: the gate is closed already")
    scan = {r["doc_id"]: r for r in json.loads(SCAN.read_text(encoding="utf-8"))["pages"]}
    ok, looked, out = {r["doc_id"] for r in passed()}, set(eyes["looked_at"]), eyes["out"]
    if not ok <= looked or not looked <= set(scan) or not set(out) <= looked or not set(out.values()) <= set(REASONS):      # a page that the second pass took out later has been looked at too
        sys.exit(f"REFUSED: not looked at {sorted(ok - looked)[:5]}, unknown {sorted((looked | set(out)) - set(scan))[:5]}, or a reason outside the list")
    rows = [json.loads(x) for x in LIST.read_text(encoding="utf-8").splitlines() if x.strip()]
    if {r["doc_id"] for r in rows} != set(scan):
        sys.exit("REFUSED: the scan did not cover the list")
    verdict = {n: {"pass": n in ok and n not in out, "reasons": r["A"] + r["B"] + r["C"] + ([f"seen: {out[n]}"] if n in out else []), **({"sha256": r["sha256"]} if n in ok and n not in out else {})} for n, r in sorted(scan.items())}
    keep = [r for r in rows if verdict[r["doc_id"]]["pass"]]
    for r in keep:
        if sha(V2 / "bills" / r["image"]) != verdict[r["doc_id"]]["sha256"]:
            sys.exit(f"REFUSED: the picture of {r['doc_id']} changed since the scan")
    GATE.write_text(json.dumps({"what": "the gate of docs/rigour/V2_PRIVACY_GATE.md, closed before Patram read any page of V2", "gate_sha256": sha(ROOT / "docs/rigour/V2_PRIVACY_GATE.md"), "masked_pages": len(rows), "passed": len(keep),
                                "reasons": dict(Counter(w for v in verdict.values() for w in v["reasons"]).most_common()), "pages": verdict}, indent=1), encoding="utf-8")
    ALL.write_text(LIST.read_text(encoding="utf-8"), encoding="utf-8")
    LIST.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    print(f"{len(keep)} of {len(rows)} pages may be used. Commit {GATE.relative_to(ROOT)} before anything reads them")


def check() -> None:
    if not GATE.exists() or subprocess.run(["git", "diff", "--quiet", "HEAD", "--", str(GATE)], cwd=ROOT).returncode or not subprocess.run(["git", "ls-files", str(GATE)], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        sys.exit("REFUSED: the gate is not closed and committed")
    v = json.loads(GATE.read_text(encoding="utf-8"))["pages"]
    rows = [json.loads(x) for x in LIST.read_text(encoding="utf-8").splitlines() if x.strip()]
    out = ROOT / "results/rigour/v2_withdrawn.json"                                # taken out later, because a typist reported private data
    gone = set(json.loads(out.read_text(encoding="utf-8"))["bills"]) if out.exists() else set()
    if {r["doc_id"] for r in rows} != {n for n, x in v.items() if x["pass"]} - gone:
        sys.exit("REFUSED: the list of pages is not the one that passed")
    if bad := [r["doc_id"] for r in rows if sha(V2 / "bills" / r["image"]) != v[r["doc_id"]]["sha256"]]:
        sys.exit(f"REFUSED: other pictures than the ones that passed: {bad[:5]}")
    print(f"gate: {len(rows)} pages, all fit")


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "sheets":
        sheets()
    elif what == "close":
        close(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
    elif what == "check":
        check()
    else:
        sys.exit(__doc__)
