# V2: the V1 method, unchanged, on 180 new real bills

Preregistration. Written on 27 December 2026, after the results of V1 were known and before any V2 page was opened. It becomes binding with the commit of `docs/rigour/V2_LOCKS.json`, which holds the SHA-256 of this file, of the V2 scripts and of every V1 file that V2 uses. After that commit nothing here changes. A mistake found later is reported, with the result before and after.
An earlier draft of this file tested another question (a rule for missing lines). It was given up on 27 December, 01:10 IST, before any page was opened: the skipped lines that V1 reported turned out to be doubled rows in our labels (`SCIENTIFIC_RIGOUR_AUDIT.md`), and no change of the method is justified (`SAFETY_FAILURE_ANALYSIS.md`).

## 1. Why, and what V2 is

V1 is over and stays as it is: its one preregistered comparison showed no difference (p = 0.25), on labels that later proved wrong in 13 of 177 rows. V2 repeats the question on bills that nobody here has seen, with more bills, and with labels typed by people from an empty page.
**Nothing of the method is tuned for V2.** Reader, prompts, matching, list and thresholds are those frozen on 26 December. V2 is a replication, not a new system. It is never pooled with V1.

## 2. Bills

**Source.** "Medical Bills Dataset" by dhruvasingh on Kaggle, version 1, CC BY 4.0 (stated in the archive, `results/rigour/v2_source.json`): the source of the public benchmark and of the V1 bills. Real purchase bills of one chemist in one city.
**Which.** The benchmark's protocol draws 95 of the 275 bills of the `train` part with `random.Random(20261217)`. Repeating the draw gives a set that holds all 68 V1 bills. **The other 180 were never drawn.** Only their names have been read; the SHA-256 of the list of names is in `results/rigour/v2_source.json`.
**Order.** By the SHA-256 of `aushank V2 bills, 27 December 2026|` and the name: v2-001 to v2-180. Of the three turned copies in the archive, the one whose file name has the smallest SHA-256.
**Preparation** (`scripts/rigour/v2_pages.py`). Originals stay in memory. Pages are turned upright by plain OCR alone, masked by the frozen V1 rules, and boxes that the archive itself gives for tax numbers, phone numbers, names and addresses are painted white outside its box of the product table.

**Left out, each with its reason and number, by rules that need no reply of Patram:** pages without table headings that OCR can find, or that the masker drops; pages that the typists call no bill with products; bills whose lines (batch, expiry and amount) are all the same as those of a V1 bill, tuning bills included, or of an earlier V2 bill.
**Size.** All bills that are both labelled and read by Monday 28 December, 06:00 IST. Typing and reading both go in the fixed order, and nobody sees a result before both have ended, so the clock and not the outcome decides the number. **Under 100 bills no test is made**, only description.

## 3. Labels

Typed by people from the masked page: number of printed product lines first, then batch number, expiry and amount of each line (`scripts/rigour/v2_label_page.py`). **No draft is shown**, neither of OCR nor of Claude nor of Patram. V1 joined two drafts, and that is how rows came in twice.
Two typists work apart. Where they differ in the number of lines, a batch number, an expiry or readability, the bill is typed a third time, and that decides. How often the two agreed is published. If the second typist cannot finish, bills typed by one person count too; the result then also stands for the bills typed by two alone.
A batch number that nobody can read is no mock recall, but its line counts for completeness. The final labels are fingerprinted, committed and pushed **before** the scoring run.

## 4. Reading

Patram 1.5, revision `02bef1fe7f87ee19288aacca852a7314567e3d96`, **with 8-bit weights on a processor** (`serve/cpu_server.py`), greedy, one pass, the V1 questions word for word. Plain OCR as in V1. A failed call is asked again. Nobody opens the recording before the labels are final.
**What 8 bits change.** V1 used bf16 on a graphics card. On the 64 tuning bills the page reply was the same letter for letter on 57 (`results/rigour/v2_power.json`). With 8 bits exact matching on one look missed 12 of 159 there, with bf16 8 (`results/rigour/cpu8_tuning_so_far.json`; `results/gate/summary.json` on the branch `gpu-results`). So V2 says how the method does with these weights, for every rule alike, since all rules use the same replies. It is not a second estimate of the bf16 numbers.

