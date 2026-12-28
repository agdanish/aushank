#!/usr/bin/env python3
"""A quick page for a PERSON to check batch and expiry labels. About 15 minutes for the 170 lines of the test bills.

  python scripts/label_page.py blind          then open http://127.0.0.1:8765

First come screens with five rows on which two drafts agree: press the number of a row that is wrong, then Enter. Then the rows that
need a closer look, one by one: Enter accepts, or type what is printed. About one row in twelve carries a mistake that we put there
on purpose. Finding it shows that the check works, and the report says how many were found. Such a row never becomes a label.
Every answer is saved at once to data/labels/checked/<split>.csv with the time and the seconds it took. Only a person writes that file.

Drafts: data/labels/draft/<split>.csv (OCR) and, if present, data/labels/draft2/<split>.csv (a second reader
that is not Patram). Afterwards: python scripts/label_page.py blind --apply   puts the labels in the manifest. For dev and
holdout --apply takes the second draft when no person has checked them, and the report then says so.

  python scripts/label_page.py blind --phone labels.html      the same questions as ONE file that a person opens on a phone, without this machine
  python scripts/label_page.py blind --answers answers.txt    takes over what the person sent back from that file. Never write such a file yourself

  python scripts/label_page.py dev --sheets          the table of every masked bill as a sharp picture in data/labels/sheets/dev,
                                                     for the second reader who drafts data/labels/draft2/dev.csv by eye
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import hashlib
import io
import json
import random
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image                                                              # noqa: E402

from aushank import bench, codes, data, mock, page, witness                                  # noqa: E402
from aushank.channel import LOOKALIKE                                             # noqa: E402
from aushank.schema import FIELDS, Cell, ReadLine                                 # noqa: E402

COLS = ["bill_id", "line", "sno", "product", "batch", "expiry", "qty", "amount", "legible", "source", "checked_at", "seconds"]
GROUP, PLANT = 5, 12                  # rows on one screen when both drafts agree; one planted mistake for so many of them
PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Check labels</title>
<style>body{font:17px/1.45 system-ui;margin:0 auto;max-width:1240px;padding:12px 18px;color:#17211c;background:#fbfaf6}img{max-width:100%;border:1px solid #b9b4a4;background:#fff;display:block}
input{font:26px ui-monospace,monospace;padding:8px 10px;width:13em;border:2px solid #7b8580;border-radius:6px}label{display:inline-block;margin:10px 18px 0 0}
.d{color:#6a5a18}button{font-size:17px;padding:9px 16px;margin:12px 10px 0 0}#bar{height:6px;background:#0b6b4f;width:0}
.r{border-left:8px solid #0b6b4f;padding:4px 0 8px 12px;margin:0 0 12px;cursor:pointer}.r.x{border-color:#b3261e;background:#fbe9e7}.t{font:600 27px ui-monospace,monospace;letter-spacing:.06em}.t small{font:15px system-ui;letter-spacing:0;color:#555;margin-left:1.2em}</style>
<div id=bar></div><p id=where></p><div id=many></div><form id=f hidden><img id=im alt="printed row"><p>Column headings are on top. Type what is PRINTED, not what looks right.</p>
<label>Batch<br><input id=batch autocomplete=off></label><label>Expiry (MM/YY)<br><input id=expiry autocomplete=off></label><p id=drafts class=d></p>
<button>Save and next (Enter)</button><button type=button id=no>Cannot be read by eye</button><button type=button id=not>Not a medicine line</button></form><button id=ok hidden>All others are right (Enter)</button>
<script>let s=null,t=0,bad=new Set();const $=x=>document.getElementById(x);
async function next(){s=await (await fetch('/next')).json();bad=new Set();t=Date.now();$('bar').style.width=(100*s.done/Math.max(1,s.done+s.left))+'%';window.scrollTo(0,0);
if(s.kind=='end'){document.body.innerHTML='<h2>Done. You can close this page.</h2><p>'+s.text+'</p>';return}
$('f').hidden=s.kind!='one';$('ok').hidden=$('many').hidden=s.kind!='group';
if(s.kind=='group'){$('where').textContent='Is the text under each picture exactly what is printed? Press the number of every row that is wrong, then Enter. '+s.left+' rows left.';$('many').replaceChildren(...s.rows.map((r,k)=>{
const d=document.createElement('div'),i=new Image(),x=document.createElement('div'),m=document.createElement('small');d.className='r';i.src='/row?i='+r.n;i.alt='printed row';x.className='t';x.textContent=(k+1)+'.  '+r.batch+'   '+r.expiry;m.textContent=r.product||'';x.append(m);d.append(i,x);d.onclick=()=>flip(k);return d}));document.activeElement&&document.activeElement.blur()}
else{$('where').textContent='Look closely. Bill '+s.bill_id+', row '+s.line+'   '+(s.product||'')+'   '+s.left+' rows left.';$('im').src='/row?i='+s.n;$('batch').value=s.batch;$('expiry').value=s.expiry;$('drafts').textContent=s.note;$('batch').focus();$('batch').select()}}
function flip(k){const d=$('many').children[k];if(!d)return;bad.has(k)?bad.delete(k):bad.add(k);d.classList.toggle('x')}
async function post(o){await fetch('/save',{method:'POST',body:JSON.stringify({...o,id:s.id,seconds:(Date.now()-t)/1000})});next()}
const one=leg=>post({batch:$('batch').value,expiry:$('expiry').value,legible:leg});
$('f').onsubmit=e=>{e.preventDefault();if(!$('batch').value.trim()){alert('Type the batch number, or use a button below');return}one('yes')};$('no').onclick=()=>one('no');$('not').onclick=()=>one('drop');$('ok').onclick=()=>post({wrong:[...bad]});
document.onkeydown=e=>{if(!s||s.kind!='group')return;if(e.key>='1'&&e.key<='9')flip(+e.key-1);if(e.key=='Enter'){e.preventDefault();post({wrong:[...bad]})}};next()</script>"""


