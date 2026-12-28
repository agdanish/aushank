#!/usr/bin/env python3
"""docs/WRITEUP.md as a PDF, and the proof that it keeps to two pages. Needs requirements-video.txt (a browser prints it).

  python tools/writeup_pdf.py [--address=OWNER/NAME]      writes video/writeup.pdf, for the upload. With the address of the public repository the links into it work, and it stands under the title. When it is longer than two pages the print gets a little smaller,
                                         down to 8.6 points; when that is not enough it stops with an error
"""
from __future__ import annotations

import base64
import html
import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOST, SIZES = 2, (10.2, 9.8, 9.5, 9.2, 9.0, 8.8, 8.6)
CSS = """figure{margin:2pt 0 6pt;text-align:center}figure img{width:62%}figcaption{font-size:8pt;color:#555}@page{size:A4;margin:13mm 15mm}body{font:SIZEpt/1.34 "Segoe UI",Lato,Roboto,"Noto Sans","Noto Sans Devanagari",sans-serif;color:#14231d;margin:0}h1{font-size:15pt;margin:0 0 4pt;color:#0c5a43}
p{margin:0 0 5pt}table{border-collapse:collapse;width:100%;font-size:8pt;margin:2pt 0 6pt}td,th{border-bottom:.5pt solid #bbb;padding:1.5pt 5pt 1.5pt 0;text-align:left;vertical-align:top}a{color:#0c5a43}code{font-size:8.6pt}"""


def inline(t: str, repo: str = "") -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', t)
    if repo:
        t = re.sub(r"\[([^\]]+)\]\((?!https?:)([^)]+)\)", lambda m: f'<a href="https://github.com/{repo}/blob/main/{posixpath.normpath("docs/" + m[2])}">{m[1]}</a>', t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)                 # without the address a link into the repository leads nowhere on paper
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"(?<![\w*])[*_](?!\s)([^*_]+)[*_](?!\w)", r"<i>\1</i>", t)


def page(md: str, size: float = SIZES[0], repo: str = "") -> str:
    """Headings, paragraphs, tables, lists and one picture: all that the write-up uses."""
    out = []
    for block in re.split(r"\n\s*\n", re.sub(r"<!--.*?-->[ \t]*\n?", "", md, flags=re.S)):
        rows = [x for x in block.strip().splitlines() if x.strip()]
        if not rows:
            continue
        if m := re.match(r"(#+)\s+(.*)", rows[0]):
            out.append(f"<h{len(m[1])}>{inline(m[2], repo)}</h{len(m[1])}>")
            if repo and len(m[1]) == 1:
                out.append(f'<p>Code, recorded replies and every result: <a href="https://github.com/{repo}">github.com/{repo}</a></p>')
            rows = rows[1:]
        if rows and (m := re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", rows[0].strip())):
            data = base64.b64encode((ROOT / "docs" / m[2]).read_bytes()).decode()
            out.append(f'<figure><img src="data:image/jpeg;base64,{data}"><figcaption>{html.escape(m[1])}</figcaption></figure>')
        elif rows and rows[0].startswith("|"):
            cells = [[inline(c.strip(), repo) for c in r.strip().strip("|").split("|")] for r in rows if not re.fullmatch(r"[|\s:-]+", r)]
            out.append("<table>" + "".join("<tr>" + "".join(f"<{'td' if k else 'th'}>{c}</{'td' if k else 'th'}>" for c in r) + "</tr>" for k, r in enumerate(cells)) + "</table>")
        elif rows and re.match(r"(-|\d+\.)\s", rows[0]):
            out.append("<ul>" + "".join("<li>" + inline(re.sub(r"^(-|\d+\.)\s+", "", r), repo) + "</li>" for r in rows) + "</ul>")
        elif rows:
            out.append(f"<p>{inline(' '.join(rows), repo)}</p>")
    text = "\n".join(out)
    text = re.sub(r"(<p><b>[^<]*</b>)</p>\n<p>", r"\1 ", text)                           # a heading in bold runs into its first sentence
    return f"<!doctype html><meta charset=utf-8><title>Aushank</title><style>{CSS.replace('SIZE', str(size))}</style><body>{text}"


def main() -> int:
    import pypdfium2
    from playwright.sync_api import sync_playwright
    repo = next((x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--address=")), "")
    src, dest = ROOT / "docs/WRITEUP.md", ROOT / "video/writeup.pdf"
    dest.parent.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        for channel in ("chrome", "msedge", None):
            try:
                browser = pw.chromium.launch(channel=channel) if channel else pw.chromium.launch()
                break
            except Exception:                                            # noqa: BLE001
                browser = None
        if browser is None:
            sys.exit("No browser could be started. Install Google Chrome or Microsoft Edge, or run: python -m playwright install chromium")
        for size in SIZES:
            p = browser.new_page()
            p.set_content(page(src.read_text(encoding="utf-8"), size, repo))
            p.pdf(path=str(dest), prefer_css_page_size=True)
            p.close()
            doc = pypdfium2.PdfDocument(str(dest))
            n, text = len(doc), doc[len(doc) - 1].get_textpage()
            low = min((text.get_rect(i)[1] for i in range(text.count_rects())), default=841.9)
            doc.close()
            if n <= MOST:
                break
        browser.close()
    print(f"video/writeup.pdf: {n} pages at {size} points, the last one is {100 * (1 - low / 841.9):.0f}% full")
    if n > MOST:
        sys.exit(f"TOO LONG: {n} pages, {MOST} are allowed. Shorten docs/WRITEUP.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
