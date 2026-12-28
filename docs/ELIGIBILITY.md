# What this entry rests on, and what it does not

**In one line:** every figure offered as evidence comes from bills that we invented, from a licensed public benchmark, or from the government's own lists. Work on masked scans of real trade bills was also done. It is disclosed, and it is not offered as evidence.

The list of all documents, one by one, with fingerprints: [`eligibility.json`](eligibility.json), made by `tools/eligibility.py`.

## The rule, word for word

> Use synthetic or public documents, or documents you have clear permission to use. Never upload real Aadhaar, PAN, bank or medical records. Check every benchmark's licence; some allow only non-commercial or academic use. Never train on benchmark test data.

From [the organiser's page](https://bharatgen.hackerearth.com/), read on 28 December 2026. The same page names "shop bills" among the documents for Track 4. The "T & C" tab of the event page shows no text without signing in, and we have not read it.

## Five questions, asked for each group

| Group | Documents | 1. What is it? | 2. Where from, which licence? | 3. Permission shown? | 4. Real identifiers? | 5. What we did to it | Decision |
|---|---|---|---|---|---|---|---|
| Invented bills: confirmation | 340 | synthetic trade bill | our program, Apache 2.0 | yes, ours | none; tax numbers use a serial that is never issued | drawn, sealed, read once | **evidence** |
| Invented bills: first test, calibration, development, damage | 100, 60, 60, 264 pictures | synthetic trade bill | as above | yes, ours | none | as above; seen since | **evidence**, marked as seen |
| Indian GST Invoices, fixed sample | 28 | general trade invoices, synthetic, made by somebody else | author (Divya52), CC BY 4.0 | yes, by the licence | none real: firms and tax numbers are invented | read as published; not redistributed | supplementary |
| CORD v2, official test part | 100 | shop receipts, public research benchmark | authors, CC BY 4.0 | yes, by the licence | no tax, bank or medical records | read as published; not redistributed | **evidence** |
| Pages of the government's lists | 24 | public document of the regulator | CDSCO; no licence text found | public document | none | drawn from the PDF; not redistributed | **evidence**, small |
| Failed-batch list | 3,005 rows | public facts | CDSCO and States, compiled under CC BY 4.0 | published for use | none | frozen copy | facts used by the tool |
| Real trade bills, first evaluation, and the pharmacy benchmark made of them | 132 | invoice from a wholesaler to a chemist | public dataset, CC BY 4.0 on the card | **not shown** that the uploader could license them | **originals print GSTIN (it holds a PAN), bank and contact details**; masked before any model read them | masked, checked twice | **withheld** |
| Real trade bills, second evaluation | 174 | the same | public dataset, CC BY 4.0 in the archive | **not shown** | the same | masked, written privacy check | **withheld** |

## Why the real bills are withheld

- By their content they are trade invoices between two firms: not medical records, not bank statements, not identity cards. Rule 4 of our own check asks for that.
- But the originals carry tax and bank numbers. Masking takes them off our copy. It does not undo that the original held them, and it gives no licence.
- That a scan is public does not show that the firms on it agreed.
- The rule can be read either way. **Where we cannot show that a document is allowed, we do not use it as evidence.** Masking is no way round a rule.

So the public repository holds no real bill: no page, no name, no line, no label, no reply. Only totals over all of them are left: in `docs/V1_RESULTS.md`, `docs/V2_RESULTS.md`, `results/summary.json`, `results/report.md`, `results/risk_coverage.json`, `results/v3/why_structure_failed.json`, `product/guard_cost.json` and `docs/figures/tradeoff-bills.svg`. `tools/public_filter.py` holds back all 306, and `tools/publish.py` searches the finished copy again for their batch numbers and product names. Our private records are kept unchanged.

## What the real bills still did, said openly

1. **Development.** The questions to Patram, the rules and the threshold that ships were tuned on 64 of them. The registered test uses a threshold from invented pages instead; with the shipped one 28 batches slip by instead of 26, at the same 63 lines.
2. **The choice of the product** was made on the 120 real bills of the second evaluation ([how](rigour/V2_SELECTION.md)).
3. **They said something less kind than the invented pages do.** On the real bills Patram alone with a tolerant rule let 6 of 254 batches slip by and Aushank 9; no difference was shown. The two readers made the same mistakes far more often than chance. Leaving this out would flatter us, so the totals stand in [V1_RESULTS](V1_RESULTS.md) and [V2_RESULTS](V2_RESULTS.md), marked as not offered as evidence.

If the organisers tell us that masked public trade bills are allowed, the switch is one line in `tools/public_filter.py`. If they object even to the totals, those two pages can be removed and nothing else in this entry changes.

## Does the evidence alone meet Track 4?

| Official request | Met by | Where |
|---|---|---|
| A public repository with a working product | `app/`, `product/` | [README](../README.md) |
| Patram does the reading | two questions to Patram for every page | [ARCHITECTURE](ARCHITECTURE.md) |
| "Relevant public benchmarks", or why they do not fit | CORD v2. It has no batch numbers; no licensed public benchmark that we found has, apart from the one withheld | [EVALUATION](EVALUATION.md), section 4 |
| "At least 30 target documents, with accuracy per field" | 340 new invented bills and 100 seen ones | [EVALUATION](EVALUATION.md), sections 2 and 3 |
| Fair baselines | Patram alone and plain OCR alone, each with an exact and a tolerant rule | section 2 |
| "Pages per minute, response time, cost per 1,000 pages ... on a stated GPU" | NVIDIA A30, bf16 | section 6 |
| "Quantisation's effect on accuracy" | bf16 on the A30 against 8 bits on a processor, the same 56 pages of 60 planned. **Partly met:** 8 bits were not run on a card, 4 bits not at all | section 6 |
| One script that runs the evaluation and prints results | `python evaluate.py`, and `python reproduce.py` for the later tests | [REPRODUCE](REPRODUCE.md) |
| Video, write-up, failures, next steps | | [WRITEUP](WRITEUP.md) |
| Feedback from users | **not met.** Two members of our team tried it; no storekeeper did | section 7 |
