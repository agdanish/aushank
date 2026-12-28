#!/usr/bin/env python3
"""The labels of V2, typed by people from an empty page. No draft of OCR, Claude or Patram is shown, and the number of lines is asked first, so no line can come in twice as in V1.

  python scripts/rigour/v2_label_page.py pages              v2-type-1.html to v2-type-3.html, the bills in their fixed order (masked pictures inside: for the team, never published)
  python scripts/rigour/v2_label_page.py demo               the same page on tuning bills of V1, to try it before the freeze
  python scripts/rigour/v2_label_page.py add F.json ...     takes in what a person copied from the page: v2/labels/typed/<who>-<part>-<time>.json
  python scripts/rigour/v2_label_page.py compare            two typists: where they differ, v2-differ.html, one short page for a third look
  python scripts/rigour/v2_label_page.py final              v2/labels/final.json and its fingerprint. After that nothing changes any more
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/rigour")]

from PIL import Image                                                             # noqa: E402

from aushank import codes, data, parse                                            # noqa: E402

V2, PARTS = ROOT / "v2", 3
TYPED, FINAL = V2 / "labels/typed", V2 / "labels/final.json"
HTML = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Type the bills</title>
<style>body{font:16px/1.4 system-ui,sans-serif;margin:0;background:#f4f1e8;color:#14231d}main{max-width:1500px;margin:0 auto;padding:10px}.pic{overflow:auto;background:#fff;border:1px solid #cbc6b8;border-radius:8px;height:50vh}
.pic img{display:block;width:100%}button{font:inherit;padding:9px 14px;margin:3px;border:1px solid #0c5a43;border-radius:8px;background:#fff;color:#0c5a43}button.on,.big{background:#0c5a43;color:#fff}input{font:17px ui-monospace,monospace;padding:7px;border:1px solid #999;border-radius:6px}
input:focus{outline:3px solid #7fc7ae}.b{width:15em}.e,.a{width:7em}td{padding:3px 6px}textarea{width:100%;height:150px}.bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:6px 0}.bad{color:#a11;font-weight:600}</style>
<main><div id="start"><h2>Type what is printed on __N__ bills</h2><p>Part __PART__. About 25 seconds a line. It keeps your answers on this computer when you close the page, so you can stop and go on.</p>
<ol><li>First press <b>how many product lines</b> the table has. Count every printed product line once, also a free one with amount 0, and also one that somebody ticked or crossed out.</li>
<li>For each line, from top to bottom, type the <b>batch number</b> exactly as printed, the <b>expiry</b> (such as 08/24) and the <b>amount</b> at the right end of the line. Press Enter to go on.</li>
<li>Cannot read a batch number for certain? Press <b>?</b> beside it. Leave a field empty if nothing is printed there. Do not guess.</li></ol>
<p><b>Alone, without help from a program or another person, and without looking at our results.</b> Look at O and 0, I and 1, S and 5, B and 8 twice: zoom in with the button.</p>
<p>I am the <label><input type="radio" name="who" value="A"> first typist</label> <label><input type="radio" name="who" value="B"> second typist</label> &nbsp; <label><input type="checkbox" id="seen"> I have seen test results of this project</label></p>
<p><button class="big" onclick="begin()">Start</button> <span id="w" class="bad"></span></p></div>
<div id="work" hidden><div class="bar"><b id="where"></b><button onclick="zoom(1.35)">Larger</button><button onclick="zoom(0.74)">Smaller</button><button onclick="show(at-1)">Back</button><button onclick="show(first())">First open bill</button><button onclick="finish()">Copy what I have</button></div>
<div class="pic"><img id="pic" alt="masked bill"></div><div class="bar"><b>Product lines:</b><span id="n"></span><button id="none" onclick="other('unusable')">Not a bill with products</button><button id="priv" onclick="other('private')">I see a phone, tax or bank number</button></div><table id="t"></table>
<p><button class="big" onclick="next()">Next bill</button> <span id="m" class="bad"></span></p></div>
<div id="end" hidden><h2 id="done"></h2><p>Press the button and paste the text into the chat with Claude, or send the file.</p><p><button class="big" onclick="copy()">Copy my answers</button><button onclick="file()">Save as a file</button><button onclick="show(first())">Go on typing</button></p><textarea id="out" readonly></textarea></div></main>
<script>const P=__PAGES__,PART='__PART__',K='aushank-v2-type-'+PART;let S=JSON.parse(localStorage.getItem(K)||'{}'),at=0,t=Date.now(),z=100;const $=x=>document.getElementById(x);
if(S._who)document.querySelector('[value='+S._who+']').checked=true;$('seen').checked=!!S._seen;
function save(){try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}}
function first(){const i=P.findIndex(p=>!(S[p[0]]||{}).ok);return i<0?P.length:i}
function begin(){const w=document.querySelector('[name=who]:checked');if(!w){$('w').textContent='First or second typist?';return}S._who=w.value;S._seen=$('seen').checked;save();$('start').hidden=true;show(first())}
function zoom(k){z=Math.min(500,Math.max(60,z*k));$('pic').style.width=z+'%'}
function cur(){return S[P[at][0]]=S[P[at][0]]||{lines:null,sec:0}}
function show(i){i=Math.max(0,i);if(i>=P.length){finish();return}at=i;$('end').hidden=true;$('work').hidden=false;$('where').textContent='Bill '+(i+1)+' of '+P.length;$('pic').src=P[i][1];document.querySelector('.pic').scrollTop=0;t=Date.now();$('m').textContent='';draw()}
function draw(){const c=cur(),n=$('n');n.innerHTML='';for(let v=1;v<=30;v++){const b=document.createElement('button');b.textContent=v;if(c.lines&&c.lines.length===v)b.className='on';b.style.padding='6px 9px';b.onclick=()=>{const o=c.lines||[];c.lines=Array.from({length:v},(_,k)=>o[k]||{b:'',e:'',a:'',q:false});delete c.other;delete c.sure;$('m').textContent='';save();draw();const f=document.querySelector('#t input');if(f)f.focus()};n.append(b)}
for(const k of['none','priv'])$(k).className=c.other===(k==='none'?'unusable':'private')?'on':'';const T=$('t');T.innerHTML='';(c.lines||[]).forEach((r,k)=>{const tr=document.createElement('tr');tr.innerHTML='<td><b>'+(k+1)+'</b></td><td>batch <input class="b" autocomplete="off" spellcheck="false"> <button tabindex="-1">?</button></td><td>expiry <input class="e" autocomplete="off"></td><td>amount <input class="a" autocomplete="off"></td>';
const[x,y,w]=tr.querySelectorAll('input'),q=tr.querySelector('button');x.value=r.b;y.value=r.e;w.value=r.a;q.className=r.q?'on':'';const up=()=>{r.b=x.value;r.e=y.value;r.a=w.value;save()};for(const f of[x,y,w]){f.oninput=up;f.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();const all=[...document.querySelectorAll('#t input')],i=all.indexOf(f);if(i+1<all.length)all[i+1].focus();else next()}}}
q.title='I cannot read this batch number for certain';q.onclick=()=>{r.q=!r.q;q.className=r.q?'on':'';save()};T.append(tr)})}
function other(k){const c=cur();c.other=c.other===k?undefined:k;save();draw()}
function next(){const c=cur();if(!c.lines&&c.other!=='unusable'){$('m').textContent='Press the number of product lines first.';return}const e=(c.lines||[]).findIndex(r=>!r.b.trim()&&!r.q);if(e>=0&&!c.sure){$('m').textContent='Line '+(e+1)+' has no batch number. Press ? if you cannot read it, or Next again if none is printed.';c.sure=true;return}
c.sec+=Math.round((Date.now()-t)/1000);c.ok=true;delete c.sure;save();show(at+1)}
function pack(){return JSON.stringify({what:'V2 labels, typed',part:PART,who:S._who,seen_results:!!S._seen,bills:P.filter(p=>(S[p[0]]||{}).ok).map(p=>{const c=S[p[0]];return{id:p[0],other:c.other||null,sec:c.sec,lines:(c.lines||[]).map(r=>[r.b.trim(),r.e.trim(),r.a.trim(),r.q?1:0])}})})}
function finish(){$('work').hidden=true;$('end').hidden=false;const k=P.filter(p=>(S[p[0]]||{}).ok).length;$('done').textContent=k+' of '+P.length+' bills are typed'+(k===P.length?'. Thank you!':'.');$('out').value=pack()}
function copy(){$('out').select();try{navigator.clipboard.writeText($('out').value)}catch(e){document.execCommand('copy')}}
function file(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([pack()],{type:'application/json'}));a.download='v2-typed-'+PART+'-'+S._who+'.json';a.click()}</script></html>"""


