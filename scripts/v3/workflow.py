#!/usr/bin/env python3
"""How long does a person need, and what does a person miss: searching every batch by hand, or checking what V3 shows? docs/v3/WORKFLOW_PROTOCOL.md

  .venv/bin/python scripts/v3/workflow.py practice        reviewer-package/check-practice.html, 4 bills of the development set
  .venv/bin/python scripts/v3/workflow.py freeze | check
  .venv/bin/python scripts/v3/workflow.py build           reviewer-package/check-bills-1.html and -2.html, after the V3 confirmation was scored
  .venv/bin/python scripts/v3/workflow.py add F.json      takes in the answers of a person, results/v3/workflow/<person>-<time>.json
  .venv/bin/python scripts/v3/workflow.py score           once, results/v3/workflow.json

40 invented bills of the 220 reserved ones, in 20 pairs of nearly the same number of lines and with the same task. Of a pair, one bill is done by hand and one with the tool. Person 2 has them the other way round.
The file for a person holds no solution. What was put on the list follows from the seed and is worked out again when the answers are scored.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

LOCK, OUT, HERE = ROOT / "docs/v3/WORKFLOW_LOCKS.json", ROOT / "results/v3/workflow.json", ROOT / "results/v3/workflow"
FILES = ["docs/v3/WORKFLOW_PROTOCOL.md", "docs/v3/V3_LOCKS.json", "scripts/v3/workflow.py"]
WORD, PAIRS = "aushank workflow, 27 December 2026|", ["listed"] * 10 + ["neighbour"] * 4 + ["none"] * 6


def sha(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def committed(n: str) -> bool:
    return not subprocess.run(["git", "diff", "--quiet", "HEAD", "--", n], cwd=ROOT).returncode and not subprocess.run(["git", "ls-files", "--error-unmatch", n], cwd=ROOT, capture_output=True).returncode


def must_fit() -> None:
    import v3_lock
    v3_lock.must_fit()
    if not LOCK.exists() or not committed("docs/v3/WORKFLOW_LOCKS.json"):
        sys.exit("REFUSED: the freeze is not committed")
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    if bad := [f for f in FILES if want.get(f) != sha(f)]:
        sys.exit("REFUSED: changed since the freeze: " + ", ".join(bad))


def plan(bills: list[tuple[str, dict]], kinds: list[str]) -> list[dict]:
    """``bills``: (name, truth) in a fixed order. Pairs, what goes on the list for each bill, and who does what."""
    from aushank import codes, mock
    r = random.Random(int(hashlib.sha256((WORD + "plan").encode()).hexdigest()[:12], 16))
    fit = [(n, t) for n, t in bills if 3 <= len(t["lines"]) <= 12 and all(codes.batch(x.get("batch")) for x in t["lines"])][:2 * len(kinds)]
    if len(fit) < 2 * len(kinds):
        sys.exit("not enough bills")
    fit.sort(key=lambda x: (len(x[1]["lines"]), hashlib.sha256((WORD + x[0]).encode()).hexdigest()))
    pairs = [fit[i:i + 2] for i in range(0, len(fit), 2)]
    kinds = list(kinds)
    r.shuffle(kinds)
    out = []
    for p, (two, kind) in enumerate(zip(pairs, kinds)):
        r.shuffle(two)
        for side, (n, t) in enumerate(two):
            here = {codes.batch(x["batch"]) for x in t["lines"]}
            i = r.randrange(len(t["lines"]))
            x = t["lines"][i]
            entry = None if kind == "none" else [x["batch"] if kind == "listed" else mock.look_alike(codes.batch(x["batch"]), r, here), codes.expiry(x.get("expiry")) or ""]
            out.append({"bill": n, "pair": p, "side": side, "kind": kind, "line": i if kind == "listed" else None, "entry": entry, "lines": len(t["lines"])})
    order = list(range(len(pairs)))
    r.shuffle(order)
    for x in out:
        x["turn"] = order.index(x["pair"])
    return out


def sequence(rows: list[dict], person: int) -> list[tuple[dict, str]]:
    """Pair after pair; hand and tool change places from pair to pair (hand first, tool first, tool first, hand first ...)."""
    out = []
    for turn in range(max(x["turn"] for x in rows) + 1):
        two = sorted((x for x in rows if x["turn"] == turn), key=lambda x: x["side"])
        way = {x["side"]: "hand" if (x["side"] == 0) == (person == 1) else "tool" for x in two}
        first = "hand" if turn % 4 in (0, 3) else "tool"
        out += sorted(((x, way[x["side"]]) for x in two), key=lambda z: z[1] != first)
    return out


def jpeg(img) -> str:
    img = img.convert("RGB")
    img.thumbnail((1700, 2600))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


SAYS = {"STOP": "STOP SALE", "LOOK": "CHECK BY EYE", "CANNOT": "CANNOT READ", "CLEAR": "no match in the lists held"}


def shown(got, matcher) -> dict:
    """What the tool puts before a person: the lines with their verdicts, and the places on the picture."""
    from PIL import ImageDraw
    from v3 import pipeline
    a = pipeline.answer(got, matcher)
    img = got.page.img.convert("RGB").copy()
    d = ImageDraw.Draw(img)
    lines = []
    for x, v in a.lines:
        lines.append([x.best("product") or "", x.best("batch") or "", x.best("expiry") or "", SAYS[v.state], v.reasons[-1] if v.state != "CLEAR" else "", [f"{e.batch} {e.expiry}".strip() for c in v.listed[:2] for i in matcher.reg.index.get(c, [])[:1] for e in [matcher.reg.rows[i]]]])
        if v.state != "CLEAR" and x.band:
            d.rectangle((4, int(x.band[0]) - 4, img.width - 4, int(x.band[1]) + 4), outline=(214, 90, 0), width=4)
    for p in a.account.places:
        d.rectangle(tuple(int(z) for z in p.box), outline=(0, 90, 214), width=5)
    order = {"STOP SALE": 0, "CHECK BY EYE": 1, "CANNOT READ": 1}
    return {"pic": jpeg(img), "lines": sorted(lines, key=lambda z: order.get(z[3], 2)), "places": [p.ask for p in a.account.places]}


HTML = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Check the bills</title><style>body{font:16px/1.45 system-ui,sans-serif;margin:0;background:#f4f1e8;color:#14231d}main{max-width:1500px;margin:0 auto;padding:10px}
.pic{overflow:auto;background:#fff;border:1px solid #cbc6b8;border-radius:8px;height:52vh}.pic img{display:block;width:100%}button{font:inherit;padding:9px 14px;margin:3px;border:1px solid #0c5a43;border-radius:8px;background:#fff;color:#0c5a43}
.big{background:#0c5a43;color:#fff}input{font:18px ui-monospace,monospace;padding:7px;width:16em}table{border-collapse:collapse;background:#fff}td,th{padding:4px 10px;border-bottom:1px solid #ddd;text-align:left}.s0 td{background:#f6c9c4}.s1 td{background:#fde6c8}
.how{font-weight:700;padding:4px 10px;border-radius:6px}.hand{background:#dfe7f5}.tool{background:#d6efe2}#r{font:15px ui-monospace,monospace;min-height:3em}textarea{width:100%;height:150px}</style><main>
<div id="start"><h2>Is one of these medicines on the failed list? __N__ invented bills</h2><p>__ABOUT__</p><ol>
<li>For each bill, answer one question: <b>is a line of this bill on the list of failed batches, and which one?</b> At most one line is. Often none is. The batch number must be the same in every character.</li>
<li><b>BY HAND</b>: type the batch number of each line into the search box. It finds every entry that holds what you typed, also with a part of the number.</li>
<li><b>WITH THE TOOL</b>: the tool has read the bill and shows its lines. Red and orange lines are the ones it is not sure about or found on the list. Orange frames on the picture show where they stand, blue frames a place where a line may be missing. Check those against the picture. You may use the search box here too. The tool can be wrong.</li>
<li>Work at a normal, careful pace, as if the shop depended on it. The clock runs while a bill is on the screen. Take breaks only when the page says "Next bill".</li></ol>
<p><b>Alone, without help from another program or person.</b></p><button class="big" onclick="ready()">Start</button></div>
<div id="wait" hidden><h2 id="w"></h2><button class="big" onclick="show()">Next bill</button> <button onclick="end()">Copy what I have</button></div>
<div id="work" hidden><p><span id="how" class="how"></span> <span id="where"></span> <button onclick="zoom(1.3)">Larger</button><button onclick="zoom(0.77)">Smaller</button></p><div class="pic"><img id="pic"></div><div id="tool"></div>
<p>Search the list: <input id="q" autocomplete="off" spellcheck="false"></p><div id="r"></div><p><b>On the list is:</b> <span id="a"></span></p></div>
<div id="end" hidden><h2 id="done"></h2><p>Copy the text and paste it into the chat with Claude.</p><p><button class="big" onclick="$('out').select();navigator.clipboard&&navigator.clipboard.writeText($('out').value)">Copy</button> <button onclick="ready()">Go on</button></p><textarea id="out" readonly></textarea></div></main>
<script>const D=__DATA__,L=__LIST__,K='aushank-check-'+D.id;const $=x=>document.getElementById(x);let S=JSON.parse(localStorage.getItem(K)||'[]'),t=0,z=100,n=0,away=0;const flat=s=>s.toUpperCase().replace(/[^A-Z0-9]/g,''),esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
L.forEach(e=>e.push(flat(e[0])));function only(id){for(const k of['start','wait','work','end'])$(k).hidden=k!==id}
function ready(){if(S.length>=D.bills.length){end();return}$('w').textContent='Bill '+(S.length+1)+' of '+D.bills.length+': '+(D.bills[S.length].way==='hand'?'BY HAND':'WITH THE TOOL');only('wait')}
function zoom(k){z=Math.min(400,Math.max(60,z*k));$('pic').style.width=z+'%'}
function show(){const b=D.bills[S.length];only('work');z=100;$('pic').style.width='100%';$('pic').src=b.pic;document.querySelector('.pic').scrollTop=0;$('how').textContent=b.way==='hand'?'BY HAND':'WITH THE TOOL';$('how').className='how '+b.way;$('where').textContent='Bill '+(S.length+1)+' of '+D.bills.length;$('q').value='';$('r').textContent='';n=0;away=0;
$('tool').innerHTML=b.way==='hand'?'':(b.places.length?'<p><b>Blue frames:</b> '+b.places.map(esc).join(' ')+'</p>':'')+'<table><tr><th>Batch read</th><th>Expiry</th><th>Product</th><th>The tool says</th><th>Entry of the list</th></tr>'+b.lines.map(x=>'<tr class="s'+(x[3]==='STOP SALE'?0:x[3][0]==='C'?1:2)+'"><td><b>'+esc(x[1])+'</b></td><td>'+esc(x[2])+'</td><td>'+esc(x[0])+'</td><td>'+esc(x[3])+(x[4]?'<br><small>'+esc(x[4])+'</small>':'')+'</td><td>'+x[5].map(esc).join('<br>')+'</td></tr>').join('')+'</table>';
const a=$('a');a.innerHTML='';const add=(txt,v)=>{const e=document.createElement('button');e.textContent=txt;e.onclick=()=>answer(v);a.append(e)};add('No line','none');for(let i=1;i<=b.n;i++)add('Line '+i,i);add('I cannot tell','cannot');t=performance.now();if(b.way==='hand')$('q').focus()}
$('q').oninput=()=>{const q=flat($('q').value);n++;if(q.length<3){$('r').textContent=q?'Type at least three characters':'';return}const h=L.filter(e=>e[3].includes(q));$('r').innerHTML=h.length?h.slice(0,12).map(e=>esc(e[0])+' &nbsp; '+esc(e[1])+' &nbsp; '+esc(e[2])).join('<br>')+(h.length>12?'<br>and '+(h.length-12)+' more':''):'Nothing on the list holds this.'};
document.addEventListener('visibilitychange',()=>{if(document.hidden&&!$('work').hidden)away++});
function answer(v){const b=D.bills[S.length];S.push({bill:b.id,way:b.way,answer:v,seconds:Math.round((performance.now()-t)/100)/10,keys:n,left_the_page:away});try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}ready()}
function end(){only('end');$('done').textContent=S.length+' of '+D.bills.length+' bills done.'+(S.length===D.bills.length?' Thank you!':'');$('out').value=JSON.stringify({what:'aushank workflow',id:D.id,answers:S})}</script></html>"""


