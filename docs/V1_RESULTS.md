# The first evaluation (V1), in full

> **Not offered as evidence.** This page is about masked scans of real trade bills. The contest's rule does not settle whether they may be used, so the entry does not rest on them ([why](ELIGIBILITY.md)). The real documents, their labels, replies and result files are not in this repository, and their totals cannot be recomputed here. The parts about invented bills, list pages and receipts can (`python evaluate.py`). The evidence stands in [EVALUATION](EVALUATION.md).

This page holds the frozen results of our first app, with every method that we compared. **They are not the main result any more.** Read the correction first. What we learned from it, and what we ship now, is in the [README](../README.md).

<!-- fill:v1-counts -->
Two members of our team, working independently of one another, later counted the printed lines of 39 test bills. The labels without the doubled rows match the first on 39 and the second on 38; the labels as frozen on 34 and 33.
<!-- /fill -->

## Result as frozen

> **Correction, 27 December 2026.** Our audit found that 13 printed lines stand twice in our labels of the 68 test bills. The figures for real bills below are the frozen ones and count those lines twice. With each line once, the app missed 1 of 162 batches and one look with the simple rule 4: no difference shown (p = 0.5). The figure 98.42% for repeated replies is wrong as well; it is 95.8%. All corrections: [errata](ERRATA.md).

<!-- fill:headline -->
On 68 real distributor bills (177 lines), one look by Patram with fuzzy matching and expiry missed **8.14** of 100 failed batches. Aushank, as the app runs it, missed **5.81** (95% interval 1.77 to 10.65), at 2.82 eye checks per 100 innocent lines against 2.26: fewer missed batches on these pages, but the tests do not rule out that there is no difference, difference -2.33 (interval -5.7 to 0.0). A skipped line counts as missed even when the page was marked "a line may be missing": 1.16 of the 5.81 are of that kind, and 20.9 of 100 pages carried the mark.
<!-- /fill -->

<!-- fill:primary -->
That is the one comparison we had fixed before the run. Against "Patram + fuzzy match + expiry" no difference is shown (difference -2.33 per 100, 95% interval -5.7 to 0.0, exact p = 0.25). Resampled by supplier (52) instead of by page, the interval of this difference is -6.06 to 0.0; ours is better on 2 and worse on 0 of them, exact p = 0.5. This stands beside the comparison and decides nothing.
<!-- /fill -->

