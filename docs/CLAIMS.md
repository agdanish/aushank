# What we claim, and what stands behind it

*In the public copy:* files named here under `results/rigour/`, `results/audit/` and `docs/rigour/` that are missing are about real trade bills and are withheld ([why](ELIGIBILITY.md)).

Every claim of the README, the write-up, the app and the video has to stand here first. The part on this entry is of 28 December 2026, the part on real bills of 27 December. **C** confirmed on pages kept for the test, by rules written before. **S** seen pages: an expectation, never a headline. **P** result pending. "Replay" means `python reproduce.py`, which recomputes from recorded replies.

**Four kinds of figures, never mixed.** *Frozen*: scored once by the registered program. *Audited*: the same, with the corrections of the independent recount; given beside the frozen one, never instead of it without saying so. *Exploratory*: looked at after the fact. *Changed afterwards*: engineering since, tested by program only.

## Evidence of this entry

Since 28 December every figure offered as evidence rests on the documents of [ELIGIBILITY](ELIGIBILITY.md). **D** described or exploratory.

| # | Claim | Kind | Source | Limits that go with it |
|---|---|---|---|---|
| E1 | On 340 new invented bills Aushank let 26 of 3,354 failed batches slip by, fewer than Patram with an exact search (257), plain OCR with the tolerant rule (93) and Patram with the tolerant rule (100), at 63 lines to check against 9, 51 and 25 | C | `results/v3/eligible.json`, tests 1 to 3; test 4, Patram against OCR, shows no difference | invented bills; only what the verdicts say; the lines to check stand in the same sentence or table |
| E2 | On CORD v2 Patram reads 262 of 268 prices right in the right row, rows from plain OCR 215, and no more than 233 stand anywhere in the OCR text | D | `results/v3/cord_baseline.json` | receipts, no batch numbers; described afterwards; the OCR program saw these receipts while it was made |
| E2a | On 28 synthetic GST invoices drawn by somebody else Patram read all 61 item names on the three layouts across the page, rows from plain OCR 59; on six till receipts 11 of 27 | D, counted by name afterwards | `results/external/gst_invoices.json` | **must** stand with: no batch numbers there, the count fixed before gave 6 and 0 whole rows of 88; never added to the main test |
| E3 | On CORD v2 the check of sums noticed all 3 receipts on which Patram left out a row | D | `results/summary.json`, `benchmarks.receipts` | 3 receipts |
| E4 | On 100 invented test pages of the first evaluation our first app missed fewer batches than tolerant Patram: 0.27 against 2.43 per 100, p = 0.0215 | C, second analysis of the frozen plan | `results/summary.json`, `second` | by layout instead of by page no difference is shown |
| E5 | 72 rupees for 1,000 invented bills on an A30, 9.0 pages a minute | measured | recorded times of 100 pages | before tax; no start-up, idle time, OCR or people |
| E6 | 8 bits read 638 of 674 batch numbers right, bf16 634, on the same 56 invented bills (60 planned, 4 cut by time) | D | `results/v3/quant_invented.json` | 8 bits on a processor, not on a card |
| E7 | A second program counts the same for Aushank on all 340 bills, and reaches the same four verdicts | measured | `results/audit/recompute_main.json` | corrected once after a comparison with the first; rivals differ on up to seven bills, each difference traced in `results/audit/main_trace.json`; same AI, never "independent review" |
| E7a | The registered figure for plain OCR was too high because our own filter dropped rows: with every row it lets 85 of 3,354 slip by at 52 lines, not 93 at 51. Aushank still lets fewer slip by | exploratory | `results/audit/main_trace.json` | **must** stand beside the registered figure in the evaluation report |
| E7b | On 100 seen invented pages the marks of doubt, the strip and the reading sign by sign were worth what [PATRAM_USE](PATRAM_USE.md) says | exploratory | `results/v3/patram_abilities.json` | seen pages; one wording of each request |
| E7c | On 4 processor cores with 8 bits the two questions took a median of 118.3 seconds for a bill | measured | `results/v3/cost_processor.json` | needs AMX or AVX-512; no price |
| E8 | With the tool two members of our team named fewer batches rightly than by hand | C | claim 14 below | **must** be published |

**Not allowed:** a figure of invented bills without that word near it; "in practice", "on real bills", "in shops"; a real-bill figure as evidence.

## Real trade bills: disclosed, not offered as evidence

These stand here so that nobody can quote them without their limits. Their sources, files in `results/rigour/`, `results/audit/` and `docs/rigour/` about real bills, are not in the public copy. "May be published" below now means: only on the disclosure pages, or as the one sentence that is less kind to us.

