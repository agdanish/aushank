#!/usr/bin/env python3
"""Which documents this entry rests on, one by one: docs/eligibility.json. The decision for each group is written here by hand and explained in docs/ELIGIBILITY.md; names, counts and fingerprints come from the files.

  python tools/eligibility.py            writes docs/eligibility.json
  python tools/eligibility.py --check    says whether the file fits what is on this disk, and whether a held-back document is named in it

EVIDENCE    synthetic, or public, and without a tax, bank or medical record: headline figures may rest on it
FACTS       public facts without a page: used, with the source beside each
WITHHELD    not settled by the contest's rule on data: no figure offered as evidence, no document, name, line, label or reply in the public copy. Totals are disclosed in docs/V1_RESULTS.md and docs/V2_RESULTS.md
"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/eligibility.json"
RULE = ("Use synthetic or public documents, or documents you have clear permission to use. Never upload real Aadhaar, PAN, bank or medical records. Check every benchmark's licence; some allow only non-commercial or academic use. "
        "Never train on benchmark test data.")
OURS = {"source": "drawn by our own program (src/aushank/synth or v3/challenge.py) from a seed; firms and people are made up", "licence": "Apache 2.0, ours",
        "permission": "we are the authors; the program is in this repository and draws the same page again from the same seed",
        "personal_data": "none. Tax numbers follow the printed form with PAN serial 0000, which is never issued", "decision": "EVIDENCE"}
SETS = {
    "invented-confirmation-locked": {
        **OURS, "what": "120 invented bills, ten for each of twelve ways to fail", "processing": "drawn, fingerprinted and sealed; read once by Patram after the rules were frozen",
        "results": ["results/v3/confirm.json", "results/v3/confirm_as_shown.json", "results/v3/eligible.json"]},
    "invented-confirmation-reserved": {
        **OURS, "what": "220 invented bills in the everyday layouts, clean and damaged", "processing": "drawn before the first freeze, kept unread; read once by Patram after the rules were frozen",
        "results": ["results/v3/confirm.json", "results/v3/confirm_as_shown.json", "results/v3/eligible.json"]},
    "invented-test-2026-12-26": {
        **OURS, "what": "100 invented bills, the test pages of the first evaluation", "processing": "drawn before the freeze of 26 December, read once by Patram on an NVIDIA A30; looked at since",
        "results": ["results/summary.json: sets.synthetic, second", "results/v3/contribution_invented.json", "results/v3/quant_invented.json", "results/v3/workflow_ready.json"]},
    "invented-calibration": {
        **OURS, "what": "60 invented bills", "processing": "read by Patram before the freeze; every threshold of the evidence comes from them", "results": ["thresholds in results/summary.json and results/v3/decide_test.json"]},
    "invented-development": {
        **OURS, "what": "60 invented bills for building V3 and for rehearsals", "processing": "read and looked at while building; never a test", "results": ["results/v3/as_shown_development.json", "results/v3/eligible_rehearsal.json"]},
    "invented-damage": {
        **OURS, "what": "264 simulated bad pictures of 24 invented bills", "processing": "made worse by v3/camera.py; fingerprinted before reading", "results": ["results/v3/robust.json", "results/v3/robust_coverage.json"]},
    "cord-v2-test": {
        "what": "the 100 receipts of the official test part of CORD v2", "source": "https://huggingface.co/datasets/naver-clova-ix/cord-v2, revision 7f0115a4b758a71d6473b8d085751692da2fef98",
        "licence": "CC BY 4.0, on the dataset card and the authors' page", "permission": "the licence allows use and adaptation with credit: Park et al. 2019. A published research benchmark",
        "personal_data": "till receipts of shops and restaurants. Not a tax, bank or medical record. We did not search every picture for a customer's name",
        "processing": "read as published, nothing tuned on it; pictures and labels are not redistributed, scripts/fetch_receipts.py brings them", "decision": "EVIDENCE",
        "results": ["results/v3/cord_baseline.json", "results/summary.json: benchmarks.receipts"]},
    "government-list-pages": {
        "what": "16 test and 8 calibration pages of the government's own lists of failed batches", "source": "public PDFs of CDSCO, addresses in scripts/make_lists.py", "licence": "none found; public documents of the regulator",
        "permission": "public documents, which the rule allows; the pages are not redistributed", "personal_data": "none: medicines, batch numbers, firms", "processing": "drawn from the PDF, damaged by program", "decision": "EVIDENCE",
        "results": ["results/summary.json: sets.lists"]},
    "failed-batch-list": {
        "what": "3,005 failed batches still in date, and older ones", "source": "CDSCO and States, compiled by https://blacklisted.co.in/data; October and November 2026 from the printed tables, each row with its link",
        "licence": "CC BY 4.0 for the compilation; none found for the government tables", "permission": "facts that the regulator publishes so that they are used", "personal_data": "none", "processing": "frozen copy with fingerprint", "decision": "FACTS",
        "results": ["every result: it is the list that bills are compared with"]},
    "codes-read-for-other-teams": {
        "what": "short codes that Patram read in recordings of nine public repositories", "source": "data/public_readings/README.md", "licence": "MIT or Apache 2.0, data/public_readings/LICENSES.txt", "permission": "the licences",
        "personal_data": "tax, bank and vehicle numbers kept as edit steps only", "processing": "used to learn how the model slips, before the first freeze", "decision": "FACTS",
        "results": ["the curve from token probability to chance of error in our first app; no headline figure"]},
    "real-trade-bills-first-evaluation": {
        "what": "real wholesale bills to one chemist; also a public pharmacy benchmark", "source": "https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices", "licence": "CC BY 4.0 on the card",
        "permission": "NOT ESTABLISHED: nothing shows that the uploader could license bills of real firms", "personal_data": "the originals print GSTIN (which holds a PAN), bank and contact details; masked before any model read them",
        "processing": "downloaded, masked in memory, second privacy check on 27 December. 64 of them were used to tune the questions, the rules and the threshold that ships", "decision": "WITHHELD",
        "results": ["results/summary.json: sets.bills, benchmarks.pharmacy_invoices", "docs/V1_RESULTS.md"]},
    "real-trade-bills-second-evaluation": {
        "what": "real wholesale bills to one chemist", "source": "'Medical Bills Dataset', Kaggle, version 1", "licence": "CC BY 4.0 in the archive, MIT on the site", "permission": "NOT ESTABLISHED: as above",
        "personal_data": "as above; a written privacy check before any model or person read them", "processing": "masked, checked, typed by three members of the team, read once by Patram", "decision": "WITHHELD", "results": ["docs/V2_RESULTS.md"]},
}


def sha(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def rows(f: str) -> list[dict]:
    p = ROOT / f
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def documents() -> list[dict]:
    """Every document of the evidence. The locked pages are named only after their test has been scored."""
    sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]
    from aushank import data
    out = []
    invented = {r["doc_id"]: r for r in rows("data/synthetic/manifest.jsonl")}
    picked = {d.doc_id for d in data.picked("synthetic", "test", data.load("synthetic", "test", to="nobody"))}
    calib = {x["doc_id"] for x in rows("results/recordings/synthetic-calibration.jsonl")}
    scored = (ROOT / "results/v3/eligible.json").exists()
    read = {x["doc_id"] for x in rows("v3data/recordings/v3-reserved.jsonl")} if scored else set()
    mark = lambda f: {"sha256": sha(f)} if f.exists() else {}                       # noqa: E731
    for k, r in sorted(invented.items()):
        part = "invented-test-2026-12-26" if k in picked else "invented-calibration" if k in calib else "invented-confirmation-reserved" if r["split"] == "test" else None
        if part:
            out.append({"id": k, "set": part, **mark(ROOT / "data/synthetic" / r["image"]), **({"read_in_time": k in read} if scored and part.endswith("reserved") else {})})
    out += [{"id": r["doc_id"], "set": "invented-development", **mark(ROOT / "v3data/challenge-development" / r["image"])} for r in rows("v3data/challenge-development/manifest.jsonl")]
    if scored:
        out += [{"id": k, "set": "invented-confirmation-locked"} for k in sorted({x["doc_id"] for x in rows("v3data/recordings/v3-locked.jsonl")})]
    seals = ROOT / "v3data/robust/seals.json"
    if seals.exists():
        out += [{"id": r["doc_id"], "set": "invented-damage", "sha256": r["file"]} for r in json.loads(seals.read_text(encoding="utf-8"))["rows"]]
    out += [{"id": k, "set": "cord-v2-test"} for k in sorted({x["doc_id"] for x in rows("results/recordings/receipts-test.jsonl")})]
    return out + [{"id": r["doc_id"], "set": "government-list-pages", **mark(ROOT / "data/lists" / r["image"])} for r in rows("data/lists/manifest.jsonl")]


def held_back() -> dict:
    """Counts only. Which bills these are stands in no public file."""
    sys.path.insert(0, str(ROOT / "tools"))
    import public_filter
    c = public_filter.Policy(ROOT).counts()
    return {k: {x: c[k][x] for x in ("bills_with_a_masked_picture", "released", "held_back")} for k in ("V1", "V2")}


def main() -> int:
    if "--check" in sys.argv:
        r = json.loads(OUT.read_text(encoding="utf-8"))
        bad = [d["id"] for d in r["documents"] if r["datasets"][d["set"]]["decision"] == "WITHHELD"]
        at = {x["doc_id"]: ROOT / base / x["image"] for base in ("data/synthetic", "v3data/challenge-development") for x in rows(f"{base}/manifest.jsonl")}
        wrong = [d["id"] for d in r["documents"] if "sha256" in d and d["id"] in at and at[d["id"]].exists() and sha(at[d["id"]]) != d["sha256"]]
        print(f"{len(r['documents'])} documents, {len(bad)} of a withheld group, {len(wrong)} with another fingerprint")
        return bool(bad or wrong)
    docs = documents()
    n = Counter(d["set"] for d in docs)
    r = {"what": __doc__.splitlines()[0], "rule_of_the_contest": RULE,
         "rule_read": "https://bharatgen.hackerearth.com/, on 28 December 2026. The T & C tab of the event page gives no text without signing in: not read",
         "decisions": {k: v.strip() for k, v in (x.split(" ", 1) for x in __doc__.splitlines() if x.startswith(("EVIDENCE ", "FACTS ", "WITHHELD ")))},
         "datasets": {k: {**v, "documents_listed_below": n.get(k, 0)} for k, v in SETS.items()}, "withheld": held_back(), "documents": docs}
    OUT.write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(dict(n), r["withheld"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