def page(name: str, ident: str, seq: list[tuple[dict, str]], docs: dict, tape: Path, dataset: str, about: str) -> None:
    import v3_score as s
    from aushank.backends import Replay
    from aushank.match import Matcher
    from aushank.reader import Doc
    from aushank.registry import Failed
    from v3 import pipeline
    reg, ch, pol = s.setting()
    entries = [x["entry"] for x, _ in seq if x["entry"]]
    full = reg.with_extra([Failed("", b, "", e, list="this test") for b, e in entries])       # one list for all bills, as in a shop
    m, bills = Matcher(full, ch, pol), []
    for x, way in seq:
        got = pipeline.read(Replay(None, tape, "replay"), Doc(x["bill"], docs[x["bill"]], dataset))
        b = {"id": x["bill"], "way": way, "n": x["lines"]}
        bills.append({**b, **shown(got, m)} if way == "tool" else {**b, "pic": jpeg(got.page.img)})
    rows = sorted([[r.batch, r.expiry or "", ""] for r in full.rows if r.batch], key=lambda r: hashlib.sha256((WORD + r[0]).encode()).hexdigest())
    to = ROOT / "reviewer-package" / name
    to.parent.mkdir(exist_ok=True)
    to.write_text(HTML.replace("__N__", str(len(bills))).replace("__ABOUT__", about).replace("__DATA__", json.dumps({"id": ident, "bills": bills})).replace("__LIST__", json.dumps(rows)), encoding="utf-8")
    print(f"{name}: {len(bills)} bills, {len(rows)} entries on the list, {to.stat().st_size / 1e6:.1f} MB")