<!-- fill:others -->
Five more comparisons were fixed before the run. "Fewer" is written only if it holds after Holm's adjustment for all five. Against "Patram + fuzzy match + expiry, or token confidence" no difference is shown (difference -4.07 per 100, 95% interval -8.39 to -1.03, exact p = 0.0625, 0.3125 after Holm's adjustment for 5 rules). Against "Patram and plain OCR differ, or token confidence" no difference is shown (difference -3.49 per 100, 95% interval -7.02 to -0.65, exact p = 0.0625, 0.3125 after Holm's adjustment for 5 rules). Against "All looks + fuzzy match + expiry" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules). Against "All looks + fuzzy match + expiry, or doubt" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules). Against "All looks + fuzzy match + expiry, a part of the OCR number counts" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules).  Described, not decided, and added to the plan after the tuning bills had been read: against Patram, page straightened, exact match the difference is -10.47 per 100 (95% interval -16.54 to -5.39), 14 bills better and 0 worse (exact p = 0.0001). The app also marked 20.9 of 100 bills on which a person must count the lines; plain Patram never warns.
<!-- /fill -->

<!-- fill:second -->
The same comparison on 100 invented bills (1113 lines): Aushank, as the app runs it, missed 0.27 of 100 failed batches at 1.8 eye checks per 100 innocent lines, one look by Patram with fuzzy matching and expiry 2.43 at 1.44. Ours missed fewer failed batches than "Patram + fuzzy match + expiry" on invented bills (difference -2.16 per 100, 95% interval -4.28 to -0.56, exact p = 0.0215). We made these pages, and the interval holds for this generator only. It does not change the main comparison. Resampled by layout (8) instead of by page, the interval of this difference is -13.64 to 0.23; ours is better on 2 and worse on 1 of them, exact p = 1.0. This stands beside the comparison and decides nothing.
<!-- /fill -->

<!-- fill:figure -->
![Failed batches missed against lines that a person must check](figures/tradeoff-bills.svg)
<!-- /fill -->

<!-- fill:table-bills -->
**Real distributor bills**, 68 pages, 177 lines, split `blind`

| Method | Missed per 100 mock recalls | of these on a page marked "a line may be missing" | Pages marked so, per 100 | Eye checks per 100 innocent lines | Bills with a miss |
|---|---|---|---|---|---|
| Patram, page straightened, exact match | 16.28 (10.28 to 22.89) | 0.0 | never warns | 1.69 | 19 of 67 |
| Patram with its own abstention | 14.53 (8.64 to 20.93) | 0.0 | never warns | 1.69 | 17 of 67 |
| Patram + token confidence | 16.28 (10.28 to 22.89) | 0.0 | never warns | 2.82 | 19 of 67 |
| Patram + look-alike guard | 12.79 (7.18 to 18.44) | 0.0 | never warns | 1.69 | 16 of 67 |
| Patram + fuzzy match + expiry | 8.14 (3.61 to 13.41) | 0.0 | never warns | 2.26 | 10 of 67 |
| Patram + fuzzy match + expiry, or token confidence | 9.88 (4.97 to 15.38) | 0.0 | never warns | 1.69 | 12 of 67 |
| Plain OCR + fuzzy match + expiry | 11.05 (5.96 to 16.56) | 0.0 | never warns | 2.26 | 15 of 67 |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 8.14 (3.61 to 13.48) | 0.0 | never warns | 0.56 | 11 of 67 |
| Patram and plain OCR differ, or token confidence | 9.3 (4.68 to 14.02) | 0.0 | never warns | 5.65 | 12 of 67 |
| All looks + fuzzy match + expiry | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 10.17 | 8 of 67 |
| All looks + fuzzy match + expiry, or doubt | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 10.17 | 8 of 67 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 10.17 | 8 of 67 |
| **Aushank, every bill read twice** | **5.81** (1.77 to 10.65) | 1.16 | 29.9 | 12.99 | 7 of 67 |
| **Aushank, as the app runs it** | **5.81** (1.77 to 10.65) | 1.16 | 20.9 | 2.82 | 7 of 67 |
<!-- /fill -->

<!-- fill:benchmark -->
**Public benchmark: [real Indian pharmacy invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices)**, blind split, 125 labelled medicine lines, scored by the benchmark's own rule: name, strips and amount all right

| Reader | Input | Lines right of 125 | 95% interval |
|---|---|---|---|
| Patram, one look | the picture | 105 | 94 to 114 |
| **Aushank, as the app runs it** | the picture | 105 | 94 to 114 |
| Patram, page as it arrived | the picture | 103 | 91 to 113 |
| Aushank, all looks | the picture | 102 | 90 to 112 |
| GLM-5.2 | OCR text | 81 | |
| Qwen3.5-397B | OCR text | 80 | |
| Plain OCR, our column rules | OCR text | 77 | 62 to 91 |
| DawaSaathi Reader 4B, tuned for this task | OCR text | 75 | |
| DeepSeek-V4.1-Flash | OCR text | 71 | |
| Gemma-4-31B | OCR text | 68 | |
| Gemma-4-26B-A4B | OCR text | 63 | |
| Qwen4-35B-A3B | OCR text | 48 | |
| Qwen3.5-4B, untuned | OCR text | 12 | |
| GLM-5.3-Flash | OCR text | 10 | |
<!-- /fill -->

<!-- fill:limit -->
Upper limit on bills like these, 95% confidence: at most 9.22% of a bill's lines missed on average; at most 18.73% of bills with any miss. Of 100 lines that are not on the list, 0.0 got STOP SALE by mistake.
<!-- /fill -->

<!-- fill:labels -->
Batch and expiry labels of the test bills: checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away (68 bills).
<!-- /fill -->

<!-- fill:agreement -->
The test bills and list pages were read a second time on the same server: 98.42% of 1705 replies were identical. Official list pages: 0.0 then 0.0 missed per 100. Real distributor bills: 5.81 then 5.81 missed per 100.
<!-- /fill -->

All methods draw on one recording of replies and are tuned by one rule on other bills. The table names the looks that each may use, and two simple rules get the same looks as ours. `evaluate.py` writes all tables to `results/report.md`, and the misses on pages that may be shown to `results/summary.json` under `failures`.

## Why look-alike rules are not enough

<!-- fill:slips -->
Before our own first run we looked at codes that the real Patram 1.5 read for 9 other teams, who published the replies ([data](../data/public_readings/README.md), `python scripts/real_readings.py`): 5,011 first answers. 612 held a slip, 510 of them in tax numbers (GSTIN), which are long. There 41% of the slips lost or added a character, in all other codes 26%. Look-alikes only were 44% and 44%. Rules that forgive O and 0, I and 1, S and 5, B and 8 cover 21% and 29%. In 162 more answers the model gave another text altogether.

**A direct count.** For 1,260 of these codes, mostly invoice and patient numbers, text and probabilities were published. Patram read 47 of them wrong. We put each printed code on the failed list: does a rule stop at the wrong reading?

| Rule for a code that was read | Wrong readings stopped, of 47 | Stopped for nothing, per 100 codes |
|---|---|---|
| Exact match | 0 | 0.1 |
| O and 0, I and 1, S and 5, B and 8 count as equal | 11 | 0.1 |
| Every look-alike pair counts as equal | 19 | 0.4 |
| One edit allowed | 23 | 0.4 |
| Two edits allowed | 38 | 7.5 |
| Patram's lowest token probability | 38 | 5.2 |
| One edit allowed, or a low token probability | 45 | 5.3 |
| Low token probability, sooner when a listed number is near | 46 | 5.2 |
| Ours, cautious | 42 | 1.8 |
| Ours | 46 | 5.0 |

The settings used on a team's codes come from the other teams, but the idea behind our rule took shape on these same recordings. 28 of the 47 wrong readings come from one team. On the 19 others ours stops 18 and the best simple rule 18, so nothing shows that ours is better. None of these codes is a batch number: this shows how the rules behave, not how good Aushank is on a bill.

**What this does not show.** How the rules do on bills. Only a test on bills can show that.
<!-- /fill -->

## Without Patram: plain OCR as the reader

`python scripts/replay.py bills fresh tuning` computes the second paragraph again. The first needs real bills that did not pass our later privacy check, so it cannot be computed from this copy. All rules, with intervals: [`results/compare_fresh.md`](../results/compare_fresh.md) and [`results/compare.md`](../results/compare.md).

<!-- fill:ocr-line -->
On 64 real bills, plain OCR without Patram read 142 of 159 batch numbers right. Put on the failed list one by one, exact match missed 16 of them, the best of the 13 other rules 6, our matching 3 (not shown to be better, p = 0.25), at 1.84, 1.84 and 2.45 eye checks per 100 innocent lines. These are tuning pages, not a test, and no person has checked their labels yet. With every rule made to send exactly 3 of 100 innocent lines, ours missed 1.89 per 100 and the best other rule 3.14: not shown to be better, p = 0.625.
<!-- /fill -->

<!-- fill:ocr-scale-line -->
On 400 invented pages with exact labels (3,809 batch numbers), read by plain OCR without Patram, every rule was made to send exactly 3 of 100 innocent lines to a person. Failed batches missed per 100 were: our matching 1.94; the best of the 13 other rules (fuzzy match + expiry, a part of the number counts) 2.49; fuzzy match with expiry 4.8; exact match 9.74. Page by page ours missed fewer than that best rule (p = 0.0021), but on pages that we had seen before: before two late changes to our rule the same pages had shown no difference (2.26 against 2.49, p = 0.18). On 300 fresh pages it was 1.85 against 2.40 (p = 0.004). At 1 of 100 ours missed 3.54 and the best other rule 3.8. One part of our rule, for text that OCR takes from the next cell, was switched on after a first run on these pages.
<!-- /fill -->

## What each part reads

<!-- fill:fields-bills -->
| Read correctly, % | batch | expiry | lines found |
|---|---|---|---|
| Patram, page as it arrived | 79.65 | 93.68 | 92.66 |
| Patram, page straightened | 82.56 | 91.38 | 90.96 |
| Patram, strips | 81.4 | 87.36 | 88.14 |
| Plain OCR | 86.05 | 89.66 | 90.4 |
| Aushank | 87.79 | 93.68 | 93.22 |
<!-- /fill -->

<!-- fill:parts -->
Failed batches missed per 100, with eye checks per 100 innocent lines in brackets, without and then with each part: enlarged strips and spelling 8.14 (1.69), then 5.81 (14.12); the OCR witness 5.81 (14.12), then 5.81 (12.99); the doubt model, against one allowed edit on the same looks 6.4 (10.17), then 5.81 (12.99); the doubt model, against a simple rule that also looks for a part of the number 6.4 (10.17), then 5.81 (12.99); the doubt model, against the strongest simple rule on the same looks 6.4 (10.17), then 5.81 (12.99); Patram's token probabilities 5.81 (14.12), then 5.81 (12.99). On these bills the OCR witness and Patram's token probabilities did not lower the misses. Differences of one or two lines can be chance.
<!-- /fill -->

## Where Patram is silently wrong, and what catches it

<!-- fill:silent -->
On 67 real distributor bills one look by Patram gave 16.28 of 100 batch numbers silently wrong (95% interval 10.12 to 22.81): of 172 labelled lines, 15 misread without a mark of its own and 13 not shown at all.

| What flags a batch number for a person | Flagged per 100 | Wrong ones caught |
|---|---|---|
| Patram's own marks and blanks, two requests (not shown to beat flagging at random) | 4.07 | 4 of 30 |
| Least certain token below 0.35 (not shown to beat flagging at random) | 1.16 | 2 of 30 |
| Least certain token below 0.70 (not shown to beat flagging at random) | 18.6 | 10 of 30 |
| Least certain token below 0.90 (not shown to beat flagging at random) | 34.3 | 12 of 30 |
| Least certain token below 0.99 (not shown to beat flagging at random) | 70.35 | 16 of 30 |
| Enlarged strips read something else, or only one of the two has it (not shown to beat flagging at random) | 25.58 | 13 of 30 |
| Plain OCR reads something else, or only one of the two has it | 15.7 | 16 of 30 |
| The page look alone does not prove the row count (whole page) | 29.07 | 14 of 30 |
| Any of the first four, token limit 0.35 | 34.88 | 17 of 30 |

Our matcher needs a list, so it stands apart. With the true batch on the list, of these 28 silently wrong batch numbers "Aushank, as the app runs it" still stops or sends to a person 18 (2.82 eye checks per 100 innocent lines) and "Patram + fuzzy match + expiry" still stops or sends to a person 14 (2.26 eye checks per 100 innocent lines).
Plain OCR against Patram's token probability, at the same number of flagged values in each field: 32 and 17.0 of 75 wrong values caught (difference 20.0 points, 95% interval 3.64 to 39.4, exact p = 0.1796): no difference shown between the two.

On 100 invented bills, unseen one look by Patram gave 6.47 of 100 batch numbers silently wrong (95% interval 4.13 to 9.32): of 1113 labelled lines, 72 misread without a mark of its own and 0 not shown at all.

| What flags a batch number for a person | Flagged per 100 | Wrong ones caught |
|---|---|---|
| Patram's own marks and blanks, two requests | 16.26 | 28 of 78 |
| Least certain token below 0.35 | 1.89 | 17 of 78 |
| Least certain token below 0.70 | 9.61 | 43 of 78 |
| Least certain token below 0.90 | 19.23 | 62 of 78 |
| Least certain token below 0.99 | 45.64 | 71 of 78 |
| Enlarged strips read something else, or only one of the two has it | 6.92 | 49 of 78 |
| Plain OCR reads something else, or only one of the two has it | 13.84 | 64 of 78 |
| The page look alone does not prove the row count (whole page) (not shown to beat flagging at random) | 7.37 | 11 of 78 |
| Any of the first four, token limit 0.35 | 27.67 | 70 of 78 |

Our matcher needs a list, so it stands apart. With the true batch on the list, of these 72 silently wrong batch numbers "Aushank, as the app runs it" still stops or sends to a person 70 (1.8 eye checks per 100 innocent lines) and "Patram + fuzzy match + expiry" still stops or sends to a person 45 (1.44 eye checks per 100 innocent lines).
<!-- /fill -->

## Speed and cost

<!-- fill:speed -->
| GPU, precision, route | Pages a minute | Response, median / 95th | Rs per 1,000 pages, full queue | Rs per 1,000, one at a time |
|---|---|---|---|---|
| NVIDIA A30, bf16, page look only | 16.5 | 6.3 / 13.9 s | 39.2 | 61.9 |
| NVIDIA A30, bf16, as the app runs it | 12.2 | 6.6 / 30.4 s | 53.2 | 103.7 |
| NVIDIA A30, bf16, every page twice | 9.9 | 8.5 / 23.6 s | 65.6 | 112.4 |

List price before tax: Rs 38.88 an hour.
<!-- /fill -->

