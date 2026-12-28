# The evaluation on new real bills (V2), in full

> **Not offered as evidence.** This page is about masked scans of real trade bills. The contest's rule does not settle whether they may be used, so the entry does not rest on them ([why](ELIGIBILITY.md)). The documents, labels, replies and result files are not in this repository, and these totals cannot be recomputed here. We print them because they are less kind to us than the invented pages. The evidence stands in [EVALUATION](EVALUATION.md).

The [README](../README.md) gives the short form. Four kinds of figures, never mixed: **frozen** (scored once by the registered program), **audited** (the same after a recount by a second program), **exploratory** (looked at afterwards), **changed afterwards** (engineering since, tested by program only).

Names here: "simple" is Aushank as it ships, "first app" or "V1" is its strict setting, "V3" a design with a check of every row of ink, "careful" two readers with every sum checked.

Protocols: [main](rigour/V2_CONFIRMATION_PROTOCOL.md), [comparison of systems](rigour/V2_COMPARISON_PROTOCOL.md). [How the product was chosen](rigour/V2_SELECTION.md). What the recount found (kept in the private repository).

## Registered tests

<!-- fill:v2-tests -->
**Registered tests.** (1) The strict setting against Patram with an exact search, the headline test of our main protocol: 3 against 37 missed, fewer (p < 0.0001). (2) The same against tolerant Patram: 3 against 7, p = 0.125, **no difference shown**, so the third test of that protocol was not run. (3) In a second protocol, Aushank against Patram with an exact search: fewer slips (p < 0.0001). (4) Aushank against the strict setting: less work (p < 0.0001). The main protocol also counts a miss when the page asks for a count of its lines, so its figures are a little higher.
<!-- /fill -->

## The comparison of systems

<!-- fill:v2 -->
On 120 real distributor bills, one of them a repeat, with 254 readable batch numbers, which no system had read when the rules were frozen, Patram alone with an exact search let 36 listed batches slip by, the simple system 9 (difference -10.63 per 100, 95% interval -14.45 to -7.26, exact p < 0.0001: fewer). **The simple system lets more slip by than our first app: 9 against 1** (difference 3.15 per 100, 95% interval 1.12 to 5.86, exact p = 0.01562: more; described, not tested). It asks for less work: 8 rows for a person against 66 of 265 (difference -22.83 per 100, 95% interval -35.22 to -11.95, exact p < 0.0001: fewer, here for 100 batch numbers). A recount by a second program corrected the work to 9 and 61 rows: **85.2% less work, at 8 more batches that slip by.** In rows of 100 that is 3.4 and 23.02.
<!-- /fill -->

<!-- fill:v2-readers -->
With the same tolerant rule Patram alone let 6 slip by and plain OCR alone 19 (difference -5.12 per 100, 95% interval -8.8 to -1.95, exact p = 0.00739: fewer). Adding plain OCR to Patram did not help on these bills: the simple system let 9 slip by (difference 1.18 per 100, 95% interval -0.79 to 3.33, exact p = 0.45312: no difference is shown). These two comparisons were not among the registered tests.
<!-- /fill -->

<!-- fill:v2-table-full -->
| System | Batches that slip by, of 254: as frozen | after the recount | Rows a person looks at, of 265: as frozen | after the recount |
|---|---|---|---|---|
| Patram alone, exact search | 36 | 36 | 0 | 1 |
| Plain OCR alone, one edit and expiry month (not a candidate) | 19 | not recounted | 1 | not recounted |
| Patram alone, one edit and expiry month (not a candidate) | 6 | 6 | 9 | 10 |
| **Simple system: Patram, plain OCR and code** | 9 | 9 | 8 | 9 |
| First app (V1), more questions and arithmetic | 1 | 1 | 66 | 61 |
| V3, more structure | 3 | 3 | 64 | 64 |
| Two readers and arithmetic on every page (not a candidate) | 3 | 4 | 92 | 93 |

Not a candidate: described only. The rule for choosing the product, fixed before, did not name it. The recount decides eight disagreements bill by bill (`results/rigour/v2_audited.json`).
<!-- /fill -->

## Who typed the truth, and how much hangs on it

<!-- fill:v2-labels -->
Two members of our team typed every bill from the masked picture, working independently of one another, without a draft. Before any third reading they had the same number of lines on 126 of 127 bills, the same batch number on 230 of 274 lines and the same expiry on 257 of 274. A third member decided 41 bills on which they differed. In their files one of the two and the third member answered that they had seen results of this project before; the first of these later stated the opposite. Nobody could have seen a result on these bills, because there was none ([who and what](rigour/ANNOTATORS.md)).
<!-- /fill -->