def reserved() -> tuple[list[tuple[str, dict]], dict]:
    import v3_score as s
    rows = [(d.doc_id, t, d.source) for d, t, *_ in s.pages("reserved")]
    rows.sort(key=lambda r: hashlib.sha256((WORD + r[0]).encode()).hexdigest())
    return [(n, t) for n, t, _ in rows], {n: p for n, _, p in rows}


def build(practice: bool) -> None:
    if practice:
        rows = [json.loads(x) for x in (ROOT / "v3data/challenge-development/manifest.jsonl").read_text(encoding="utf-8").splitlines()]
        rows = [r for r in rows if r["truth"]["family"] in ("clean", "free_row", "repeated", "hidden_fields")]
        p = plan([(r["doc_id"], r["truth"]) for r in rows], ["listed", "none"])
        page("check-practice.html", "practice", sequence(p, 1), {r["doc_id"]: ROOT / "v3data/challenge-development" / r["image"] for r in rows}, ROOT / "v3data/recordings/challenge-development.jsonl", "challenge-development",
             "Practice: 4 bills, about 4 minutes. The answers are thrown away.")
        return
    must_fit()
    if not (ROOT / "results/v3/confirm.json").exists():
        sys.exit("REFUSED: the V3 confirmation is scored first, so that no person sees these pages before")
    import v3_read
    bills, docs = reserved()
    p = plan(bills, PAIRS)
    for person in (1, 2):
        page(f"check-bills-{person}.html", f"person-{person}", sequence(p, person), docs, v3_read.tape_file("reserved"), "v3-reserved", "About 40 minutes. The page keeps your answers on this computer, so you can stop between two bills and go on later.")