def picture(f: Path) -> str:
    im = Image.open(f).convert("RGB")
    box = im.convert("L").point(lambda v: 255 if v < 225 else 0).getbbox()
    im = im.crop(box) if box else im
    im.thumbnail((1900, 2600))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=78)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def page(ids: list[tuple[str, Path]], part: str, out: Path) -> None:
    out.write_text(HTML.replace("__N__", str(len(ids))).replace("__PART__", part).replace("__PAGES__", json.dumps([[i, picture(f)] for i, f in ids])), encoding="utf-8")
    print(f"{out.name}: {len(ids)} bills, {out.stat().st_size / 1e6:.1f} MB")


def load(who: str) -> dict[str, dict]:
    """The newest answer of one typist for each bill."""
    out = {}
    for f in sorted(TYPED.glob(f"{who}-*.json"), key=lambda f: f.stem.rsplit("-", 1)[1]):
        out |= {b["id"]: b for b in json.loads(f.read_text(encoding="utf-8"))["bills"]}
    return out


def clean(line: list) -> tuple:
    b, e, a, q = line
    return ("" if q else codes.batch(b), codes.expiry(e) or "", parse.money(a), bool(q))


def same(x: list, y: list) -> bool:
    a, b = clean(x), clean(y)
    return a[0] == b[0] and a[1] == b[1] and a[3] == b[3]                    # the amount only helps to find the line again; a difference there is counted, not asked