<!-- fill:v2-other-labels -->
With other labels, described only: only bills on which the first two agreed by themselves (82 bills), Patram alone 12 and simple 3 of 152; annotator A alone, who had seen no result (119 bills), Patram alone 35 and simple 8 of 251; the third annotator wherever that person typed the whole bill (119 bills), Patram alone 36 and simple 10 of 254.
<!-- /fill -->

The bills on which two agreed are 82 here and 81 in the [record of the annotators](rigour/ANNOTATORS.md): when the bills decided by the third person are set aside, one more bill counts, because the earlier bill that it repeats is no longer there.

## What each reader adds

<!-- fill:readers -->
| Pages | Batch numbers | Plain OCR, exact | Plain OCR, tolerant | Patram, exact | Patram, tolerant | Both, tolerant, with page rule (simple) |
|---|---|---|---|---|---|---|
| New real bills (V2) | 254 | 39 | 19 | 36 | 6 | 9 |
| Real test bills, seen | 162 | 14 | 4 | 18 | 4 | 1 |
| Real tuning bills, seen | 159 | 16 | 6 | 8 | 1 | 0 |
| Invented pages, seen | 1113 | 112 | 20 | 72 | 27 | 6 |

Listed batches that slip by. Tolerant: one edit, and the expiry month agrees.
<!-- /fill -->

<!-- fill:readers-line -->
On the new real bills Patram had 85.04 of 100 batch numbers right in every character, plain OCR 83.86, and one of the two 89.76. Of the 38 that Patram had wrong, plain OCR had 12 right; of the 41 that OCR had wrong, Patram had 15. **Their mistakes fall on the same lines: 26 together, where 6.13 would be expected if they were unrelated. Bad pages explain a part: counted inside each page 18.33 would be expected. Two readers that agree are no proof that a number is right.**
<!-- /fill -->

<!-- fill:budget -->
**Patram against plain OCR at the same work** (exploratory; same tolerant rule, limits moved afterwards): with 2 lines to check for each, Patram lets 10 failed batches slip by and OCR 19; with 7 lines each, 7 and 18. Of 100 values Patram read 95.82 expiry months, 93.68 amounts and 78.03 whole lines right, OCR 89.73, 84.98 and 69.7. On exact batch numbers the two are close: 85.04 and 83.86.
<!-- /fill -->

## Person and tool, in full

<!-- fill:timing -->
Two members of our team, not chemists, looked for listed batches on 40 invented bills, half by hand with a search box and half with the tool. **By the rule fixed before, they named fewer listed batches rightly with the tool: 4 of 10 and 1 of 10, against 9 of 10 and 7 of 10 by hand.** False alarms: 2 and 0 with the tool, 1 and 3 by hand. With the tool they needed a median of 21.8 and 32.5 seconds a bill, by hand 50.9 and 50.7. Over pairs of bills the time ratio was 0.547 (95% interval 0.316 to 0.945, p = 0.051, 19 pairs) and 0.663 (95% interval 0.412 to 1.179, p = 0.16709, 20 pairs), so neither person alone shows a saving beyond doubt.
<!-- /fill -->

<!-- fill:timing-why -->
*Found afterwards:* our test page put flagged rows on top without a line number, and asked for a line number. 12 of the 15 answers scored as wrong name the right row of that table. Counted so, the two found 8 and 9 of 10. This excuses the persons, not our page. A second point stays: they named the batch on all 16 bills where the tool said STOP SALE, but only on 1 of 4 where it said CHECK BY EYE. A question to a person is not yet a right answer, and our count of batches that slip by assumes that it is.
<!-- /fill -->

<!-- fill:timing-limits -->
The first person did 39 of the 40 bills. The seconds leave out the time in which the model reads. We had seen these pages while building. One answer of the second person took 1,046.7 seconds, with 16 changes away from the page; it is in the figures, as the rule says.
<!-- /fill -->

[The fault of our test page, the failure behind it, and what we changed](v3/WORKFLOW_DEFECT.md).

## V3

<!-- fill:v3 -->
V3 adds a check of every row of ink. On 340 invented pages kept for the test (3354 batch numbers) it let 7 slip by unseen and Aushank 27: fewer, difference -0.6 per 100, 95% interval -0.93 to -0.3, exact p < 0.0001. It asks for more: 149 lines for a person against 63. With as many lines for both, 7 and 21: fewer. The scorer that we had frozen gives 3 and 27, but it does not see the lines that V3 hides ([errata](v3/V3_ERRATA.md)). Both scorers say fewer, as the rule fixed before asks. V3 does not ship: which system ships was decided before this test, and we change nothing after it. On masked real bills, which are no evidence here, V3 asked for many more lines ([disclosure](V2_RESULTS.md)).
<!-- /fill -->