def score() -> dict:
    """Times by pair, on the log scale; the pairs are the unit, and each person is a study of one."""
    import numpy as np
    bills, _ = reserved()
    p = {x["bill"]: x for x in plan(bills, PAIRS)}
    out = {"what": __doc__.splitlines()[0], "persons": {}}
    for person in ("person-1", "person-2"):
        got = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(HERE.glob(f"{person}-*.json"))]
        if not got:
            continue
        a = [{**x, **p[x["bill"]]} for x in got[-1]["answers"]]
        for x in a:
            right = x["line"] + 1 if x["kind"] == "listed" else "none"
            x["right"] = x["answer"] == right
        out["persons"][person] = {**result(a), "answers": a}
    return out


def result(a: list[dict]) -> dict:
    import numpy as np
    r = {}
    for way in ("hand", "tool"):
        x = [y for y in a if y["way"] == way]
        r[way] = {"bills": len(x), "lines": sum(y["lines"] for y in x), "seconds": round(sum(y["seconds"] for y in x), 1), "seconds_a_bill_median": round(float(np.median([y["seconds"] for y in x])), 1) if x else None,
                  "listed": sum(y["kind"] == "listed" for y in x), "listed_and_named": sum(y["kind"] == "listed" and y["right"] for y in x), "not_listed": sum(y["kind"] != "listed" for y in x),
                  "false_alarms": sum(y["kind"] != "listed" and y["answer"] not in ("none", "cannot") for y in x), "cannot_tell": sum(y["answer"] == "cannot" for y in x), "left_the_page": sum(y["left_the_page"] for y in x)}
    both = {}
    for y in a:
        both.setdefault(y["pair"], {})[y["way"]] = y["seconds"]
    d = np.array([np.log(max(1, x["tool"]) / max(1, x["hand"])) for x in both.values() if len(x) == 2])
    if len(d) >= 6:
        g = np.random.default_rng(1)
        flips = np.abs((g.choice([-1, 1], (20000, len(d))) * d).mean(1))
        boot = d[g.integers(0, len(d), (4000, len(d)))].mean(1)
        r["tool_against_hand"] = {"pairs": len(d), "time_ratio": round(float(np.exp(d.mean())), 3), "low": round(float(np.exp(np.quantile(boot, 0.025))), 3), "high": round(float(np.exp(np.quantile(boot, 0.975))), 3),
                                  "p": round(float((1 + (flips >= abs(d.mean()) - 1e-12).sum()) / 20001), 5), "pairs_faster_with_the_tool": int((d < 0).sum())}
    return r


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "practice":
        build(True)
    elif what == "build":
        build(False)
    elif what == "freeze":
        if LOCK.exists():
            sys.exit("frozen already")
        LOCK.write_text(json.dumps({"what": "freeze of the workflow test, before a person saw one of its bills", "files": {f: sha(f) for f in FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        must_fit()
        print("workflow freeze: everything fits")
    elif what == "add":
        d = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        if d.get("what") != "aushank workflow" or d.get("id") not in ("person-1", "person-2"):
            sys.exit("REFUSED: not an answer of this test")
        HERE.mkdir(parents=True, exist_ok=True)
        (HERE / f"{d['id']}-{int(time.time())}.json").write_text(json.dumps(d, indent=0), encoding="utf-8")
        print(d["id"], len(d["answers"]), "bills")
    elif what == "score":
        must_fit()
        if OUT.exists():
            sys.exit("REFUSED: scored already")
        r = score()
        OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
        print(json.dumps({k: {a: b for a, b in v.items() if a != "answers"} for k, v in r["persons"].items()}, indent=1))
    else:
        sys.exit(__doc__)
