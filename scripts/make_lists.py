#!/usr/bin/env python3
"""Turn official failed-batch PDFs into test pages with exact answers.

  python scripts/make_lists.py                          downloads the three copies named below, then makes the pages
  python scripts/make_lists.py lists/*.pdf --pages 40    uses PDFs that you have

These are real government tables: 10 to 14 crowded rows a page, small print, codes without any check
digit. The PDF text layer gives the answer for free. Pages are drawn at 300 dpi, then damaged like the
bills. The text layer is used only as the answer key: Patram gets the picture.

Where to get PDFs (CDSCO posted monthly PDFs up to June 2025):
  https://cdsco.gov.in/opencms/opencms/en/Notifications/Alerts/
  https://medicaldialogues.in/pdf_upload/nsq-alert-for-the-month-of-january-2025-277058.pdf   (copy, central list)
  https://thehealthmaster.com/wp-content/uploads/2025/07/Drug-Alert-JUne-2025-States.pdf      (copy, State list)
  https://thehealthmaster.com/wp-content/uploads/2026/11/Drug-Alert-October-2026-States.pdf   (copy, State list)
Commit this script and the page hashes, not the pages: no open licence was found on the PDFs.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import codes, data, net                                           # noqa: E402
from aushank.registry import Failed                                            # noqa: E402
from aushank.synth import damage                                               # noqa: E402
from aushank.synth.bills import Drawn                                          # noqa: E402

KNOWN = {"central-january-2025.pdf": "https://medicaldialogues.in/pdf_upload/nsq-alert-for-the-month-of-january-2025-277058.pdf",
         "state-june-2025.pdf": "https://thehealthmaster.com/wp-content/uploads/2025/07/Drug-Alert-JUne-2025-States.pdf",
         "state-october-2026.pdf": "https://thehealthmaster.com/wp-content/uploads/2026/11/Drug-Alert-October-2026-States.pdf"}
RECIPES = ["clean_scan", "worn_scan", "photocopy", "phone", "forwarded", "faded_scan"]


def _clean(x) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()


def _code(x) -> str:
    """A batch number broken across two printed lines is one code: 'DEMT-' + '242366B'."""
    return re.sub(r"\s*\n\s*", "", str(x or "")).strip()


def page_rows(page) -> list[dict]:
    """Rows of one PDF page. The page is refused later when its serial numbers do not run without a gap."""
    out = []
    for t in page.extract_tables():
        for r in t:
            if len(r) < 5 or not re.match(r"^\d{1,4}\.?$", _clean(r[0])):
                continue
            if codes.batch(_code(r[2])):
                out.append({"sno": _clean(r[0]).strip("."), "product": _clean(r[1]), "batch": _code(r[2]), "manufactured": _clean(r[3]), "expiry": codes.expiry(_clean(r[4])) or None,
                            "maker": _clean(r[5]) if len(r) > 5 else "", "qty": None, "amount": None})
    return out


def table_rows(pdf: Path, as_failed: bool = False):
    m = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-_ ]*(20\d\d)", pdf.name, re.I)
    month = codes.expiry(f"{m[1]}-{m[2]}") if m else "0000-00"
    rows = []
    with pdfplumber.open(pdf) as doc:
        for p in doc.pages:
            rows += page_rows(p)
    if not as_failed:
        return rows
    kind = "state" if "state" in pdf.name.lower() else "central"
    return [Failed(r["product"], r["batch"], codes.expiry(r["manufactured"]) or "", r["expiry"] or "", r["maker"], "", f"{kind}-{month}", pdf.name) for r in rows]


def download() -> list[Path]:
    """The known copies. One that cannot be had is left out: 30 pages from two lists are enough."""
    out = []
    for name, url in KNOWN.items():
        f = data.DATA / "lists/pdf" / name
        if not f.exists():
            try:
                raw = net.get(url, tries=4)
            except net.DownloadError as e:
                print(e, file=sys.stderr)
                continue
            if raw[:4] != b"%PDF":
                print(f"{url} did not send a PDF, left out", file=sys.stderr)
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(raw)
        out.append(f)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", nargs="*")
    ap.add_argument("--pages", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    found, refused, k = [], 0, 0
    for f in map(Path, a.pdf) if a.pdf else download():
        with pdfplumber.open(f) as doc:
            for n, p in enumerate(doc.pages, 1):
                rows = page_rows(p)
                nums = [int(r["sno"]) for r in rows]
                if len(rows) < 4 or nums != list(range(nums[0], nums[0] + len(nums))):
                    refused += len(rows) > 0
                    continue
                found.append((f, n, rows))
    out = []
    for i, (f, n, rows) in enumerate(found[: a.pages]):
        img = pdfplumber.open(f).pages[n - 1].to_image(resolution=300).original.convert("RGB")
        recipe = RECIPES[i % len(RECIPES)]
        d = damage.apply(Drawn(img, {"foot": (0, img.height - 200, img.width, img.height)}), recipe, a.seed + i)
        name = f"{f.stem[:40]}-p{n:02d}"
        dest = data.DATA / "lists/images" / f"{name}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        d.image.save(dest, quality=92)
        keep = ("sno", "product", "batch", "expiry", "qty", "amount")
        out.append({"doc_id": name, "split": "calibration" if i % 3 == 0 else "test", "image": f"images/{dest.name}", "group": f.stem, "recipe": recipe, "kind": "list",
                    "truth": {"lines": [{c: r.get(c) for c in keep} for r in rows], "amount_total": None, "item_count": None}})
        k += len(rows)
    data.write("lists", out)
    print(f"{len(out)} pages, {k} rows; {refused} pages left out (fewer than four rows, or a gap in the serial numbers)")
    return 0 if out else 1


if __name__ == "__main__":
    sys.exit(main())
