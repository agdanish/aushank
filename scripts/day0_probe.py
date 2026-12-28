#!/usr/bin/env python3
"""First thing to run against the real model. Checks every assumption this kit makes about Patram 1.5.

  python scripts/day0_probe.py                                       the API for teams, or whatever server PATRAM_BASE_URL names
  python scripts/day0_probe.py --model-dir ~/Patram1.5-7B            on our own GPU machine: reads the image settings of the weights too

Prints PASS, FAIL or NOTE for each point and writes results/day0.json and state/server.json. A FAIL names what to change. Nothing
here is a result for the report: the pages are invented. About 70 requests; on the API for teams that is some 15 of 10,000 credits.
On a slow server, such as one without a GPU, it asks nine questions about two pages and leaves the queue out: that takes minutes, not hours.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image                                                              # noqa: E402

from aushank import codes, parse, prompts, tiles                                # noqa: E402
from aushank.backends import make                                               # noqa: E402
from aushank.channel import edit_distance                                       # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.schema import Params, Request                                      # noqa: E402
from aushank.synth import bills, damage                                         # noqa: E402

out: list[dict] = []
SLOW = 15.0                                                                  # seconds for one large picture and one word. With a GPU it is about one
SIX = [("ruled", "clean_scan"), ("dense", "worn_scan"), ("dotmatrix", "faded_scan"), ("open", "phone"), ("boxed", "carbon_phone"), ("reversed", "forwarded")]


def say(level: str, what: str, detail: str = "", change: str = "") -> None:
    out.append({"level": level, "what": what, "detail": detail, "change": change})
    print(f"{level:5s} {what}" + (f": {detail}" if detail else "") + (f"\n      CHANGE: {change}" if change else ""))


def pages() -> list[tuple]:
    """Six invented pages, the same every time: (bill, drawing, kind of damage)."""
    reg, made = Registry.load(ROOT / "data/registry/nsq_sample.csv"), []
    for k, (layout, recipe) in enumerate(SIX):
        x = bills.make(f"probe{k}", 777 + k, [r.batch for r in reg.rows], layout, taken=set(reg.codes))
        made.append((x, damage.apply(bills.draw(x, 2200), recipe, k), recipe))
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model-dir")
    ap.add_argument("--backend", default="openai")
    a = ap.parse_args()
    b = make(a.backend)

    # 0. who answers?
    if hasattr(b, "health"):
        try:
            names = b.health()
        except Exception as e:                                       # noqa: BLE001
            say("FAIL", "the server answers", b.safe(e)[:200], "address, key or network. Our own server: serve/README.md. The API for teams: PATRAM_BASE_URL has to end in /v1")
            return 1
        say("PASS" if b.model in names else "FAIL", "the model is served", b.identity, "" if b.model in names else f"set PATRAM_MODEL_NAME to one of {names[:8]}")
        if b.model not in names:
            return 1

    # 1. image limits, from the gated repository itself
    if a.model_dir:
        cfg = json.loads((Path(a.model_dir) / "preprocessor_config.json").read_text(encoding="utf-8"))
        flat = json.dumps(cfg)
        got = {k: cfg.get(k, (cfg.get("image_processor") or {}).get(k) if isinstance(cfg.get("image_processor"), dict) else None) for k in ("max_crops", "size", "patch_size", "overlap_margins", "pooling_size")}
        ok = got["max_crops"] in (tiles.MAX_TILES, None) and str(tiles.TILE) in flat
        say("PASS" if ok and got["max_crops"] else "FAIL", "tile settings", str(got), "" if ok else "edit the constants at the top of src/aushank/tiles.py")

        f = Path(a.model_dir) / "generation_config.json"
        g = {k: v for k, v in json.loads(f.read_text(encoding="utf-8")).items() if k in ("do_sample", "temperature", "top_k", "top_p", "repetition_penalty", "no_repeat_ngram_size")} if f.exists() else {}
        say("NOTE", "the model's own sampling defaults", f"{g or 'none'}. Our requests override temperature, top_p, top_k and repetition_penalty")

    shown, shapes = pages(), [r.batch for r in Registry.load(ROOT / "data/registry/nsq_sample.csv").rows]

    # 2. one plain request: it shows whether anything works, and how long one picture takes. Then everything else at once: nothing here waits for anything else
    white = lambda w, h: Request(Image.new("RGB", (w, h), "white"), "Reply with the word ok.", Params(8))                        # noqa: E731
    big = b.run([white(3000, 4000)])[0]
    if big.error:
        say("FAIL", "a plain request", big.error, "fix the server before anything else")
        return 1
    slow = big.seconds > SLOW
    if slow:
        shown = shown[:2]
        say("NOTE", "a slow server", f"{big.seconds:.0f} s for one picture and a word: two pages instead of six, and no queue")
    x, first, _ = shown[0]
    table = lambda q, n=2600: Request(q.image, prompts.table(), Params(n))                                                       # noqa: E731
    jobs = {("table", 0): table(first), ("totals", 0): Request(first.image, prompts.totals(), Params(400)),
            ("spell", 0): Request(first.image, prompts.spell(f"serial number 1, {x.lines[0]['product']}"), Params(60, top=8)), ("size", 0): white(370, 370)}
    for i, (_, q, _) in enumerate(shown):
        jobs["table", i], jobs["where", i] = table(q), Request(q.image, prompts.where(), Params(160))
    if not slow:
        blur = damage.apply(bills.draw(bills.make("probeblur", 991, shapes, "ruled", 5), 2200), "blurred", 3).image
        jobs.update({("size", 1): white(1240, 1754), ("size", 2): white(3000, 400), ("blur", 0): Request(blur.resize((blur.width // 4, blur.height // 4)), prompts.table(), Params(900)),
                     ("empty", 0): Request(Image.new("RGB", (1200, 1600), "white"), prompts.table(), Params(900))})
    for k, r in enumerate(jobs.values()):
        r.meta.update(rank=(k,), picture=id(r.image))                        # a server that does one thing at a time gets all questions about a picture in a row
    t0 = time.time()
    ans = dict(zip(jobs, b.run(list(jobs.values()))))
    took = time.time() - t0
    lost = [(k, c.error) for k, c in ans.items() if c.error and not c.final]
    if lost:
        say("FAIL", f"{len(lost)} of {len(ans)} requests got no answer", f"first: {lost[0]}", "run it again; if it stays, serve/README.md")
        return 1
    for k, c in ans.items():
        if c.error:
            say("FAIL", f"the server refuses a request ({k[0]})", c.error[:200], "read the message: a setting, or a limit of this server")
    sizes = {(370, 370): ans["size", 0], **({} if slow else {(1240, 1754): ans["size", 1], (3000, 400): ans["size", 2]}), (3000, 4000): big}
    use = [(*size, tiles.seen(*size).tiles, c.prompt_tokens) for size, c in sizes.items()]
    say("NOTE", "prompt tokens by picture size", "  ".join(f"{w}x{h}: {t} tiles, {n} tokens" for w, h, t, n in use))
    grows = use[-1][3] == max(u[3] for u in use) and min(u[3] for u in use) < use[-1][3]
    say("PASS" if grows else "NOTE", "token count grows with the tile count" if grows else "token count does NOT follow the tile count",
        "" if grows else "the server may resize pictures before the model sees them: enlarged strips would then be useless. Check the launcher's image settings")

    # 3. table prompt, probabilities, finish reason
    rs = [ans["table", i] for i in range(len(shown))]
    exact = near = total = 0
    for (x, d, recipe), c in zip(shown, rs):
        lines, notes = parse.lines(c, "f")
        want = [codes.batch(r["batch"]) for r in x.lines]
        got = [codes.batch(r.get("batch")) for r in lines]
        total += len(want)
        exact += sum(w == g for w, g in zip(want, got))
        near += sum(g is not None and edit_distance(w, g) <= 1 for w, g in zip(want, got))
        say("PASS" if len(lines) == len(want) else "NOTE", f"{x.layout} / {recipe}", f"{len(lines)} of {len(want)} lines, {sum(w == g for w, g in zip(want, got))} batch numbers exact, {c.output_tokens} tokens out {notes or ''}")
    say("NOTE", f"batch numbers on {len(shown)} invented pages", f"{exact} of {total} exact, {near} within one character")
    c = rs[0]
    say("PASS" if c.tokens else "NOTE", "token probabilities", "" if c.tokens else "none returned", "" if c.tokens else "nothing in the code: doubt then comes from looks that disagree, and evaluate.py leaves the confidence baseline out. But our matching rule lives on these probabilities (results/public_readings.json): get our own server, route A, for tuning the matcher and for the final run")
    if c.tokens:
        say("PASS" if "".join(t.text for t in c.tokens) == c.text else "FAIL", "tokens join up to the reply text", "", "" if "".join(t.text for t in c.tokens) == c.text else "parse.lines cannot place probabilities: check special tokens in backends/openai_http.py")
        say("PASS" if any(t.top for t in c.tokens) else "NOTE", "alternatives are returned where Patram is in doubt")

    again = b.run([table(first)])[0]
    say("PASS" if again.text == c.text else "NOTE", "the same request gives the same reply", "" if again.text == c.text else "it does not: the second pass (evaluate.py --live --fresh) will show how much that matters")

    # 4. where is the table?
    good = 0
    for (x, d, recipe), c in zip(shown, [ans["where", i] for i in range(len(shown))]):
        w = parse.boxes(c)
        if w["rows"]:
            y0, y1 = d.boxes["body"][1] / d.image.height, d.boxes["body"][3] / d.image.height
            good += abs(w["rows"][1] - y0) < 0.04 and abs(w["rows"][3] - y1) < 0.06
        else:
            say("NOTE", f"no box for {x.layout}", c.text[:160])
    say("PASS" if good >= 0.6 * len(shown) else "FAIL", "table position", f"{good} of {len(shown)} within 4 to 6% of the page height",
        "" if good >= 0.6 * len(shown) else "the page falls back to three overlapping strips; or take the position from the OCR witness (witness.table returns it)")

    # 5. totals, spelling, refusal
    x, d, _ = shown[0]
    c = ans["totals", 0]
    n, amounts, rates, loose = parse.totals(c)
    say("PASS" if any(abs(v - x.amount_total) < 0.02 for v in amounts) else "FAIL", "printed totals are read", f"wanted {x.amount_total}, got {amounts[:8]}, per tax rate {rates[:5]}, without words beside them {loose[:5]}, item count {n}")
    r = x.lines[0]
    c = ans["spell", 0]
    cell = parse.spelled(c)
    say("PASS" if cell.value == codes.batch(r["batch"]) else "NOTE", "spelling a batch number", f"wanted {codes.batch(r['batch'])}, got {c.text!r}")
    say("PASS" if cell.char_doubt else "NOTE", "one probability per character", "" if cell.char_doubt else "tokens do not map to single characters: the matcher then uses whole-value doubt")
    if not slow:
        c, c2 = ans["blur", 0], ans["empty", 0]
        say("NOTE", "unreadable page", f"{len(parse.lines(c, 'f')[0])} lines returned. Text begins: {c.text[:140]!r}")
        say("PASS" if not parse.lines(c2, "f")[0] else "NOTE", "blank page returns no lines", c2.text[:140])

    # 6. speed
    if slow:
        each = statistics.mean(c.seconds for c in rs)
        rate = round(60 / each, 2)
        say("NOTE", "speed", f"{each:.0f} s for one page look, one after the other = {rate} pages a minute; {len(ans)} requests took {took / 60:.0f} minutes")
    else:
        k, t0 = 48, time.time()
        rs = b.run([table(shown[i % 6][1], 700) for i in range(k)])
        w = time.time() - t0
        rate = round(60 * k / w)
        say("NOTE", "speed", f"{k} page reads in {w:.0f} s = {rate} pages a minute at full queue; median reply {statistics.median(r.seconds for r in rs):.1f} s; the {len(ans)} requests before took {took:.0f} s")
    bad = sum(o["level"] == "FAIL" for o in out)
    fake = "SIMULATED" in b.identity                                         # a rehearsal must not leave anything that looks like a first contact
    f = ROOT / ("results/partial/day0_simulated.json" if fake else "results/day0.json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"model": b.identity, "checks": out}, indent=1), encoding="utf-8")
    facts = {"identity": b.identity, "probabilities": bool(ans["table", 0].tokens), "repeats_itself": again.text == ans["table", 0].text, "size_changes_token_count": grows, "pages_a_minute": rate, "slow": slow,
             "limits": getattr(b, "headers", {}), "credits_used": round(getattr(b, "spent", 0.0), 1), "fail": bad}
    facts["summary"] = (f"{b.identity}, {bad} FAIL, probabilities {'yes' if facts['probabilities'] else 'NO'}, same reply twice {'yes' if facts['repeats_itself'] else 'NO'}, "
                        f"{facts['pages_a_minute']} pages a minute, batch numbers on {len(shown)} invented pages {exact} of {total}")
    if (ROOT / "state").is_dir():
        g = ROOT / ("state/auto/server_simulated.json" if fake else "state/server.json")
        g.parent.mkdir(exist_ok=True)
        g.write_text(json.dumps(facts, indent=1), encoding="utf-8")
    print(f"\n{bad} FAIL. {facts['summary']}\nWritten to {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