| # | Claim | Kind | Metric and denominator | Source | Limits | May be published |
|---|---|---|---|---|---|---|
| 1 | Adding code and plain OCR to Patram lets fewer listed batches slip by than Patram's table and an exact search: 9 against 36 of 254 | C | slips by unseen, 120 bills, difference -10.63 per 100 (-14.45 to -7.26), p < 0.0001 | `results/rigour/v2_comparison.json`, test 1 | a weak opponent on purpose; the test confirms the whole package, not the share of plain OCR; one of the 120 bills is a repeat; 8-bit weights; one chemist | yes, with 1a and 1b in the same place |
| 1a | Patram alone with a tolerant rule let 6 slip by at 9 rows, simple 9 at 8. No difference shown | exploratory | -0.79 to 3.33, p = 0.45 | same, and `V2_SELECTION.md` | it was not a candidate for the product, by our mistake | **must** be published beside claim 1 |
| 1b | The simple system lets more slip by than our first app: 9 against 1 | described | 1.12 to 5.86, p = 0.016 | same | | **must** come first in every sentence about the work saved |
| 2 | The simple system asks for less work than our V1 app. **Audited: 9 against 61 of 265 rows, 85.2% less, at 8 more batches that slip by.** Frozen: 8 against 66 | C (test on the frozen figures) | -35.22 to -11.95 for 100 batch numbers, p < 0.0001 | `results/rigour/v2_comparison.json`, test 2; `results/rigour/v2_audited.json` | it trusts that both readers do not skip the same row (claim 9). The saving is not only the page rule: with it the app still needs 28 rows | never without the 8 more slips in the same sentence |
| 3 | On V1's 68 test bills no difference between our rule and a simple one was shown | C | 1 against 4 misses of 162 batches, p = 0.5; as frozen 10 against 14 of 172, p = 0.25 | `results/rigour/method_rescore.json`, `docs/ERRATA.md` | our labels held 13 rows twice | yes, always with the correction |
| 4 | On the public benchmark Patram, given the picture, read 105 of 125 lines right; the best entry of the leaderboard, given OCR text, 81 | C | lines right; by bill 20 better, 6 worse, p = 0.0094 | `results/summary.json`, `results/rigour/stats_benchmark.json` | compares two inputs, not two models | yes, with that sentence |
| 5 | V3 lets fewer batches slip by than the simple system: 7 against 27 of 3,354, at 149 against 63 lines. Both scorers say so | C | 120 locked and 220 reserved invented pages, all read | `docs/v3/V3_PROTOCOL.md`, `V3_ERRATA.md` | invented pages; V3 can hide lines | yes, always with the lines to check, and with why it does not ship |

## What Patram contributes

| # | Claim | Kind | Metric and denominator | Source | Limits | May be published |
|---|---|---|---|---|---|---|
| 6 | With the same tolerant rule Patram alone lets fewer batches slip by than plain OCR alone: 6 against 19 of 254 on new real bills | exploratory, on new bills | -8.8 to -1.95, p = 0.007 | `results/v3/contribution_v2.json` | not among the registered tests; on V1's test bills both had 4 | yes, as "not registered" |
| 6a | Patram and plain OCR together miss fewer than either alone | **not confirmed** | seen bills: yes; new bills: 9 against 6 for Patram alone | same | | only as "seen before, not confirmed on new bills" |
| 7 | When Patram's batch number is wrong, plain OCR has it right in 32 of 100 cases on the new bills, in 50 to 65 on bills seen before | exploratory | four sets | same | **their errors go together**: 26 lines wrong for both on V2, 6 expected if unrelated (phi 0.6) | yes, with both halves |
| 8 | A picture with a side under 112 pixels makes Patram invent rows; on a white sheet it does not | C on development pages | 20 thin invented pages: 0 clean against 20 clean, 35 invented rows against 0 | `results/v3/crop_scores.json` | invented pages, 8-bit; the plan was fixed before, the pages were for development | yes, with "20 invented pages" |

**Not allowed:** "two readers agree, so it is right", "double-checked", "verified by a second reader". "Patram reads batch numbers better than OCR on real bills" (exact numbers: 85.0 against 83.9 of 100 on V2, 87.7 against 90.7 on V1). "The simple system is the best", "the fewest slips within the limit" without "of four candidates". "The second reader lowers the misses." "Independent errors." "Patram's probabilities or our extra looks lowered the misses."

## Safety

