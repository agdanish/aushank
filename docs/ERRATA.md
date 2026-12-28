# Errata: what we got wrong in V1

*In the public copy:* files named here under `results/rigour/`, `results/audit/` and `docs/rigour/` that are missing are about real trade bills and are withheld ([why](ELIGIBILITY.md)).

Found on 27 December 2026 by our own audit, after the test run. The frozen result (`results/summary.json`, tag `freeze-v1`) is not changed. Everything under "corrected" was computed after the results were known, so it describes and does not confirm.
No person outside the audit has counted the printed lines yet. Until then the corrected figures rest on AI agents who looked at the masked pages and on the reader's draft made before the freeze, which had each line once.

## 1. Thirteen printed lines stand twice in our labels

The blind bills have 177 label rows. The pages print 164. Thirteen rows on nine bills are second copies of a line that is already there. On one bill the paper itself says "Total Item 3" and shows three lines; our file has four.

**How it happened.** A script added products that the public labels name and plain OCR seemed not to have. It compared names only. Where OCR had garbled the name, the line came in a second time. Nothing checked for doubles, and the labelling page asked "is it on the bill?", which was true. Our planted mistakes changed characters, never the number of lines, so they could not catch it (`docs/rigour/SCIENTIFIC_RIGOUR_AUDIT.md`, section 1).

**What it does.** A doubled row can be matched to one shown line only. The other copy counted as "skipped" for every method.

| Failed batches missed on the 68 blind bills | As frozen, of 172 | Each line once, of 162 |
|---|---|---|
| Aushank, as the app runs it | 10 (5.81 per 100) | 1 (0.62) |
| Patram, one look, one edit and expiry | 14 (8.14) | 4 (2.47) |
| Patram, one look, exact match | 28 (16.28) | 18 (11.11) |
| Plain OCR, one edit and expiry | 19 (11.05) | 9 (5.56) |
| Primary comparison, app against one look | 3 bills better, 0 worse, p = 0.25 | 2 better, 0 worse, p = 0.5 |

Source: `results/rigour/method_rescore.json`, keys `as_frozen` and `rows_once`.

- **The verdict stays: no difference shown.** The case for our matching rule gets weaker, not stronger.
- **Withdrawn:** "9 of our 10 misses were skipped lines, 7 without a warning." Those lines are not on the paper.
- On the corrected labels the app says "the lines look complete" on no blind bill that lacks one (0 of 54, at most 6.6 percent). But all 14 warnings "a line may be missing" were false alarms, so on real bills the warning has not yet been shown to be of use (`docs/rigour/SAFETY_FAILURE_ANALYSIS.md`).
- The one miss that is left, on a bill that is held back, may be a wrong label as well.
- The public benchmark (105 of 125 lines) uses other people's labels and does not change.

## 2. The repeat figure counted copies

We wrote that 98.42 percent of 1,705 replies were the same in the second pass. 1,062 of these were replies to calibration pages that the second pass had taken over from the first as files. Really asked twice were 643, and 616 came back letter for letter the same: **95.8 percent** (`results/rigour/integrity_agreement.json`). No answer of the app changed.

## 3. Two blind bills repeat a tuning bill

Two of the 68 blind bills print the same lines as two tuning bills. Without them the primary comparison stays at p = 0.25 (`SCIENTIFIC_RIGOUR_AUDIT.md`).

## 4. Sentences that were too strong

- **Benchmark.** The p value 0.0001 treated lines as unrelated. By bill it is 0.0094 (20 bills better, 6 worse; `docs/rigour/STATISTICAL_ANALYSIS.md`). Patram read the picture, the leaderboard models read OCR text: this compares two ways of reading a bill, not two models.
- **"No test page reaches a model before the freeze."** Plain OCR and Claude read the blind bills on 25 December to draft the labels. Patram did not.
- **Invented bills.** Ours missed fewer than one look with a simple rule (p = 0.0215). Against two simple rules that join one look with plain OCR no difference is shown (p = 0.22 and 0.125), and none by layout (p = 1.0).
- **Rivals we had not named.** A record-linkage rule on one look by Patram and plain OCR misses the same lines as the app with fewer eye checks, 2 against 5 (`docs/rigour/BASELINE_FAIRNESS_AUDIT.md`).

## 5. Two older tables without Patram do not come out again

`python scripts/replay.py` recomputes the tables made with plain OCR alone. Two files differ from the present code: `results/ocr_on_bills.json` in 51 places and `results/compare.json` in 589. Both seem to be older than the last changes of our rule before the freeze. In the README paragraph on the 64 tuning bills the misses stay, but the eye checks 1.84, 1.84 and 2.45 per 100 become 3.07, 3.07 and 3.68, above the budget of 3. That paragraph is withdrawn until the tables are made again.
The test run itself does come out again: 6,845 values of the first pass and 4,350 of the second, none different, and a second program that shares no code with ours gives 105 of 125, 28 of 172 and 14 of 172 (`docs/rigour/REPRODUCIBILITY_REPORT.md`).

## What we do about it

A second test on 180 real bills that nobody here has seen, with the method unchanged and labels typed from an empty page by people, the number of lines first (`docs/rigour/V2_CONFIRMATION_PROTOCOL.md`). Its result will stand beside V1 whatever it is.
