#!/usr/bin/env python3
"""Does the whole product work with a live Patram server, on bills that nobody has seen? An engineering smoke test of a few pages. It is no evidence about accuracy.

  export PATRAM_BASE_URL=http://127.0.0.1:8011/v1 PATRAM_MODEL_NAME=...      any Patram 1.5 server (serve/README.md)
  python scripts/live_check.py                    results/live_check.json. Two to four minutes a page on a processor, seconds on a card
  python scripts/live_check.py --seed 5           other bills. Same seed, same bills

It draws new invented bills, puts one batch of the government's list on the first, starts the app as a user does (app/server.py, empty store), sends the files through the same address as the browser, and looks
at the answers. Expected: the listed batch gets STOP SALE or CHECK BY EYE and never NO MATCH; every printed line is on the screen or the app asks for a count; a page that is no bill gets no line that is let
through; a broken file gets a message.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src"), str(ROOT), str(ROOT / "scripts")]


def drawn(seed: int, layout: str, listed: list, recipe: str):
    import make_synthetic as m
    m._init(-1)
    b = m.bills.make(f"fresh-{seed}", seed, m._shapes, layout, 5, m._taken, plant=listed)
    return b, m.damage.apply(m.bills.draw(b, 2200), recipe, seed).image


def as_file(img, kind: str) -> bytes:
    f = io.BytesIO()
    img.convert("RGB").save(f, kind, **({"quality": 90} if kind == "JPEG" else {"resolution": 200}))
    return f.getvalue()


def send(url: str, body: bytes) -> tuple[dict, float]:
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/api/check", data=body, headers={"Content-Type": "application/octet-stream"}), timeout=1800) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        out = {"error": e.read().decode("utf-8", "replace")[:300]}
    return out, round(time.time() - t, 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=281226)
    ap.add_argument("--out", default="results/live_check.json")
    a = ap.parse_args()
    import server
    from aushank import codes
    from PIL import Image, ImageDraw
    server.STORE = Path(tempfile.mkdtemp(prefix="aushank-live-"))
    app = server.App("openai", False)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{http.server_port}"
    listed = next(r for r in app.reg.rows if len(r.batch) >= 7 and r.expiry and r.expiry > "2027" and r.product)
    first, photo = drawn(a.seed, "ruled", [listed], "phone")
    second, page = drawn(a.seed + 1, "dotmatrix", [], "clean_scan")
    letter = Image.new("RGB", (1654, 2339), "white")
    pen = ImageDraw.Draw(letter)
    for k, words in enumerate(("Notice to all residents", "The water supply will be closed on Sunday", "from ten in the morning until four in the afternoon.", "Please fill your tanks on Saturday evening.")):
        pen.text((160, 220 + 90 * k), words, fill="black", font_size=48)
    rows, ok = [], True
    for name, body, bill in (("photo of a bill with one batch of the government's list", as_file(photo, "JPEG"), first), ("another bill as a PDF", as_file(page, "PDF"), second),
                             ("a letter, no bill", as_file(letter, "JPEG"), None), ("a file that is no picture", b"this is not a picture", None)):
        out, sec = send(url, body)
        got = (out.get("pages") or [out])[0]
        lines = got.get("lines") or []
        x = {"file": name, "seconds": sec, "status": got.get("status"), "message": out.get("error") or got.get("error"), "lines": [[ln["batch"], ln["expiry"], ln["status"]] for ln in lines], "asks_for_a_count": bool(lines) and not got.get("rows_proven")}
        if bill:
            want = [codes.batch(ln["batch"]) for ln in bill.lines]
            have = {codes.batch(ln["batch"] or "") for ln in lines}
            x["printed"], x["batches_read_in_every_character"] = [ln["batch"] for ln in bill.lines], sum(w in have for w in want)
            x["as_expected"] = len(lines) >= len(want) or x["asks_for_a_count"]
            if name.startswith("photo"):
                x["listed"] = listed.batch
                x["answer_for_the_listed_batch"] = next((ln["status"] for ln in lines if ln["status"] != "no_match" and any(codes.batch(c["batch"]) == codes.batch(listed.batch) for c in ln["candidates"])), "let through")
                x["as_expected"] = x["as_expected"] and x["answer_for_the_listed_batch"] in ("stop", "check")
        else:
            x["as_expected"] = bool(x["message"]) if body[:4] == b"this" else not any(ln["status"] == "no_match" for ln in lines)
        ok &= x["as_expected"]
        rows.append(x)
        print(json.dumps(x, ensure_ascii=False), flush=True)
    (ROOT / a.out).write_text(json.dumps({"what": __doc__.splitlines()[0], "model": app.live.backend.inner.model if hasattr(getattr(app.live.backend, "inner", None), "model") else None, "seed": a.seed, "at": time.strftime("%Y-%m-%d %H:%M"), "all_as_expected": ok, "files": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("EVERYTHING AS EXPECTED" if ok else "NOT AS EXPECTED, see above")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