class Queue:
    """What the person sees, in order: groups of rows on which both drafts agree, then single rows. Planted mistakes stand among the groups."""

    def __init__(self, todo: list[dict], seed: int = 0, size: int = GROUP):
        rng = random.Random(seed)
        sure = [t for t in todo if t["agreed"]]
        self.ones, self.shown, self.done, self.lock = [t for t in todo if not t["agreed"]], {}, 0, threading.Lock()
        self.count, rows = 0, [dict(t) for t in sure]
        for t in rng.sample(sure, len(sure) // PLANT if len(sure) >= PLANT else 0):
            code = t["batch"]
            at = rng.choice([i for i, ch in enumerate(code) if ch.upper() in LOOKALIKE])
            wrong = code[:at] + rng.choice(LOOKALIKE[code[at].upper()]) + code[at + 1:]
            rows.insert(rng.randrange(len(rows) + 1), {**t, "batch": wrong, "planted": True})
        self.groups = [rows[i:i + size] for i in range(0, len(rows), size)]

    def next(self) -> dict:
        with self.lock:
            if not self.groups and not self.ones and self.shown:            # screens that were shown and never answered: the page was loaded again
                self.groups = [x for x in self.shown.values() if x[0]["agreed"]]
                self.ones = [r for x in self.shown.values() if not x[0]["agreed"] for r in x]
                self.shown.clear()
            self.count += 1
            left, base = sum(map(len, self.groups)) + len(self.ones), {"done": self.done, "id": self.count}
            if self.groups:
                rows = self.groups.pop(0)
                self.shown[base["id"]] = rows
                return {**base, "kind": "group", "left": left, "rows": [{k: r[k] for k in ("n", "batch", "expiry", "product")} for r in rows]}      # nothing says which one was planted
            if self.ones:
                r = self.ones.pop(0)
                self.shown[base["id"]] = [r]
                return {**base, "kind": "one", "left": left, **{k: r[k] for k in ("n", "bill_id", "line", "product", "batch", "expiry", "note")}}
            return {**base, "kind": "end", "left": 0}

    def answer(self, x: dict) -> tuple[list[tuple[dict, dict]], list[bool]]:
        """(rows to save with their answer, for every planted mistake on this screen: was it noticed)."""
        with self.lock:
            rows, sec = self.shown.pop(int(x["id"]), []), float(x["seconds"])
            self.done += len(rows)
            if "wrong" not in x:
                return [(r, {"batch": x["batch"].strip(), "expiry": x["expiry"].strip(), "legible": x["legible"], "seconds": round(sec, 1)}) for r in rows], []
            keep, planted = [], []
            for k, r in enumerate(rows):
                if r.get("planted"):
                    planted.append(k in x["wrong"])
                elif k in x["wrong"]:
                    self.ones.append({**r, "agreed": False, "note": "You marked this row as wrong. Correct it here."})
                else:
                    keep.append((r, {"batch": r["batch"], "expiry": r["expiry"], "legible": "yes", "seconds": round(sec / len(rows), 1)}))
            return keep, planted


def rounds(todo: list[dict], again: int, which: str = "") -> Queue:
    """Round 1: every row. A later round, after planted mistakes had been passed over: only the rows of the groups, one on each screen, with other planted mistakes, and the single rows named in ``which``."""
    if again < 2:
        return Queue(todo)
    named = set(which.split(",")) - {""}
    again_rows = [t for t in todo if f"{t['bill_id']}:{t['line']}" in named]
    if again > 2:                                                       # after that: single rows only
        q = Queue([])
        q.ones = [{**t, "agreed": False} for t in again_rows]
        return q
    return Queue([t for t in todo if t["agreed"] or t in again_rows], seed=again, size=1)


def sheets(split: str) -> None:
    """Only the table, 1,560 pixels wide and in parts that are not taller: what a second reader can see without shrinking. The page above and below
    the table is left out, so there is less to read and less that could be private."""
    out = data.DATA / "labels/sheets" / split
    out.mkdir(parents=True, exist_ok=True)
    for r in data.rows("bills", split):
        img, _ = page.straighten(Image.open(data.DATA / "bills" / r["image"]).convert("RGB"))
        lines, head = witness.read(img)
        bands = [x.band for x in lines if x.band]
        top = max(0, int(head[0]) - 20) if head else 0
        end = min(img.height, max(b[1] for b in bands) + 3 * (bands[0][1] - bands[0][0])) if bands else img.height      # room below: OCR may have missed the last rows
        cut = img.crop((0, top, img.width, end))
        cut = cut.resize((1560, max(1, round(cut.height * 1560 / cut.width))), Image.LANCZOS)
        n = 0
        for y in range(0, cut.height, 1400):                          # parts overlap by 100 pixels, so no row is cut in both
            n += 1
            cut.crop((0, y, 1560, min(cut.height, y + 1500))).save(out / f"{r['doc_id']}-{n}.png")
            if y + 1500 >= cut.height:
                break
    print(f"{len(list(out.glob('*.png')))} pictures in {out}")


def planted_before(split: str) -> list[dict]:
    """Every planted mistake and whether it was noticed, with its round. Rounds that were thrown away stay in the file."""
    f = data.DATA / "labels/checked" / f"{split}.planted.jsonl"
    return [{"round": 1, **json.loads(x)} for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


def noticed(split: str) -> list[bool]:
    """Of the last round, whose answers count."""
    all_ = planted_before(split)
    return [x["noticed"] for x in all_ if x["round"] == max(y["round"] for y in all_)]


def thrown_away(split: str) -> str:
    all_ = planted_before(split)
    old = [x for x in all_ if x["round"] < max(y["round"] for y in all_)]
    return f"; in an earlier round {sum(x['noticed'] for x in old)} of {len(old)} were noticed, and its answers to rows on which both drafts agree were thrown away" if old else ""


def same(a: dict, b: dict) -> bool:
    return codes.batch(a["batch"]) == codes.batch(b["batch"]) and codes.expiry(a["expiry"]) == codes.expiry(b["expiry"])


def merged(first: list[dict], second: list[dict]) -> list[tuple[dict, dict]]:
    """Rows of one bill from two independent drafts, in the order of the page: (row, what the page shows beside it).

    The rows are paired by what is printed on them. Pairing by row number would shift every row after one that OCR missed, and
    the missed row, the very one that matters, would never be asked about. A row that only the second reader has gets a number
    from 501 on, so that answers already saved keep their row."""
    as_read = lambda rows: [ReadLine({k: Cell(r.get(k) or None) for k in FIELDS}) for r in rows]                                   # noqa: E731
    pair = mock.pairs(as_read(first), as_read(second))
    out = []
    for i, r in enumerate(first):
        s, item = second[pair[i]] if i in pair else None, {"batch": r["batch"], "expiry": r["expiry"], "note": "", "agreed": False}
        lost = "not found by OCR" in (r.get("source") or "")
        if s and lost:
            item = {**item, "batch": s["batch"], "expiry": s["expiry"], "note": "OCR did not find this row, the second reader did. Compare with the table below."}
        elif lost:
            item["note"] = "OCR did not find this row. Look for it in the table below. If it is not on the bill, press the third button."
        elif s and not same(r, s):
            item = {**item, "batch": r["batch"] if codes.batch(r["batch"]) == codes.batch(s["batch"]) else "", "expiry": r["expiry"] if codes.expiry(r["expiry"]) == codes.expiry(s["expiry"]) else "",
                    "note": f"Drafts disagree. OCR: {r['batch']} {r['expiry']}   second reader: {s['batch']} {s['expiry']}"}
        elif second and not s:
            item["note"] = "Only OCR has this row. If it is no medicine line, press the third button."
        elif s:
            item["agreed"] = bool(codes.batch(r["batch"]) and codes.expiry(r["expiry"]))
        out.append((float(i), r, item))
    back = {j: i for i, j in pair.items()}
    for j, s in enumerate(second):
        if j not in back:
            before = max((back[k] for k in range(j) if k in back), default=-1)
            out.append((before + 0.5 + j / 1000, {**s, "line": str(501 + j)}, {"agreed": False, "batch": s["batch"], "expiry": s["expiry"], "note": "Only the second reader has this row. Look for it in the table below. If it is not on the bill, press the third button."}))
    return [(r, item) for _, r, item in sorted(out, key=lambda t: t[0])]


def work(split: str, done: set) -> tuple[list[dict], list[dict], str]:
    """(every row of the drafts, the rows still to be checked, a fingerprint of both drafts)."""
    f1, f2 = (data.DATA / d / f"{split}.csv" for d in ("labels/draft", "labels/draft2"))
    if not f1.exists():
        sys.exit(f"there are no drafts for {split} yet. Look: python tools/autopilot.py --status")
    first = list(csv.DictReader(open(f1, encoding="utf-8")))
    second = list(csv.DictReader(open(f2, encoding="utf-8"))) if f2.exists() else []
    draft, todo = [], []
    for bill in dict.fromkeys([r["bill_id"] for r in first + second]):
        for r, item in merged([x for x in first if x["bill_id"] == bill], [x for x in second if x["bill_id"] == bill]):
            draft.append(r)
            if (bill, r["line"]) not in done:
                todo.append({"n": len(draft) - 1, "bill_id": bill, "line": r["line"], "product": r["product"], **item})
    return draft, todo, hashlib.sha256(json.dumps([first, second]).encode()).hexdigest()[:12]


def phone(split: str, out: Path, again: int = 1, which: str = "") -> None:
    """One file with every question and picture. Which rows were planted is not in it: --answers draws the same screens again and knows."""
    draft, todo, mark = work(split, set())
    q, images = rounds(todo, again, which), {r["doc_id"]: data.DATA / "bills" / r["image"] for r in data.rows("bills", split)}
    pics, bill, img, words, lines, head = {}, None, None, [], [], None
    asked = {r["n"] for g in [*q.groups, q.ones] for r in g}
    for t in sorted((t for t in todo if t["n"] in asked), key=lambda t: t["n"]):
        if t["bill_id"] != bill:
            bill = t["bill_id"]
            img, _ = page.straighten(Image.open(images[bill]).convert("RGB"))
            words = witness.words(img)
            lines, head = witness.table(words)
        k = int(t["line"]) - 1
        band = lines[k].band if k < len(lines) and lines[k].band else (int(head[1]) if head else 0, img.height)
        pad = max(6, (band[1] - band[0]) // 2)
        parts = ([img.crop((0, int(head[0]) - 4, img.width, int(head[1]) + 4))] if head else []) + [img.crop((0, max(0, band[0] - pad), img.width, min(img.height, band[1] + pad)))]
        pic = Image.new("RGB", (img.width, sum(p.height for p in parts) + 6 * (len(parts) - 1)), "#0b6b4f")
        y = 0
        for p in parts:
            pic.paste(p, (0, y))
            y += p.height + 6
        buf = io.BytesIO()
        pic.save(buf, "JPEG", quality=85)
        at = [w.cx for w in words if head and head[0] - 2 <= w.cy <= head[1] + 2 and "batch" in witness._kinds(w.text)]
        at = at or [w.cx for w in words if t["batch"] and codes.batch(w.text) == codes.batch(t["batch"])]
        pics[t["n"]] = [base64.b64encode(buf.getvalue()).decode(), round(at[0] / img.width, 3) if at else 0.5, img.width]
    keep = lambda r: {k: r[k] for k in ("n", "bill_id", "line", "product", "batch", "expiry", "note")}                              # noqa: E731
    body = {"split": split, "mark": mark, "round": again, "which": which, "groups": [[keep(r) for r in g] for g in q.groups], "ones": [keep(r) for r in q.ones], "pics": pics}
    text = (ROOT / "scripts/label_phone.html").read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(body).replace("</", "<\\/"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"{out}: {len(asked)} rows, {len(q.groups)} screens of up to {max(map(len, q.groups), default=0)}, then {len(q.ones)} one by one, {out.stat().st_size / 1e6:.1f} MB")


def contradicts(row: dict, a: dict, others: list[dict]) -> bool:
    """The answer repeats the number of another line of the bill with another expiry. One batch has one expiry, so one of the two was read from the wrong row."""
    b, e = codes.batch(a["batch"]), codes.expiry(a["expiry"])
    return bool(b) and any(codes.batch(o["batch"]) == b and codes.expiry(o["expiry"]) not in (None, e) for o in others if o["bill_id"] == row["bill_id"] and o["line"] != row["line"])


def take(split: str, text: str, checked: Path, by: str = "person") -> None:
    """What the person sent back. The text holds every answer so far, so a later one replaces an earlier one."""
    draft, todo, mark = work(split, set())
    got = json.loads(text[text.index("{"):text.rindex("}") + 1])
    if got["split"] != split or got["mark"] != mark:
        sys.exit("these answers belong to another file: the split or the drafts differ. Nothing was saved")
    if checked.exists() and any("phone page" not in r["source"] for r in csv.DictReader(open(checked, encoding="utf-8"))):
        sys.exit(f"{checked} already holds answers given on the page of this machine. Nothing was saved")
    again = int(got.get("round") or 1)
    q, rows, planted, open_ = rounds(todo, again, got.get("which") or ""), [], [], 0
    single = lambda x: {"batch": x[0].strip(), "expiry": x[1].strip(), "legible": x[2], "seconds": x[3]}                              # noqa: E731
    for g, group in enumerate(q.groups):
        a = got["groups"].get(str(g))
        if a is None:
            open_ += sum(not r.get("planted") for r in group)
            continue
        for k, r in enumerate(group):
            if r.get("planted"):
                planted.append(k in a[0])
            elif k not in a[0]:
                rows.append((r, {"batch": r["batch"], "expiry": r["expiry"], "legible": "yes", "seconds": round(a[1] / len(group), 1)}))
            elif (x := got["ones"].get(f"g{g}.{k}")):
                rows.append((r, single(x)))
            else:
                open_ += 1
    for i, r in enumerate(q.ones):
        x = got["ones"].get(f"o{i}")
        if x:
            rows.append((r, single(x)))
        else:
            open_ += 1
    if planted and sum(planted) < 0.5 * len(planted):
        single_rows = {r["n"] for r in q.ones}                          # typed one by one: they stay. The others were let through together with the mistakes
        thrown = sum(r["n"] not in single_rows for r, _ in rows)
        rows, open_ = [(r, a) for r, a in rows if r["n"] in single_rows], open_ + thrown
        print(f"{sum(planted)} of {len(planted)} planted mistakes were noticed: the {thrown} rows on which both drafts agree do NOT count as checked. Ask them again: --phone FILE --round {again + 1}")
    checked.parent.mkdir(parents=True, exist_ok=True)
    before, saw = [], [x for x in planted_before(split) if x["round"] != again]
    if checked.exists():                                                # an earlier round: its answers stay for the rows that were not asked again
        new = {(draft[r["n"]]["bill_id"], draft[r["n"]]["line"]) for r, _ in rows}
        old = list(csv.DictReader(open(checked, encoding="utf-8")))
        before = [r for r in old if (r["bill_id"], r["line"]) not in new]
        kind = {(r["bill_id"], r["line"]): r["legible"] for r in old}
        for r, a in rows:                                               # two people disagree whether there is a line, and the new number belongs to another line: the row is there, its number counts as not readable
            if kind.get((r["bill_id"], r["line"])) == "drop" and a["legible"] == "yes" and contradicts(r, a, before):
                a.update(batch="", expiry="", legible="no")
                print(f"{r['bill_id']} line {r['line']}: the answers contradict each other. The row counts as printed, its number as not readable")
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(checked, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(before)
        w.writerows({**draft[r["n"]], **a, "source": f"{by}, phone page", "checked_at": now} for r, a in rows)
    checked.with_suffix(".planted.jsonl").write_text("".join(json.dumps(x) + "\n" for x in [*saw, *({"noticed": x, "round": again} for x in planted)]), encoding="utf-8")
    print(f"{len(rows)} rows saved, {len(before)} kept from an earlier round, {open_} still open, {sum(planted)} of {len(planted)} planted mistakes noticed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("split")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--phone", type=Path, metavar="FILE", help="write one file for a phone")
    ap.add_argument("--round", type=int, default=1, help="with --phone: 2 or more asks the rows again on which both drafts agree, one on each screen")
    ap.add_argument("--which", default="", metavar="BILL:LINE,...", help="with --round: single rows to ask again as well")
    ap.add_argument("--answers", type=Path, metavar="FILE", help="what the person sent back from that file")
    ap.add_argument("--by", default="person", help="with --answers: who answered, for example 'second person'")
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    a = ap.parse_args()
    if a.sheets:
        return sheets(a.split)
    checked = data.DATA / "labels/checked" / f"{a.split}.csv"
    if a.phone:
        return phone(a.split, a.phone, a.round, a.which)
    if a.answers:
        return take(a.split, a.answers.read_text(encoding="utf-8"), checked, a.by)
    manifest = data.rows("bills")
    if a.apply:
        src = checked if checked.exists() else data.DATA / "labels/draft2" / f"{a.split}.csv"
        got, saw, rest = data.labels(src), noticed(a.split), []
        if src == checked:                                              # rows that nobody has checked: where both drafts agree their text is used, and every report says so
            answered = list(csv.DictReader(open(checked, encoding="utf-8")))
            draft, todo, _ = work(a.split, {(r["bill_id"], r["line"]) for r in answered})
            rest = [{**draft[t["n"]], "batch": t["batch"], "expiry": t["expiry"], "legible": "yes"} for t in todo if t["agreed"]]
            if rest:
                with tempfile.TemporaryDirectory() as d:
                    with open(Path(d) / "all.csv", "w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, COLS, extrasaction="ignore")
                        w.writeheader()
                        w.writerows([*answered, *rest])
                    got = data.labels(Path(d) / "all.csv")
        how = (f"{len(answered)} rows checked by a person, {len(rest)} rows on which two drafts agree NOT checked by a person" if rest else "checked by a person") + (f", who noticed {sum(saw)} of {len(saw)} mistakes planted as a test" + thrown_away(a.split) if saw else "")
        for r in manifest:
            if r["split"] == a.split:
                r["truth"]["lines"] = got.get(r["doc_id"], [])
                r["truth"]["labels"] = how if src == checked else "drafted by two readers, NOT checked by a person"
                r["truth"]["checked"] = ["batch", "expiry"]                                         # name, quantity and amount stay OCR drafts: they score nobody
                for ln, brand in zip(r["truth"]["lines"], bench.names_for(r["truth"], r["truth"]["lines"])):
                    ln["product"] = brand or ln["product"]                                          # only used to find the line that a reader means
        for r in manifest:                                             # the public labels name every product on the bill: a second count of the rows
            lost = bench.not_read(r["truth"], [x["product"] for x in r["truth"]["lines"]]) if r["split"] == a.split and r["truth"]["lines"] else []
            if lost:
                print(f"look again: {r['doc_id']} has no labelled row for {', '.join(x['brand'] for x in lost)}")
        data.write("bills", manifest)
        print(f"{a.split}: {sum(map(len, got.values()))} lines from {src.parent.name} put in the manifest" + (f", {how}" if src == checked else ""))
        if a.split in ("dev", "holdout"):
            print("When dev and holdout are both in: python tools/autopilot.py --again first-numbers gate-numbers   (replies that are recorded are not asked again)")
        return
    done = {(r["bill_id"], r["line"]) for r in csv.DictReader(open(checked, encoding="utf-8"))} if checked.exists() else set()
    draft, todo, _ = work(a.split, done)
    images = {r["doc_id"]: data.DATA / "bills" / r["image"] for r in manifest}
    cache: dict = {}
    reading, writing = threading.Lock(), threading.Lock()

    def row_png(n: int) -> bytes:
        r = draft[n]
        with reading:                                                  # five pictures of one screen ask for the same bill at the same time
            if r["bill_id"] not in cache:
                img, _ = page.straighten(Image.open(images[r["bill_id"]]).convert("RGB"))
                cache[r["bill_id"]] = (img, *witness.read(img))
        img, lines, head = cache[r["bill_id"]]
        k = int(r["line"]) - 1
        band = lines[k].band if k < len(lines) else (int(head[1]) if head else 0, img.height)
        pad = max(6, (band[1] - band[0]) // 2)
        parts = ([img.crop((0, int(head[0]) - 4, img.width, int(head[1]) + 4))] if head else []) + [img.crop((0, max(0, band[0] - pad), img.width, min(img.height, band[1] + pad)))]
        out = Image.new("RGB", (img.width, sum(p.height for p in parts) + 6), "white")
        y = 0
        for p in parts:
            out.paste(p, (0, y))
            y += p.height + 6
        buf = io.BytesIO()
        out.resize((out.width * 2, out.height * 2), Image.LANCZOS).save(buf, "PNG")
        return buf.getvalue()

    q = Queue(todo)

    class H(BaseHTTPRequestHandler):
        def _send(self, body: bytes, kind: str):
            try:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:                                                # the page was loaded again or closed
                pass

        def do_GET(self):
            if self.path == "/next":
                x = q.next()
                if x["kind"] == "end":
                    saw = noticed(a.split)
                    x["text"] = (f"You noticed {sum(saw)} of {len(saw)} mistakes that were planted as a test. All real rows are saved." if saw else "All rows are saved.") + " You can close this page."
                    threading.Timer(3, site.shutdown).start()                      # the command in the terminal ends by itself
                self._send(json.dumps(x).encode(), "application/json")
            elif self.path.startswith("/row?i="):
                self._send(row_png(int(self.path.split("=")[1])), "image/png")
            else:
                self._send(PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            keep, planted = q.answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            checked.parent.mkdir(parents=True, exist_ok=True)
            with writing:                                                         # answers are added at the end; the newest one for a row counts
                new = not checked.exists()
                with open(checked, "a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, COLS, extrasaction="ignore")
                    if new:
                        w.writeheader()
                    for r, got in keep:
                        w.writerow({**draft[r["n"]], **got, "source": "person", "checked_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
                if planted:
                    with open(checked.with_suffix(".planted.jsonl"), "a", encoding="utf-8") as f:
                        f.writelines(json.dumps({"noticed": x}) + "\n" for x in planted)
            self._send(b"{}", "application/json")

        def log_message(self, *_):
            pass
    n = sum(t["agreed"] for t in todo)
    print(f"{len(todo)} lines to check: {n} in groups of {GROUP}, {len(todo) - n} one by one. Open http://127.0.0.1:{a.port}   (Ctrl+C when finished; answers are saved at once)")
    site = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    if a.open:
        webbrowser.open(f"http://127.0.0.1:{a.port}")
    try:
        site.serve_forever()
        print("Finished. Thank you.")
    except KeyboardInterrupt:
        print("Stopped. What you answered is saved. Start it again to go on.")


if __name__ == "__main__":
    main()