def differ(a: dict, b: dict) -> str:
    if (a["other"] == "unusable") != (b["other"] == "unusable"):
        return "one says that this is no bill with products"
    if len(a["lines"]) != len(b["lines"]):
        return f"{len(a['lines'])} lines against {len(b['lines'])}"
    k = [i + 1 for i, (x, y) in enumerate(zip(a["lines"], b["lines"])) if not same(x, y)]
    return f"line {', '.join(map(str, k))}" if k else ""


def main() -> None:
    what, more = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if what == "demo":
        page([(r["doc_id"], ROOT / "data/bills" / r["image"]) for r in data.rows("bills", "dev")[:4]], "demo", ROOT / "v2-type-demo.html")
        return
    import v2_lock
    v2_lock.must_fit()
    if what == "pages":
        ids = [(r["doc_id"], V2 / "bills" / r["image"]) for r in sorted(data.rows("bills", root=V2), key=lambda r: r["doc_id"])]
        size = -(-len(ids) // PARTS)
        for k in range(PARTS):
            page(ids[k * size: (k + 1) * size], str(k + 1), ROOT / f"v2-type-{k + 1}.html")
    elif what == "add":
        TYPED.mkdir(parents=True, exist_ok=True)
        if FINAL.exists():
            sys.exit("REFUSED: the labels are final")
        have = {r["doc_id"] for r in data.rows("bills", root=V2)}
        for f in more:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
            if d.get("who") not in ("A", "B", "C") or not {b["id"] for b in d["bills"]} <= have:
                sys.exit(f"REFUSED: {f} does not fit")
            to = TYPED / f"{d['who']}-{d['part']}-{int(time.time())}.json"
            to.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
            print(f"{to.name}: {len(d['bills'])} bills, {sum(len(b['lines']) for b in d['bills'])} lines, not readable {sum(x[3] for b in d['bills'] for x in b['lines'])}, private data seen on {[b['id'] for b in d['bills'] if b['other'] == 'private']}, median {sorted(b['sec'] for b in d['bills'])[len(d['bills']) // 2]} s a bill")
    elif what == "compare":
        a, b = load("A"), load("B")
        both = sorted(set(a) & set(b))
        d = {i: w for i in both if (w := differ(a[i], b[i]))}
        lines = sum(len(a[i]["lines"]) for i in both)
        print(f"typed by the first {len(a)}, by the second {len(b)}, by both {len(both)} bills. They differ on {len(d)}: {d}. Lines on bills typed by both: {lines}")
        rows = {r["doc_id"]: r for r in data.rows("bills", root=V2)}
        if d:
            page([(i, V2 / "bills" / rows[i]["image"]) for i in d], "differ", ROOT / "v2-differ.html")
            print("A person types these bills once more, choosing 'second typist' has no effect: save it with who = C")
    elif what == "final":
        if FINAL.exists():
            sys.exit("REFUSED: the labels are final already")
        a, b, c = load("A"), load("B"), load("C")
        out, open_ = {}, []
        for i in sorted(set(a) | set(b)):
            if i in a and i in b:
                w = differ(a[i], b[i])
                if w and i not in c:
                    open_.append(i)
                    continue
                out[i] = {**(c[i] if w else a[i]), "by": "two, a third look decided" if w else "two"}
            else:
                out[i] = {**(a.get(i) or b[i]), "by": "one"}
        if open_:
            sys.exit(f"NOT FINAL: a third look is missing for {open_}")
        FINAL.write_text(json.dumps({"bills": out}, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        print(f"{len(out)} bills, {sum(len(x['lines']) for x in out.values())} lines. SHA-256 {hashlib.sha256(FINAL.read_bytes()).hexdigest()}. Commit and push it before scoring")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