| # | Claim | Kind | Metric and denominator | Source | Limits | May be published |
|---|---|---|---|---|---|---|
| 9 | The simple page rule hardly ever notices a row that BOTH readers skipped | S, injected | noticed 5 of 273 removed rows; V1's arithmetic 200 of 200 | `results/audit/recompute_skipped.json` | removed by us; on 132 seen real bills it never happened | **must** be published beside claim 2 |
| 10 | V3 hid 9 printed lines on development pages, once a whole table without a question | S | 60 pages, 324 lines | `docs/v3/V3_ERRATA.md` | | must be published wherever V3 is named |
| 11 | More structure failed on real bills: 31 places marked, none led to a line that both readers had missed | S | 89 bills that passed the privacy gate | `results/v3/why_structure_failed.json` | sorted by eye, once, by an AI | yes |
| 12 | The app shows every line that either reader gave, and a failed call or an empty page is never a clear answer | tested | `tests/test_product_failures.py` | invented faults | tests show the cases that we thought of | yes, as "tested", not as "safe" |
| 13a | The app does not close a flagged line without a number typed from the pack, and names the line by the number of the bill only when that number is sound | tested | `tests/test_product_verification.py` | program tests on invented bills, one for each of nine ways past it that an attack found; made after the timing test | nobody has tried the new screen | yes, as "changed afterwards, not tested with people" |
| 13 | The added questions make the app safer | none | | `docs/PRODUCT.md` | made after seeing the bills | **no**. Allowed: "added, no measured benefit" |

**Never:** that the new screen makes people more accurate or faster (there is no evidence); that a medicine is safe; "no silent errors"; "validated on paper".

## Use

| # | Claim | Kind | Metric and denominator | Source | Limits | May be published |
|---|---|---|---|---|---|---|
| 14 | Two members of our team named FEWER listed batches rightly with the tool than by hand, by the registered rule: 4 and 1 of 10 against 9 and 7 of 10. They were faster in the median: 21.8 and 32.5 against 50.9 and 50.7 seconds a bill | C | 40 invented bills, 39 done by the first person; time ratio 0.547 (0.316 to 0.945, p = 0.051) and 0.663 (0.412 to 1.179, p = 0.167) | `results/v3/workflow_ready.json` | the test page did not number the rows of the tool; not chemists; machine time apart; pages seen by us | yes, the accuracy first, then the time |
| 14a | 12 of the 15 answers scored as wrong name the right row of the tool's table | S, found afterwards | same | `results/v3/workflow_described.json` | an explanation, no result | yes, as "found afterwards" |
| 14b | A question to a person is not yet a right answer: on 4 listed batches where the tool said CHECK BY EYE the persons named 1; on 16 with STOP SALE all 16 | S, found afterwards | same | same | 4 bills | **must** be published: our main measure takes a question as found |
| 15 | Speed and price on a rented A30: 16.5 pages a minute for the page look alone, 12.2 as the V1 app runs it, Rs 39 and Rs 53 for 1,000 pages with a full queue | measured | 16 pages | `results/speed_NVIDIA-A30_bf16.json` | 16 pages; before tax, storage, start and idle time. **The simple system asks two questions and was not timed as such** | yes, with "16 pages" |
| 16 | It runs on a processor without a graphics card | measured | 8-bit weights, 4 cores, about 3 minutes for a real bill with all looks | `state` log of the V2 run, to be copied into `docs/REPRODUCE.md` | slow | yes |
| 17 | On simulated bad pictures of 24 invented bills Aushank lets many batches slip by: 127 of 1,539, against 0 of 171 undamaged | C for V3 against simple, described for each kind | 257 of 264 pictures read; 9 of 10 kinds whole | `results/v3/robust.json`, `robust_coverage.json` | simulated; no paper, no camera | **must** be published, as "simulated" |

**Not allowed:** "the tool makes people faster and more accurate"; money, time or lives saved; shops that use it; approval by an authority.

## Labels and process

| # | Claim | Kind | Metric and denominator | Source | May be published |
|---|---|---|---|---|---|
| 18 | V2's labels were typed by two members of our team, working independently of one another, from an empty page. One of them answered "yes" to having seen results of the project before, and later stated the opposite | P | agreement before any third typing | `docs/rigour/ANNOTATORS.md`, `docs/rigour/V2_ADJUDICATION.md` | when done, always with: members of the team, the prior exposure, the agreement, and how many were decided by a third typing |
| 19 | A second program that shares no code with our scorer agrees with it on every slip and on 655 of 659 pairs of bill and system | S | 132 seen real bills | `results/audit/compare.json` | yes: "by another agent of the same AI", not "by an outside party" |
| 20 | The rules were frozen before the pages were read | process | commit ids and times | `docs/FREEZES.md` | yes; the history itself is private |
| 21 | Real bills are public, masked, and passed a written privacy check | process | 127 of 174 (V2), 89 of 132 (V1) | `results/rigour/v2_gate.json`, `v1_gate.json` | yes, with: "our reading of the rule, not a permission; whether the uploader was allowed to license them is not known" |
| 22 | Claude (an AI) wrote most of the code, drafted V1's labels and did the audits | disclosure | | `docs/DATA.md` | must be published |

**Not allowed:** "external reviewers", "outside annotators", "expert labels", or "independent reviewers" without "members of our team".