## 5. Mock recalls and rules

As in V1 (`docs/TEST_PLAN.md`, sections 2 and 5): every printed line's true batch and expiry are put on a copy of the list, one at a time; a line that is let through or not shown is a miss, warned or not. Thresholds: those of V1, from its calibration bills, for every rule.

| Rule | Threshold | Role |
|---|---|---|
| The app (`lean`) | 1.1521 | ours |
| Patram, one look, exact match (`plain`) | 0 | test 1 |
| Patram, one look, one edit and expiry (`near_expiry`) | -0.874 | test 2, the primary rival of V1 |
| Patram's one look and plain OCR, record linkage (`fo_linkage`) | 4.0732 | test 3, the strongest simple rival that agent 5 found, named after V1 and before V2 (`BASELINE_FAIRNESS_AUDIT.md`, section 1) |
| near_or_unsure, disagree, ocr, ocr_part, fo_part | as in V1; fo_part -0.2224 | described |

## 6. Tests, in this order

Unit: the bill. A test says "fewer" only if the whole 95% interval of the difference in missed batches, from 4,000 resamplings of bills, lies below zero **and** an exact two-sided sign test over bills gives p below 0.05: the rule of V1.

1. The app against exact match on one look. Does the product as a whole add to the model? A weak opponent, and the text says so.
2. Only if 1 says "fewer": the app against one look with one edit and expiry. The primary question of V1.
3. Only if 2 says "fewer": the app against record linkage on one look and OCR.

The fixed order needs no adjustment. All three differences with their intervals are printed whatever the tests say, and so is every rule's number of eye checks beside its misses. The same differences resampled by supplier stand beside them and decide nothing.

**Chance to succeed, computed before** (`results/rigour/stats_power.json`, `replication_on_new_bills`): test 1 above 99 percent at the effect seen in V1 (about 95 at half of it with 180 bills). Test 2: 24 percent with 140 bills, 45 with 180. Test 3: V1 showed no difference at all, so none is expected. **"No difference shown" in test 2 is therefore the likelier outcome, and it will not be read as equality.**

## 7. Described, with intervals, always printed

- Missed batches per 100 lines for the app and every rule: the honest estimate of what remains, on clean labels.
- Eye checks per 100 innocent lines, and pages on which the app asks a person to count.
- Printed rows that Patram and the app do not show, and **how often the app says that the lines look complete when it shows fewer rows than the typists counted**. By number of rows (`row_counts_of_the_app`); the pairing by content (`rows`) stands beside it, but it cannot find a line again whose batch nobody could read.
- The plain rule "OCR has another number of rows than Patram", beside the app's arithmetic. It cannot see a row that OCR skips too.
- Pages whose straightened picture is under 112 pixels on one side. V1 showed that Patram takes them in as one small tile and can invent rows there (a private note). They are counted, not left out.
- All misses of the app, one by one.

## 8. Sentences

| Outcome | What is written |
|---|---|
| Test 1 "fewer" | "On N new real bills the app missed a of 100 listed batches, Patram's one look with exact match b." With the eye checks of both, and "8-bit weights on a processor" |
| Test 2 "fewer" | the same against the simple rule, as a confirmation on new bills |
| Test 2 not | "No difference to one allowed edit and the expiry was shown, on V1 or on V2." |
| Test 3 not reached or no difference | "A record-linkage rule on one look and plain OCR did as well." |
| The app misses more than a rule | said first |

V1's result keeps its place. V2 has its own heading, and every outcome is reported.

## 9. What V2 cannot show

Other shops, other cities, phone photos, Hindi or handwritten bills, or bf16 weights. The bills come from the same chemist as V1 and partly from the same suppliers; how many is printed. Masking hides part of the page. The typists are members of the team.

## 10. Order of work

1. This file, the scripts and the lock file are committed and pushed. The scoring script gives V1's numbers on V1's bills (`v2_score.py --check-v1`: 28, 14, 10 and, for the rival, 10 misses).
2. Pages are fetched and masked. The typing pages are made.
3. Patram reads. People type.
4. Labels final, fingerprint committed and pushed.
5. One scoring run. `v2_score.py` never overwrites its result.
