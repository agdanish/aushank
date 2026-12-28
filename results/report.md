# Results

Model: vllm:patram@02bef1fe7f87ee19288aacca852a7314567e3d96:bf16. Failed-batch lists: 3005 batches, January 2019 to November 2026; for the public bills of about 2020 to 2023, 7456 batches including expired ones. Budget: at most 3.0 of 100 innocent lines sent to a person.

Replies that held no usable table, by look: {'receipts/test': {'strips': 7}}. Replies cut off: 1. Requests refused by the server: 0.

Sets of the plan that this run left out: phone.

### The comparison fixed before the run: Real distributor bills, public set (CC BY 4.0), masked before any model saw them

68 pages, 172 lines. Failed batches missed per 100: Aushank, as the app runs it 5.81, Patram + fuzzy match + expiry 8.14, difference -2.33 (95% interval -5.7 to 0.0). Eye checks per 100 innocent lines: 2.82 and 2.26.

Aushank, as the app runs it against

| Rule | Difference in missed per 100 (95% interval) | Bills better / worse, exact p | p after Holm | The rule at our number of eye checks, its threshold picked after the fact | Verdict |
|---|---|---|---|---|---|
| Patram + fuzzy match + expiry | -2.33 (-5.7 to 0.0) | 3 / 0, p = 0.25 | not adjusted, it decides alone | 8.14 (ours 5.81) | no difference shown |
| Patram + fuzzy match + expiry, or token confidence | -4.07 (-8.39 to -1.03) | 5 / 0, p = 0.0625 | 0.3125 | 9.3 (ours 5.81) | no difference shown |
| Patram and plain OCR differ, or token confidence | -3.49 (-7.02 to -0.65) | 5 / 0, p = 0.0625 | 0.3125 | 14.83 (ours 5.81) | no difference shown |
| All looks + fuzzy match + expiry | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 1.0 | 26.16 (ours 5.81) | no difference shown |
| All looks + fuzzy match + expiry, or doubt | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 1.0 | 26.16 (ours 5.81) | no difference shown |
| All looks + fuzzy match + expiry, a part of the OCR number counts | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 1.0 | 26.16 (ours 5.81) | no difference shown |

Against "Patram + fuzzy match + expiry" no difference is shown (difference -2.33 per 100, 95% interval -5.7 to 0.0, exact p = 0.25).  
Against "Patram + fuzzy match + expiry, or token confidence" no difference is shown (difference -4.07 per 100, 95% interval -8.39 to -1.03, exact p = 0.0625, 0.3125 after Holm's adjustment for 5 rules).  
Against "Patram and plain OCR differ, or token confidence" no difference is shown (difference -3.49 per 100, 95% interval -7.02 to -0.65, exact p = 0.0625, 0.3125 after Holm's adjustment for 5 rules).  
Against "All looks + fuzzy match + expiry" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules).  
Against "All looks + fuzzy match + expiry, or doubt" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules).  
Against "All looks + fuzzy match + expiry, a part of the OCR number counts" no difference is shown (difference -0.58 per 100, 95% interval -1.99 to 0.0, exact p = 1.0, 1.0 after Holm's adjustment for 5 rules).  


The same with both rules sending exactly 3 of 100 innocent lines to a person, thresholds picked after the fact. It describes and decides nothing.

| Rule | Missed per 100, ours / the rule | Difference (95% interval) | Bills better / worse, exact p |
|---|---|---|---|
| Patram + fuzzy match + expiry | 5.81 / 8.14 | -2.33 (-5.7 to 0.0) | 3 / 0, p = 0.25 |
| Patram + fuzzy match + expiry, or token confidence | 5.81 / 9.3 | -3.49 (-7.64 to -0.56) | 4 / 0, p = 0.125 |
| Patram and plain OCR differ, or token confidence | 5.81 / 14.48 | -8.67 (-13.61 to -4.5) | 7 / 0, p = 0.0156 |
| All looks + fuzzy match + expiry | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |
| All looks + fuzzy match + expiry, or doubt | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |

Described, not decided, and added to the plan after the tuning bills had been read: against Patram, page straightened, exact match the difference is -10.47 per 100 (95% interval -16.54 to -5.39), 14 bills better and 0 worse (exact p = 0.0001). The app also marked 20.9 of 100 bills on which a person must count the lines; plain Patram never warns.

Resampled by supplier (52) instead of by page, the interval of this difference is -6.06 to 0.0; ours is better on 2 and worse on 0 of them, exact p = 0.5. This stands beside the comparison and decides nothing.

### Second analysis: the same comparison on invented bills

100 pages, 1113 lines, split `test`, thresholds from `calibration`. Failed batches missed per 100: Aushank, as the app runs it 0.27, Patram + fuzzy match + expiry 2.43. Eye checks per 100 innocent lines: 1.8 and 1.44.

Ours missed fewer failed batches than "Patram + fuzzy match + expiry" on invented bills (difference -2.16 per 100, 95% interval -4.28 to -0.56, exact p = 0.0215). We made these pages, and the interval holds for this generator only. It does not change the main comparison.

Resampled by layout (8) instead of by page, the interval of this difference is -13.64 to 0.23; ours is better on 2 and worse on 1 of them, exact p = 1.0. This stands beside the comparison and decides nothing.

### Public benchmark: real Indian pharmacy invoices, `blind`

68 bills, 125 labelled medicine lines, split `blind`. A line is right when name, strips and amount are right, by the benchmark's own rule.

| Reader | Input | Lines right of 125 | 95% interval | name, strips, amount right | Invented lines |
|---|---|---|---|---|---|
| Patram, one look | the picture | 105 | 94 to 114 | 117, 111, 111 | 10 |
| **Aushank, as the app runs it** | the picture | 105 | 94 to 114 | 117, 111, 111 | 13 |
| Patram, page as it arrived | the picture | 103 | 91 to 113 | 116, 109, 110 | 10 |
| Aushank, all looks | the picture | 102 | 90 to 112 | 117, 108, 110 | 27 |
| GLM-5.2 | OCR text | 81 | | | |
| Qwen3.5-397B | OCR text | 80 | | | |
| Plain OCR, our column rules | OCR text | 77 | 62 to 91 | 114, 84, 106 | 7 |
| DawaSaathi Reader 4B, tuned for this task | OCR text | 75 | | | |
| DeepSeek-V4.1-Flash | OCR text | 71 | | | |
| Gemma-4-31B | OCR text | 68 | | | |
| Gemma-4-26B-A4B | OCR text | 63 | | | |
| Qwen4-35B-A3B | OCR text | 48 | | | |
| Qwen3.5-4B, untuned | OCR text | 12 | | | |
| GLM-5.3-Flash | OCR text | 10 | | | |

Patram, one look, line by line: against GLM-5.2, 30 lines right only here and 6 only there (p = 0.0001); against Qwen3.5-397B, 31 lines right only here and 6 only there (p = 0.0); against DawaSaathi Reader 4B, tuned for this task, 35 lines right only here and 5 only there (p = 0.0).

Aushank, as the app runs it, line by line: against GLM-5.2, 30 lines right only here and 6 only there (p = 0.0001); against Qwen3.5-397B, 31 lines right only here and 6 only there (p = 0.0); against DawaSaathi Reader 4B, tuned for this task, 35 lines right only here and 5 only there (p = 0.0).

### Real distributor bills, public set (CC BY 4.0), masked before any model saw them

68 pages, 177 lines, split `blind`. Labels: checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away (68 pages).

| Method | Failed batches missed per 100 (95% interval) | of these, skipped lines on a page marked 'a line may be missing' | Pages marked so, per 100 | Pages with a miss | Eye checks per 100 innocent lines | Wrong stops per 100 innocent lines |
|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 19.77 (12.64 to 26.79) | 0.0 | never warns | 21 of 67 | 0.56 | 0.0 |
| Patram, page straightened, exact match | 16.28 (10.28 to 22.89) | 0.0 | never warns | 19 of 67 | 1.69 | 0.0 |
| Patram with its own abstention | 14.53 (8.64 to 20.93) | 0.0 | never warns | 17 of 67 | 1.69 | 0.0 |
| Patram + token confidence | 16.28 (10.28 to 22.89) | 0.0 | never warns | 19 of 67 | 2.82 | 0.0 |
| Patram + look-alike guard | 12.79 (7.18 to 18.44) | 0.0 | never warns | 16 of 67 | 1.69 | 0.0 |
| Patram + fuzzy match | 11.05 (5.52 to 16.77) | 0.0 | never warns | 12 of 67 | 2.26 | 0.0 |
| Patram + fuzzy match + expiry | 8.14 (3.61 to 13.41) | 0.0 | never warns | 10 of 67 | 2.26 | 0.0 |
| Patram + fuzzy match + expiry, or token confidence | 9.88 (4.97 to 15.38) | 0.0 | never warns | 12 of 67 | 1.69 | 0.0 |
| Patram + confusion-weighted edit distance + expiry | 9.3 (4.62 to 14.37) | 0.0 | never warns | 12 of 67 | 1.69 | 0.0 |
| Patram + weighted edit distance + expiry, or token confidence | 9.88 (4.97 to 15.38) | 0.0 | never warns | 12 of 67 | 1.69 | 0.0 |
| Patram + Fellegi-Sunter record linkage | 8.72 (4.05 to 14.06) | 0.0 | never warns | 11 of 67 | 2.82 | 0.0 |
| Patram and plain OCR differ, or token confidence | 9.3 (4.68 to 14.02) | 0.0 | never warns | 12 of 67 | 5.65 | 0.0 |
| Plain OCR + fuzzy match + expiry | 11.05 (5.96 to 16.56) | 0.0 | never warns | 15 of 67 | 2.26 | 0.0 |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 8.14 (3.61 to 13.48) | 0.0 | never warns | 11 of 67 | 0.56 | 0.0 |
| Doubt matching, page look only | 8.14 (3.61 to 13.41) | 0.0 | never warns | 10 of 67 | 1.69 | 0.0 |
| Aushank without the OCR witness | 5.81 (1.77 to 10.65) | 2.33 | 31.3 | 7 of 67 | 14.12 | 0.0 |
| Aushank without token probabilities | 5.81 (1.77 to 10.65) | 1.16 | 29.9 | 7 of 67 | 14.12 | 0.0 |
| All looks + fuzzy match + expiry | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 8 of 67 | 10.17 | 0.0 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 8 of 67 | 10.17 | 0.0 |
| All looks + fuzzy match + expiry, or doubt | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 8 of 67 | 10.17 | 0.0 |
| All looks + weighted edit distance + expiry, or doubt | 6.4 (2.34 to 11.35) | 1.16 | 29.9 | 8 of 67 | 10.17 | 0.0 |
| All looks + Fellegi-Sunter record linkage | 5.81 (1.77 to 10.65) | 1.16 | 29.9 | 7 of 67 | 12.43 | 0.0 |
| **Aushank, every bill read twice** | **5.81** (1.77 to 10.65) | 1.16 | 29.9 | 7 of 67 | 12.99 | 0.0 |
| **Aushank, as the app runs it** | **5.81** (1.77 to 10.65) | 1.16 | 20.9 | 7 of 67 | 2.82 | 0.0 |

Failed batches missed per 100 when every method sends the same number of innocent lines to a person. The number at the thresholds above differs from method to method.

| Method | 1 of 100 | 2 of 100 | 3 of 100 | 5 of 100 | 10 of 100 | Lines it always sends, per 100 | Lines not shown, per 100 | of these without a warning | Wrong stops per 100 look-alikes | Mean share of a bill's lines missed, at most (95%) | Looks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 19.77 | 19.77 | 19.77 | 19.77 | 19.77 | 0.56 | 5.81 | 5.81 | 0.0 | 27.12 | 1 look |
| Patram, page straightened, exact match | 16.76 | 16.28 | 16.28 | 16.28 | 16.28 | 1.69 | 7.56 | 7.56 | 0.0 | 25.3 | 1 look |
| Patram with its own abstention | 14.77 | 14.53 | 14.53 | 14.53 | 14.53 | 1.69 | 6.4 | 6.4 | 0.0 | 18.78 | 1 look |
| Patram + token confidence | 16.76 | 16.28 | 16.1 | 14.62 | 13.95 | 1.69 | 7.56 | 7.56 | 0.0 | 25.3 | 1 look |
| Patram + look-alike guard | 14.7 | 12.79 | 12.79 | 12.79 | 12.79 | 1.69 | 7.56 | 7.56 | 0.0 | 17.46 | 1 look |
| Patram + fuzzy match | 16.76 | 13.95 | 9.88 | 9.3 | 8.14 | 1.69 | 7.56 | 7.56 | 0.0 | 15.04 | 1 look |
| Patram + fuzzy match + expiry | 16.76 | 8.14 | 8.14 | 8.14 | 7.56 | 1.69 | 7.56 | 7.56 | 0.0 | 14.43 | 1 look |
| Patram + fuzzy match + expiry, or token confidence | 16.76 | 9.88 | 9.3 | 8.72 | 7.56 | 1.69 | 7.56 | 7.56 | 0.0 | 17.46 | 1 look |
| Patram + confusion-weighted edit distance + expiry | 16.76 | 9.3 | 9.3 | 8.14 | 8.14 | 1.69 | 7.56 | 7.56 | 0.0 | 17.46 | 1 look |
| Patram + weighted edit distance + expiry, or token confidence | 16.76 | 9.88 | 8.72 | 8.72 | 8.14 | 1.69 | 7.56 | 7.56 | 0.0 | 17.46 | 1 look |
| Patram + Fellegi-Sunter record linkage | 16.76 | 8.72 | 8.72 | 8.14 | 8.14 | 1.69 | 7.56 | 7.56 | 0.0 | 17.46 | 1 look |
| Patram and plain OCR differ, or token confidence | 18.39 | 16.44 | 14.48 | 10.57 | 9.3 | 5.65 | 5.23 | 5.23 | 0.0 | 16.06 | 1 look + OCR |
| Plain OCR + fuzzy match + expiry | 11.05 | 11.05 | 10.47 | 10.47 | 9.3 | 0.56 | 7.56 | 7.56 | 0.0 | 21.61 | no Patram |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 8.14 | 8.14 | 8.14 | 8.14 | 8.14 | 0.56 | 7.56 | 7.56 | 0.0 | 19.46 | no Patram |
| Doubt matching, page look only | 16.76 | 8.14 | 7.56 | 7.56 | 7.56 | 1.69 | 7.56 | 7.56 | 0.0 | 14.43 | 1 look |
| Aushank without the OCR witness | 11.05 | 11.05 | 11.05 | 11.05 | 11.05 | 12.99 | 5.23 | 2.91 | 0.0 | 9.22 | page + strips |
| Aushank without token probabilities | 8.14 | 8.14 | 8.14 | 8.14 | 8.14 | 12.43 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| All looks + fuzzy match + expiry | 26.16 | 26.16 | 26.16 | 26.16 | 11.98 | 9.6 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 26.16 | 26.16 | 26.16 | 26.16 | 11.98 | 9.6 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| All looks + fuzzy match + expiry, or doubt | 26.16 | 26.16 | 26.16 | 26.16 | 11.98 | 9.6 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| All looks + weighted edit distance + expiry, or doubt | 26.16 | 26.16 | 26.16 | 26.16 | 13.2 | 9.6 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| All looks + Fellegi-Sunter record linkage | 26.16 | 26.16 | 26.16 | 26.16 | 8.72 | 9.6 | 5.23 | 4.07 | 0.0 | 9.22 | all looks |
| Aushank, every bill read twice | 8.14 | 8.14 | 8.14 | 8.14 | 8.14 | 12.43 | 5.23 | 4.07 | 0.0 | 9.22 | page + strips + OCR |
| Aushank, as the app runs it | 8.14 | 8.14 | 5.81 | 5.23 | 5.23 | 2.82 | 5.23 | 4.07 | 0.0 | 9.22 | page + OCR, strips if needed |

Aushank, as the app runs it against

| Rule | Difference in missed per 100 (95% interval) | Bills better / worse, exact p | The rule at our number of eye checks, its threshold picked after the fact |
|---|---|---|---|
| Patram + fuzzy match + expiry | -2.33 (-5.7 to 0.0) | 3 / 0, p = 0.25 | 8.14 (ours 5.81) |
| Patram + fuzzy match + expiry, or token confidence | -4.07 (-8.39 to -1.03) | 5 / 0, p = 0.0625 | 9.3 (ours 5.81) |
| Patram and plain OCR differ, or token confidence | -3.49 (-7.02 to -0.65) | 5 / 0, p = 0.0625 | 14.83 (ours 5.81) |
| All looks + fuzzy match + expiry | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 26.16 (ours 5.81) |
| All looks + fuzzy match + expiry, or doubt | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 26.16 (ours 5.81) |
| All looks + fuzzy match + expiry, a part of the OCR number counts | -0.58 (-1.99 to 0.0) | 1 / 0, p = 1.0 | 26.16 (ours 5.81) |

These figures describe these pages. No verdict rests on them.

The same with both rules sending exactly 3 of 100 innocent lines to a person, thresholds picked after the fact. It describes and decides nothing.

| Rule | Missed per 100, ours / the rule | Difference (95% interval) | Bills better / worse, exact p |
|---|---|---|---|
| Patram + fuzzy match + expiry | 5.81 / 8.14 | -2.33 (-5.7 to 0.0) | 3 / 0, p = 0.25 |
| Patram + fuzzy match + expiry, or token confidence | 5.81 / 9.3 | -3.49 (-7.64 to -0.56) | 4 / 0, p = 0.125 |
| Patram and plain OCR differ, or token confidence | 5.81 / 14.48 | -8.67 (-13.61 to -4.5) | 7 / 0, p = 0.0156 |
| All looks + fuzzy match + expiry | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |
| All looks + fuzzy match + expiry, or doubt | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 5.81 / 26.16 | -20.35 (-28.81 to -13.38) | 25 / 0, p = 0.0 |

The same mock recalls if the list gave the batch number only, without expiry and product. Thresholds unchanged.

| Method | Missed per 100 (95% interval) |
|---|---|
| Patram + fuzzy match + expiry | 12.21 (6.41 to 18.28) |
| Plain OCR + fuzzy match + expiry | 12.21 (6.9 to 17.62) |
| Aushank, every bill read twice | 7.56 (3.01 to 12.44) |
| Aushank, as the app runs it | 7.56 (3.01 to 12.44) |

| Values read correctly, % | batch | expiry | lines found |
|---|---|---|---|
| Patram, page as it arrived | 79.65 | 93.68 | 92.66 |
| Patram, page straightened | 82.56 | 91.38 | 90.96 |
| Patram, strips | 81.4 | 87.36 | 88.14 |
| Plain OCR | 86.05 | 89.66 | 90.4 |
| Aushank | 87.79 | 93.68 | 93.22 |

| Is every printed row there? | Rows found, % | Pages with a skipped row | noticed | unnoticed | Complete pages | confirmed by arithmetic |
|---|---|---|---|---|---|---|
| Patram, one look | 90.96 | 11 | 5 | 6 | 57 | 39 |
| Aushank, all looks | 93.22 | 8 | 2 | 6 | 60 | 42 |
| Aushank, as the app runs it | 93.22 | 8 | 2 | 6 | 60 | 48 |

### Pages of the official failed-batch lists, printed and damaged; answers come from the PDF text layer

16 pages, 125 lines, split `test`. Labels: known exactly (16 pages).

| Method | Failed batches missed per 100 (95% interval) | of these, skipped lines on a page marked 'a line may be missing' | Pages marked so, per 100 | Pages with a miss | Eye checks per 100 innocent lines | Wrong stops per 100 innocent lines |
|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 4.0 (0.0 to 8.96) | 0.0 | never warns | 3 of 16 | 0.0 | 0.0 |
| Patram, page straightened, exact match | 1.6 (0.0 to 4.96) | 0.0 | never warns | 1 of 16 | 0.0 | 0.0 |
| Patram with its own abstention | 1.6 (0.0 to 4.96) | 0.0 | never warns | 1 of 16 | 27.59 | 0.0 |
| Patram + token confidence | 1.6 (0.0 to 4.96) | 0.0 | never warns | 1 of 16 | 0.0 | 0.0 |
| Patram + look-alike guard | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 0.0 | 0.0 |
| Patram + fuzzy match | 1.6 (0.0 to 4.96) | 0.0 | never warns | 1 of 16 | 0.0 | 0.0 |
| Patram + fuzzy match + expiry | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 0.0 | 0.0 |
| Patram + fuzzy match + expiry, or token confidence | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 1.15 | 0.0 |
| Patram + confusion-weighted edit distance + expiry | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 0.0 | 0.0 |
| Patram + weighted edit distance + expiry, or token confidence | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 0.0 | 0.0 |
| Patram + Fellegi-Sunter record linkage | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 1.15 | 0.0 |
| Patram and plain OCR differ, or token confidence | 1.6 (0.0 to 4.96) | 0.0 | never warns | 1 of 16 | 0.0 | 0.0 |
| Plain OCR + fuzzy match + expiry | 92.8 (77.69 to 100.0) | 0.0 | never warns | 15 of 16 | 4.6 | 0.0 |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 93.6 (80.17 to 100.0) | 0.0 | never warns | 16 of 16 | 0.0 | 0.0 |
| Doubt matching, page look only | 0.0 (0.0 to 21.44) | 0.0 | never warns | 0 of 16 | 0.0 | 0.0 |
| Aushank without the OCR witness | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 19.54 | 0.0 |
| Aushank without token probabilities | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 19.54 | 0.0 |
| All looks + fuzzy match + expiry | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 18.39 | 1.15 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 18.39 | 1.15 |
| All looks + fuzzy match + expiry, or doubt | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 18.39 | 1.15 |
| All looks + weighted edit distance + expiry, or doubt | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 18.39 | 1.15 |
| All looks + Fellegi-Sunter record linkage | 0.0 (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 18.39 | 1.15 |
| **Aushank, every bill read twice** | **0.0** (0.0 to 21.44) | 0.0 | 81.2 | 0 of 16 | 19.54 | 0.0 |
| **Aushank, as the app runs it** | **0.0** (0.0 to 21.44) | 0.0 | 68.8 | 0 of 16 | 16.09 | 0.0 |

Failed batches missed per 100 when every method sends the same number of innocent lines to a person. The number at the thresholds above differs from method to method.

| Method | 1 of 100 | 2 of 100 | 3 of 100 | 5 of 100 | 10 of 100 | Lines it always sends, per 100 | Lines not shown, per 100 | of these without a warning | Wrong stops per 100 look-alikes | Mean share of a bill's lines missed, at most (95%) | Looks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 4.0 | 4.0 | 4.0 | 4.0 | 4.0 | 0.0 | 0.0 | 0.0 | 0.0 | 20.76 | 1 look |
| Patram, page straightened, exact match | 1.6 | 1.6 | 1.6 | 1.6 | 1.6 | 0.0 | 0.0 | 0.0 | 0.0 | 19.09 | 1 look |
| Patram with its own abstention | 32.44 | 31.28 | 30.12 | 27.8 | 22.0 | 27.59 | 0.0 | 0.0 | 0.0 | 19.09 | 1 look |
| Patram + token confidence | 1.6 | 1.6 | 1.6 | 1.6 | 1.6 | 0.0 | 0.0 | 0.0 | 0.0 | 19.09 | 1 look |
| Patram + look-alike guard | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram + fuzzy match | 0.8 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 19.09 | 1 look |
| Patram + fuzzy match + expiry | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram + fuzzy match + expiry, or token confidence | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram + confusion-weighted edit distance + expiry | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram + weighted edit distance + expiry, or token confidence | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram + Fellegi-Sunter record linkage | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Patram and plain OCR differ, or token confidence | 1.6 | 1.6 | 1.6 | 1.6 | 1.6 | 0.0 | 0.0 | 0.0 | 0.0 | 19.09 | 1 look + OCR |
| Plain OCR + fuzzy match + expiry | 92.8 | 92.8 | 92.8 | 92.8 | 92.8 | 0.0 | 92.8 | 92.8 | 0.0 | 100.0 | no Patram |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 92.8 | 92.8 | 92.8 | 92.8 | 92.8 | 0.0 | 92.8 | 92.8 | 0.0 | 100.0 | no Patram |
| Doubt matching, page look only | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 17.81 | 1 look |
| Aushank without the OCR witness | 6.52 | 0.8 | 0.8 | 0.8 | 0.8 | 19.54 | 0.0 | 0.0 | 0.0 | 17.81 | page + strips |
| Aushank without token probabilities | 6.52 | 0.8 | 0.8 | 0.8 | 0.8 | 19.54 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| All looks + fuzzy match + expiry | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 18.39 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 18.39 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| All looks + fuzzy match + expiry, or doubt | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 18.39 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| All looks + weighted edit distance + expiry, or doubt | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 18.39 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| All looks + Fellegi-Sunter record linkage | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 18.39 | 0.0 | 0.0 | 0.0 | 17.81 | all looks |
| Aushank, every bill read twice | 6.52 | 0.8 | 0.8 | 0.8 | 0.8 | 19.54 | 0.0 | 0.0 | 0.0 | 17.81 | page + strips + OCR |
| Aushank, as the app runs it | 6.52 | 0.8 | 0.8 | 0.8 | 0.8 | 16.09 | 0.0 | 0.0 | 0.0 | 17.81 | page + OCR, strips if needed |

Aushank, as the app runs it against

| Rule | Difference in missed per 100 (95% interval) | Bills better / worse, exact p | The rule at our number of eye checks, its threshold picked after the fact |
|---|---|---|---|
| Patram + fuzzy match + expiry | 0.0 (0.0 to 0.0) | 0 / 0, p = 1.0 | 0.0 (ours 0.0) |
| Patram + fuzzy match + expiry, or token confidence | 0.0 (0.0 to 0.0) | 0 / 0, p = 1.0 | 0.0 (ours 0.0) |
| Patram and plain OCR differ, or token confidence | -1.6 (-5.17 to 0.0) | 1 / 0, p = 1.0 | 0.8 (ours 0.0) |
| All looks + fuzzy match + expiry | 0.0 (0.0 to 0.0) | 0 / 0, p = 1.0 | 2.4 (ours 0.0) |
| All looks + fuzzy match + expiry, or doubt | 0.0 (0.0 to 0.0) | 0 / 0, p = 1.0 | 2.4 (ours 0.0) |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.0 (0.0 to 0.0) | 0 / 0, p = 1.0 | 2.4 (ours 0.0) |

These figures describe these pages. No verdict rests on them.

The same with both rules sending exactly 3 of 100 innocent lines to a person, thresholds picked after the fact. It describes and decides nothing.

| Rule | Missed per 100, ours / the rule | Difference (95% interval) | Bills better / worse, exact p |
|---|---|---|---|
| Patram + fuzzy match + expiry | 0.8 / 0.0 | 0.8 (0.0 to 2.59) | 0 / 1, p = 1.0 |
| Patram + fuzzy match + expiry, or token confidence | 0.8 / 0.0 | 0.8 (0.0 to 2.59) | 0 / 1, p = 1.0 |
| Patram and plain OCR differ, or token confidence | 0.8 / 1.6 | -0.8 (-2.59 to 0.0) | 1 / 0, p = 1.0 |
| All looks + fuzzy match + expiry | 0.8 / 2.4 | -1.6 (-5.17 to 0.0) | 1 / 0, p = 1.0 |
| All looks + fuzzy match + expiry, or doubt | 0.8 / 2.4 | -1.6 (-5.17 to 0.0) | 1 / 0, p = 1.0 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.8 / 2.4 | -1.6 (-5.17 to 0.0) | 1 / 0, p = 1.0 |

| By damage | Pages | Lines | Missed per 100: ours | Patram + fuzzy match + expiry | Eye checks per 100: ours | Patram + fuzzy match + expiry |
|---|---|---|---|---|---|---|
| faded_scan | 4 | 32 | 0.0 | 0.0 | 16.67 | 0.0 |
| forwarded | 4 | 29 | 0.0 | 0.0 | 11.54 | 0.0 |
| photocopy | 4 | 32 | 0.0 | 0.0 | 10.53 | 0.0 |
| worn_scan | 4 | 32 | 0.0 | 0.0 | 27.78 | 0.0 |

The same mock recalls if the list gave the batch number only, without expiry and product. Thresholds unchanged.

| Method | Missed per 100 (95% interval) |
|---|---|
| Patram + fuzzy match + expiry | 1.6 (0.0 to 4.96) |
| Plain OCR + fuzzy match + expiry | 92.8 (77.69 to 100.0) |
| Aushank, every bill read twice | 0.0 (0.0 to 21.44) |
| Aushank, as the app runs it | 0.0 (0.0 to 21.44) |

| Values read correctly, % | product | batch | expiry | lines found |
|---|---|---|---|---|
| Patram, page as it arrived | 100.0 | 96.0 | 95.2 | 100.0 |
| Patram, page straightened | 100.0 | 98.4 | 96.0 | 100.0 |
| Patram, strips | 93.6 | 99.2 | 57.6 | 100.0 |
| Plain OCR | 1.6 | 5.6 | 6.4 | 7.2 |
| Aushank | 98.4 | 98.4 | 96.0 | 100.0 |

| Is every printed row there? | Rows found, % | Pages with a skipped row | noticed | unnoticed | Complete pages | confirmed by arithmetic |
|---|---|---|---|---|---|---|
| Patram, one look | 100.0 | 0 | 0 | 0 | 16 | 16 |
| Aushank, all looks | 100.0 | 0 | 0 | 0 | 16 | 3 |
| Aushank, as the app runs it | 100.0 | 0 | 0 | 0 | 16 | 5 |

### Invented bills, 8 layouts, 9 kinds of damage and a clean scan

100 pages, 1114 lines, split `test`. Labels: known exactly (100 pages).

| Method | Failed batches missed per 100 (95% interval) | of these, skipped lines on a page marked 'a line may be missing' | Pages marked so, per 100 | Pages with a miss | Eye checks per 100 innocent lines | Wrong stops per 100 innocent lines |
|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 12.76 (9.02 to 17.01) | 0.0 | never warns | 42 of 100 | 0.81 | 0.0 |
| Patram, page straightened, exact match | 6.47 (4.13 to 9.32) | 0.0 | never warns | 34 of 100 | 0.63 | 0.0 |
| Patram with its own abstention | 5.39 (3.29 to 7.97) | 0.0 | never warns | 27 of 100 | 15.08 | 0.0 |
| Patram + token confidence | 5.66 (3.5 to 8.35) | 0.0 | never warns | 30 of 100 | 1.8 | 0.0 |
| Patram + look-alike guard | 5.21 (2.97 to 7.96) | 0.0 | never warns | 26 of 100 | 0.63 | 0.0 |
| Patram + fuzzy match | 3.32 (1.61 to 5.63) | 0.0 | never warns | 18 of 100 | 2.24 | 0.0 |
| Patram + fuzzy match + expiry | 2.43 (0.74 to 4.65) | 0.0 | never warns | 9 of 100 | 1.44 | 0.0 |
| Patram + fuzzy match + expiry, or token confidence | 2.52 (0.96 to 4.64) | 0.0 | never warns | 11 of 100 | 2.15 | 0.0 |
| Patram + confusion-weighted edit distance + expiry | 2.25 (0.6 to 4.49) | 0.0 | never warns | 7 of 100 | 2.33 | 0.0 |
| Patram + weighted edit distance + expiry, or token confidence | 2.61 (1.03 to 4.68) | 0.0 | never warns | 12 of 100 | 2.24 | 0.0 |
| Patram + Fellegi-Sunter record linkage | 2.43 (0.74 to 4.65) | 0.0 | never warns | 9 of 100 | 0.9 | 0.0 |
| Patram and plain OCR differ, or token confidence | 2.25 (1.03 to 3.9) | 0.0 | never warns | 15 of 100 | 2.87 | 0.0 |
| Plain OCR + fuzzy match + expiry | 3.5 (2.02 to 5.11) | 0.0 | never warns | 23 of 100 | 1.97 | 0.09 |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 1.53 (0.76 to 2.48) | 0.0 | never warns | 14 of 100 | 2.15 | 0.09 |
| Doubt matching, page look only | 0.9 (0.09 to 2.21) | 0.0 | never warns | 4 of 100 | 1.62 | 0.0 |
| Aushank without the OCR witness | 0.45 (0.0 to 1.32) | 0.0 | 13.0 | 2 of 100 | 2.78 | 0.0 |
| Aushank without token probabilities | 0.27 (0.0 to 0.73) | 0.0 | 13.0 | 2 of 100 | 1.53 | 0.0 |
| All looks + fuzzy match + expiry | 0.9 (0.1 to 2.09) | 0.0 | 13.0 | 5 of 100 | 0.99 | 0.0 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.45 (0.08 to 0.96) | 0.0 | 13.0 | 4 of 100 | 1.08 | 0.0 |
| All looks + fuzzy match + expiry, or doubt | 0.72 (0.0 to 1.89) | 0.0 | 13.0 | 3 of 100 | 3.05 | 0.0 |
| All looks + weighted edit distance + expiry, or doubt | 0.72 (0.0 to 1.89) | 0.0 | 13.0 | 3 of 100 | 3.14 | 0.0 |
| All looks + Fellegi-Sunter record linkage | 0.81 (0.08 to 1.99) | 0.0 | 13.0 | 4 of 100 | 2.6 | 0.0 |
| **Aushank, every bill read twice** | **0.27** (0.0 to 0.73) | 0.0 | 13.0 | 2 of 100 | 2.06 | 0.0 |
| **Aushank, as the app runs it** | **0.27** (0.0 to 0.73) | 0.0 | 12.0 | 2 of 100 | 1.8 | 0.0 |

Failed batches missed per 100 when every method sends the same number of innocent lines to a person. The number at the thresholds above differs from method to method.

| Method | 1 of 100 | 2 of 100 | 3 of 100 | 5 of 100 | 10 of 100 | Lines it always sends, per 100 | Lines not shown, per 100 | of these without a warning | Wrong stops per 100 look-alikes | Mean share of a bill's lines missed, at most (95%) | Looks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Patram, page as it arrived, exact match | 12.76 | 12.76 | 12.76 | 12.76 | 12.76 | 0.81 | 0.45 | 0.45 | 0.0 | 17.18 | 1 look |
| Patram, page straightened, exact match | 6.47 | 6.47 | 6.47 | 6.47 | 6.47 | 0.63 | 0.0 | 0.0 | 0.0 | 11.79 | 1 look |
| Patram with its own abstention | 19.4 | 18.41 | 17.41 | 15.42 | 10.45 | 15.08 | 0.18 | 0.18 | 0.0 | 9.95 | 1 look |
| Patram + token confidence | 6.19 | 5.46 | 5.03 | 4.13 | 3.05 | 0.63 | 0.0 | 0.0 | 0.0 | 11.38 | 1 look |
| Patram + look-alike guard | 5.21 | 5.21 | 5.21 | 5.21 | 5.21 | 0.63 | 0.0 | 0.0 | 0.0 | 10.77 | 1 look |
| Patram + fuzzy match | 3.68 | 3.32 | 3.14 | 3.14 | 2.43 | 0.63 | 0.0 | 0.0 | 0.0 | 9.81 | 1 look |
| Patram + fuzzy match + expiry | 3.23 | 2.43 | 2.43 | 2.43 | 2.25 | 0.63 | 0.0 | 0.0 | 0.0 | 9.4 | 1 look |
| Patram + fuzzy match + expiry, or token confidence | 3.23 | 2.7 | 1.89 | 1.71 | 1.53 | 0.63 | 0.0 | 0.0 | 0.0 | 9.71 | 1 look |
| Patram + confusion-weighted edit distance + expiry | 3.23 | 2.61 | 2.25 | 2.25 | 2.16 | 0.63 | 0.0 | 0.0 | 0.0 | 9.4 | 1 look |
| Patram + weighted edit distance + expiry, or token confidence | 3.14 | 2.61 | 2.12 | 1.71 | 1.53 | 0.63 | 0.0 | 0.0 | 0.0 | 9.71 | 1 look |
| Patram + Fellegi-Sunter record linkage | 2.43 | 2.13 | 1.89 | 1.89 | 1.61 | 0.63 | 0.0 | 0.0 | 0.0 | 9.4 | 1 look |
| Patram and plain OCR differ, or token confidence | 4.95 | 2.52 | 2.25 | 1.91 | 1.89 | 1.26 | 0.0 | 0.0 | 0.0 | 6.58 | 1 look + OCR |
| Plain OCR + fuzzy match + expiry | 9.95 | 3.41 | 3.41 | 3.41 | 2.43 | 1.08 | 0.72 | 0.72 | 0.0 | 9.34 | no Patram |
| Plain OCR + fuzzy match + expiry, a part of the number counts | 9.95 | 1.53 | 1.44 | 1.44 | 1.35 | 1.08 | 0.72 | 0.72 | 0.0 | 5.87 | no Patram |
| Doubt matching, page look only | 0.99 | 0.81 | 0.54 | 0.54 | 0.45 | 0.63 | 0.0 | 0.0 | 0.0 | 5.8 | 1 look |
| Aushank without the OCR witness | 2.68 | 0.54 | 0.45 | 0.18 | 0.09 | 1.35 | 0.0 | 0.0 | 0.0 | 4.17 | page + strips |
| Aushank without token probabilities | 0.36 | 0.18 | 0.18 | 0.09 | 0.0 | 0.81 | 0.0 | 0.0 | 0.0 | 3.38 | all looks |
| All looks + fuzzy match + expiry | 0.9 | 0.9 | 0.9 | 0.9 | 0.8 | 0.18 | 0.0 | 0.0 | 0.0 | 5.86 | all looks |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.45 | 0.42 | 0.37 | 0.29 | 0.27 | 0.18 | 0.0 | 0.0 | 0.0 | 4.19 | all looks |
| All looks + fuzzy match + expiry, or doubt | 0.9 | 0.9 | 0.72 | 0.72 | 0.72 | 0.18 | 0.0 | 0.0 | 0.0 | 5.45 | all looks |
| All looks + weighted edit distance + expiry, or doubt | 0.9 | 0.81 | 0.72 | 0.72 | 0.72 | 0.18 | 0.0 | 0.0 | 0.0 | 5.45 | all looks |
| All looks + Fellegi-Sunter record linkage | 1.08 | 0.85 | 0.81 | 0.81 | 0.72 | 0.18 | 0.0 | 0.0 | 0.0 | 5.66 | all looks |
| Aushank, every bill read twice | 0.27 | 0.27 | 0.18 | 0.09 | 0.09 | 0.81 | 0.0 | 0.0 | 0.0 | 3.38 | page + strips + OCR |
| Aushank, as the app runs it | 0.27 | 0.27 | 0.18 | 0.18 | 0.09 | 0.81 | 0.0 | 0.0 | 0.0 | 3.38 | page + OCR, strips if needed |

Aushank, as the app runs it against

| Rule | Difference in missed per 100 (95% interval) | Bills better / worse, exact p | The rule at our number of eye checks, its threshold picked after the fact |
|---|---|---|---|
| Patram + fuzzy match + expiry | -2.16 (-4.28 to -0.56) | 9 / 1, p = 0.0215 | 2.43 (ours 0.27) |
| Patram + fuzzy match + expiry, or token confidence | -2.25 (-4.21 to -0.69) | 11 / 1, p = 0.0063 | 2.79 (ours 0.27) |
| Patram and plain OCR differ, or token confidence | -1.98 (-3.53 to -0.8) | 14 / 1, p = 0.001 | 2.61 (ours 0.27) |
| All looks + fuzzy match + expiry | -0.63 (-1.65 to 0.17) | 5 / 1, p = 0.2188 | 0.9 (ours 0.27) |
| All looks + fuzzy match + expiry, or doubt | -0.45 (-1.45 to 0.33) | 3 / 1, p = 0.625 | 0.9 (ours 0.27) |
| All looks + fuzzy match + expiry, a part of the OCR number counts | -0.18 (-0.68 to 0.34) | 4 / 1, p = 0.375 | 0.43 (ours 0.27) |

These figures describe these pages. No verdict rests on them.

The same with both rules sending exactly 3 of 100 innocent lines to a person, thresholds picked after the fact. It describes and decides nothing.

| Rule | Missed per 100, ours / the rule | Difference (95% interval) | Bills better / worse, exact p |
|---|---|---|---|
| Patram + fuzzy match + expiry | 0.18 / 2.43 | -2.25 (-4.33 to -0.7) | 9 / 1, p = 0.0215 |
| Patram + fuzzy match + expiry, or token confidence | 0.18 / 1.89 | -1.71 (-3.36 to -0.44) | 8 / 1, p = 0.0391 |
| Patram and plain OCR differ, or token confidence | 0.18 / 2.25 | -2.07 (-3.59 to -0.91) | 14 / 0, p = 0.0001 |
| All looks + fuzzy match + expiry | 0.18 / 0.9 | -0.72 (-1.72 to 0.0) | 5 / 1, p = 0.2188 |
| All looks + fuzzy match + expiry, or doubt | 0.18 / 0.72 | -0.54 (-1.5 to 0.09) | 3 / 1, p = 0.625 |
| All looks + fuzzy match + expiry, a part of the OCR number counts | 0.18 / 0.37 | -0.19 (-0.57 to 0.12) | 4 / 1, p = 0.375 |

| By layout | Pages | Lines | Missed per 100: ours | Patram + fuzzy match + expiry | Eye checks per 100: ours | Patram + fuzzy match + expiry |
|---|---|---|---|---|---|---|
| boxed | 13 | 52 | 0.0 | 0.0 | 0.0 | 0.0 |
| dense | 30 | 680 | 0.29 | 0.0 | 1.32 | 1.47 |
| dotmatrix | 4 | 42 | 0.0 | 0.0 | 2.38 | 0.0 |
| handwritten | 8 | 45 | 0.0 | 6.67 | 13.33 | 4.44 |
| open | 12 | 70 | 1.43 | 34.29 | 2.86 | 4.29 |
| reversed | 8 | 43 | 0.0 | 0.0 | 0.0 | 0.0 |
| ruled | 12 | 26 | 0.0 | 0.0 | 3.85 | 0.0 |
| voucher | 13 | 155 | 0.0 | 0.0 | 0.65 | 0.65 |

| By damage | Pages | Lines | Missed per 100: ours | Patram + fuzzy match + expiry | Eye checks per 100: ours | Patram + fuzzy match + expiry |
|---|---|---|---|---|---|---|
| blurred | 7 | 27 | 0.0 | 18.52 | 7.41 | 0.0 |
| carbon_phone | 11 | 144 | 1.39 | 3.47 | 2.78 | 3.47 |
| carbon_scan | 9 | 112 | 0.0 | 1.79 | 0.89 | 1.79 |
| clean_scan | 10 | 78 | 0.0 | 0.0 | 0.0 | 0.0 |
| faded_scan | 12 | 168 | 0.0 | 0.0 | 0.6 | 1.79 |
| forwarded | 14 | 165 | 0.61 | 3.64 | 2.41 | 0.6 |
| phone | 11 | 158 | 0.0 | 0.0 | 0.63 | 1.27 |
| phone_hard | 8 | 45 | 0.0 | 6.67 | 13.33 | 4.44 |
| photocopy | 3 | 40 | 0.0 | 0.0 | 0.0 | 2.5 |
| worn_scan | 15 | 176 | 0.0 | 3.41 | 0.57 | 0.0 |

The same mock recalls if the list gave the batch number only, without expiry and product. Thresholds unchanged.

| Method | Missed per 100 (95% interval) |
|---|---|
| Patram + fuzzy match + expiry | 3.77 (2.03 to 6.09) |
| Plain OCR + fuzzy match + expiry | 5.48 (3.6 to 7.41) |
| Aushank, every bill read twice | 0.27 (0.0 to 0.73) |
| Aushank, as the app runs it | 0.27 (0.0 to 0.73) |

| Values read correctly, % | product | batch | expiry | qty | amount | lines found |
|---|---|---|---|---|---|---|
| Patram, page as it arrived | 99.19 | 86.54 | 99.1 | 96.32 | 76.75 | 99.55 |
| Patram, page straightened | 99.82 | 93.0 | 99.91 | 99.28 | 78.99 | 100.0 |
| Patram, strips | 99.73 | 93.72 | 99.91 | 95.96 | 80.43 | 99.91 |
| Plain OCR | 97.04 | 89.14 | 98.29 | 82.94 | 81.6 | 99.28 |
| Aushank | 99.82 | 94.97 | 100.0 | 99.46 | 80.43 | 100.0 |

| Is every printed row there? | Rows found, % | Pages with a skipped row | noticed | unnoticed | Complete pages | confirmed by arithmetic |
|---|---|---|---|---|---|---|
| Patram, one look | 100.0 | 0 | 0 | 0 | 100 | 90 |
| Aushank, all looks | 100.0 | 0 | 0 | 0 | 100 | 87 |
| Aushank, as the app runs it | 100.0 | 0 | 0 | 0 | 100 | 88 |

### Where is the reading silently wrong, and what catches it: Real distributor bills, public set (CC BY 4.0), masked before any model saw them, split `blind`

Silently wrong: misread without a mark of the reader's own, or not shown at all. Risk: wrong values left per 100 values not flagged. Coverage: share of values not flagged. An empty value counts as flagged by every signal. 95% intervals by bill. The signals are described; only the one test below compares two of them.

**Patram, one look at the page**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 172 on 67 bills | 16.28 (10.12 to 22.81) | 15 | 13 | 2 | checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away |
| expiry | 174 on 68 bills | 8.62 (4.08 to 13.77) | 1 | 14 | 0 | checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away |
| name | 125 on 68 bills | 6.4 (1.43 to 13.16) | 3 | 5 | 0 | the invoice benchmark's published labels |
| strips | 125 on 68 bills | 8.8 (4.13 to 14.55) | 6 | 5 | 0 | the invoice benchmark's published labels |
| amount | 125 on 68 bills | 8.8 (4.0 to 14.42) | 6 | 5 | 0 | the invoice benchmark's published labels |

Patram, one look at the page, batch, 30 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 4.07 (0.0 to 10.24) | 4 of 30 | 13.33 (0.0 to 38.71) | 15.66 | 96.51 | nothing shown |
| Least certain token below 0.35 | 1.16 (0.0 to 3.92) | 2 of 30 | 6.67 (0.0 to 19.35) | 16.47 | 98.84 | nothing shown |
| Least certain token below 0.70 | 18.6 (13.43 to 24.66) | 10 of 30 | 33.33 (16.13 to 52.38) | 14.29 | 81.4 | nothing shown |
| Least certain token below 0.90 | 34.3 (27.68 to 41.67) | 12 of 30 | 40.0 (22.22 to 60.0) | 15.93 | 65.7 | nothing shown |
| Least certain token below 0.99 | 70.35 (64.85 to 76.54) | 16 of 30 | 53.33 (35.71 to 70.97) | 27.45 | 29.65 | nothing shown |
| Enlarged strips read something else, or only one of the two has it | 25.58 (14.13 to 42.11) | 13 of 30 | 43.33 (22.22 to 64.29) | 11.56 | 85.47 | nothing shown |
| Plain OCR reads something else, or only one of the two has it | 15.7 (8.38 to 25.29) | 16 of 30 | 53.33 (30.42 to 75.86) | 9.46 | 86.05 | yes |
| The page look alone does not prove the row count (whole page) | 29.07 (17.22 to 41.99) | 14 of 30 | 46.67 (25.0 to 68.97) | 13.11 | 70.93 | yes |
| Any of the first four, token limit 0.35 | 34.88 (20.9 to 54.12) | 17 of 30 | 56.67 (33.33 to 79.17) | 9.63 | 78.49 | yes |

Patram, one look at the page, expiry, 15 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 2.87 (0.0 to 6.67) | 2 of 15 | 13.33 (0.0 to 40.0) | 7.65 | 97.7 | nothing shown |
| Least certain token below 0.35 | 0.0 (0.0 to 5.54) | 0 of 15 | 0.0 (0.0 to 29.55) | 8.62 | 100.0 | nothing shown |
| Least certain token below 0.70 | 0.0 (0.0 to 5.54) | 0 of 15 | 0.0 (0.0 to 29.55) | 8.62 | 100.0 | nothing shown |
| Least certain token below 0.90 | 1.72 (0.0 to 4.08) | 1 of 15 | 6.67 (0.0 to 25.0) | 8.19 | 98.28 | nothing shown |
| Least certain token below 0.99 | 13.79 (8.44 to 20.11) | 1 of 15 | 6.67 (0.0 to 25.0) | 9.33 | 86.21 | nothing shown |
| Enlarged strips read something else, or only one of the two has it | 16.67 (6.28 to 31.93) | 3 of 15 | 20.0 (0.0 to 50.0) | 7.32 | 94.25 | nothing shown |
| Plain OCR reads something else, or only one of the two has it | 9.2 (3.66 to 17.37) | 5 of 15 | 33.33 (6.24 to 69.23) | 6.21 | 92.53 | nothing shown |
| The page look alone does not prove the row count (whole page) | 27.59 (15.87 to 40.14) | 6 of 15 | 40.0 (12.5 to 72.74) | 7.14 | 72.41 | nothing shown |
| Any of the first four, token limit 0.35 | 24.14 (10.93 to 42.01) | 5 of 15 | 33.33 (6.24 to 69.23) | 6.45 | 89.08 | nothing shown |

Patram, one look at the page, name, 8 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 2 | 2 | 0 of 8 |
| Least certain token below 0.35 | 2 | 0 | 0 of 8 |
| Least certain token below 0.70 | 27 | 0 | 1 of 8 |
| Least certain token below 0.90 | 54 | 0 | 1 of 8 |
| Least certain token below 0.99 | 101 | 0 | 2 of 8 |
| Enlarged strips read something else, or only one of the two has it | 6 | 20 | 1 of 8 |
| Plain OCR reads something else, or only one of the two has it | 9 | 5 | 1 of 8 |
| The page look alone does not prove the row count (whole page) | 37 | 0 | 7 of 8 |
| Any of the first four, token limit 0.35 | 16 | 27 | 1 of 8 |

Patram, one look at the page, strips, 11 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 3.2 (0.0 to 8.33) | 0 of 11 | 0.0 (0.0 to 31.95) | 8.94 | 98.4 | nothing shown |
| Least certain token below 0.35 | 0.0 (0.0 to 5.54) | 0 of 11 | 0.0 (0.0 to 31.95) | 8.8 | 100.0 | nothing shown |
| Least certain token below 0.70 | 7.2 (3.28 to 11.71) | 2 of 11 | 18.18 (0.0 to 50.0) | 7.76 | 92.8 | nothing shown |
| Least certain token below 0.90 | 12.0 (6.72 to 18.26) | 3 of 11 | 27.27 (0.0 to 60.0) | 7.27 | 88.0 | nothing shown |
| Least certain token below 0.99 | 38.4 (30.0 to 47.83) | 3 of 11 | 27.27 (0.0 to 60.0) | 10.39 | 61.6 | nothing shown |
| Enlarged strips read something else, or only one of the two has it | 31.2 (15.94 to 52.1) | 3 of 11 | 27.27 (0.0 to 60.0) | 7.55 | 84.8 | nothing shown |
| Plain OCR reads something else, or only one of the two has it | 36.8 (24.81 to 50.72) | 7 of 11 | 63.64 (30.77 to 100.0) | 4.76 | 67.2 | nothing shown |
| The page look alone does not prove the row count (whole page) | 29.6 (17.42 to 42.41) | 6 of 11 | 54.55 (20.0 to 83.37) | 5.68 | 70.4 | nothing shown |
| Any of the first four, token limit 0.35 | 63.2 (43.16 to 88.72) | 7 of 11 | 63.64 (30.77 to 100.0) | 5.48 | 58.4 | nothing shown |

Patram, one look at the page, amount, 11 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 3.2 (0.0 to 8.33) | 0 of 11 | 0.0 (0.0 to 31.95) | 8.94 | 98.4 | nothing shown |
| Least certain token below 0.35 | 0.8 (0.0 to 2.68) | 0 of 11 | 0.0 (0.0 to 31.95) | 8.87 | 99.2 | nothing shown |
| Least certain token below 0.70 | 8.8 (4.46 to 13.19) | 2 of 11 | 18.18 (0.0 to 45.47) | 7.89 | 91.2 | nothing shown |
| Least certain token below 0.90 | 16.0 (10.61 to 21.91) | 4 of 11 | 36.36 (9.09 to 71.43) | 6.67 | 84.0 | nothing shown |
| Least certain token below 0.99 | 40.0 (31.45 to 49.18) | 5 of 11 | 45.45 (15.36 to 80.0) | 8.0 | 60.0 | nothing shown |
| Enlarged strips read something else, or only one of the two has it | 28.8 (13.38 to 50.82) | 3 of 11 | 27.27 (0.0 to 58.33) | 7.34 | 87.2 | nothing shown |
| Plain OCR reads something else, or only one of the two has it | 12.0 (5.04 to 21.88) | 3 of 11 | 27.27 (0.0 to 57.14) | 6.96 | 92.0 | nothing shown |
| The page look alone does not prove the row count (whole page) | 29.6 (17.42 to 42.41) | 8 of 11 | 72.73 (40.0 to 100.0) | 3.41 | 70.4 | yes |
| Any of the first four, token limit 0.35 | 37.6 (18.98 to 62.62) | 4 of 11 | 36.36 (9.09 to 71.43) | 6.67 | 84.0 | nothing shown |

Our matcher needs a list, so it stands apart. With the true batch on the list, of these 28 silently wrong batch numbers "Aushank, as the app runs it" still stops or sends to a person 18 (2.82 eye checks per 100 innocent lines) and "Patram + fuzzy match + expiry" still stops or sends to a person 14 (2.26 eye checks per 100 innocent lines).

**The one test.** Plain OCR against Patram's token probability, at the same number of flagged values in each field: 32 and 17.0 of 75 wrong values caught (difference 20.0 points, 95% interval 3.64 to 39.4, exact p = 0.1796): no difference shown between the two.
On 10 bills plain OCR caught more, on 4 fewer. On name, strips and amount alone the difference is 4.0 values.

| Field | Wrong values | Values flagged by each | caught by plain OCR | by token probability |
|---|---|---|---|---|
| batch | 30 | 27 | 16 | 9.0 |
| expiry | 15 | 16 | 5 | 1.0 |
| name | 8 | 14 | 1 | 0.0 |
| strips | 11 | 46 | 7 | 3.0 |
| amount | 11 | 15 | 3 | 4.0 |

**Plain OCR**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 172 on 67 bills | 13.37 (8.09 to 19.11) | 10 | 13 | 1 | checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away |
| expiry | 174 on 68 bills | 9.77 (4.94 to 15.21) | 2 | 15 | 1 | checked by a person, who noticed 10 of 11 mistakes planted as a test; in an earlier round 0 of 11 were noticed, and its answers to rows on which both drafts agree were thrown away |
| name | 125 on 68 bills | 8.8 (3.4 to 15.56) | 0 | 11 | 0 | the invoice benchmark's published labels |
| strips | 125 on 68 bills | 16.0 (8.63 to 24.81) | 9 | 11 | 21 | the invoice benchmark's published labels |
| amount | 125 on 68 bills | 14.4 (7.8 to 21.88) | 7 | 11 | 1 | the invoice benchmark's published labels |

Plain OCR, batch, 24 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Least certain token below 0.35 | 0.58 (0.0 to 2.03) | 1 of 24 | 4.17 (0.0 to 13.64) | 13.45 | 99.42 | nothing shown |
| Least certain token below 0.70 | 0.58 (0.0 to 2.03) | 1 of 24 | 4.17 (0.0 to 13.64) | 13.45 | 99.42 | nothing shown |
| Least certain token below 0.90 | 1.74 (0.0 to 4.22) | 1 of 24 | 4.17 (0.0 to 13.64) | 13.61 | 98.26 | nothing shown |
| Least certain token below 0.99 | 17.44 (10.88 to 24.86) | 5 of 24 | 20.83 (5.88 to 38.46) | 13.38 | 82.56 | nothing shown |

### Where is the reading silently wrong, and what catches it: Pages of the official failed-batch lists, printed and damaged; answers come from the PDF text layer, split `test`

Silently wrong: misread without a mark of the reader's own, or not shown at all. Risk: wrong values left per 100 values not flagged. Coverage: share of values not flagged. An empty value counts as flagged by every signal. 95% intervals by bill. The signals are described; only the one test below compares two of them.

**Patram, one look at the page**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 125 on 16 bills | 1.6 (0.0 to 4.96) | 2 | 0 | 0 | known exactly |
| expiry | 125 on 16 bills | 4.0 (0.0 to 13.76) | 5 | 0 | 0 | known exactly |
| name | 125 on 16 bills | 0.0 (0.0 to 21.44) | 0 | 0 | 0 | known exactly |

Patram, one look at the page, batch, 2 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 40 | 1 | 0 of 2 |
| Least certain token below 0.35 | 0 | 0 | 0 of 2 |
| Least certain token below 0.70 | 7 | 0 | 0 of 2 |
| Least certain token below 0.90 | 12 | 0 | 1 of 2 |
| Least certain token below 0.99 | 41 | 0 | 1 of 2 |
| Enlarged strips read something else, or only one of the two has it | 1 | 20 | 1 of 2 |
| Plain OCR reads something else, or only one of the two has it | 116 | 0 | 0 of 2 |
| The page look alone does not prove the row count (whole page) | 0 | 0 | 0 of 2 |
| Any of the first four, token limit 0.35 | 117 | 21 | 1 of 2 |

Patram, one look at the page, expiry, 5 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 0 | 1 | 0 of 5 |
| Least certain token below 0.35 | 0 | 0 | 0 of 5 |
| Least certain token below 0.70 | 1 | 0 | 1 of 5 |
| Least certain token below 0.90 | 9 | 0 | 1 of 5 |
| Least certain token below 0.99 | 22 | 0 | 1 of 5 |
| Enlarged strips read something else, or only one of the two has it | 48 | 20 | 0 of 5 |
| Plain OCR reads something else, or only one of the two has it | 117 | 0 | 5 of 5 |
| The page look alone does not prove the row count (whole page) | 0 | 0 | 0 of 5 |
| Any of the first four, token limit 0.35 | 117 | 21 | 5 of 5 |

Patram, one look at the page, name, 0 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 0 | 1 | 0 of 0 |
| Least certain token below 0.35 | 4 | 0 | 0 of 0 |
| Least certain token below 0.70 | 41 | 0 | 0 of 0 |
| Least certain token below 0.90 | 69 | 0 | 0 of 0 |
| Least certain token below 0.99 | 103 | 0 | 0 of 0 |
| Enlarged strips read something else, or only one of the two has it | 1 | 20 | 0 of 0 |
| Plain OCR reads something else, or only one of the two has it | 117 | 0 | 0 of 0 |
| The page look alone does not prove the row count (whole page) | 0 | 0 | 0 of 0 |
| Any of the first four, token limit 0.35 | 118 | 21 | 0 of 0 |

Our matcher needs a list, so it stands apart. With the true batch on the list, of these 2 silently wrong batch numbers "Aushank, as the app runs it" still stops or sends to a person 2 (16.09 eye checks per 100 innocent lines) and "Patram + fuzzy match + expiry" still stops or sends to a person 2 (0.0 eye checks per 100 innocent lines).

The test of this analysis is made on the public bills alone. The same figures here describe. Plain OCR against Patram's token probability, at the same number of flagged values in each field: 5 and 7.0 of 7 wrong values caught (difference -28.57 points, 95% interval -100.0 to 0.0, exact p = 1.0).
On 0 bills plain OCR caught more, on 1 fewer. On name, strips and amount alone the difference is 0.0 values.

| Field | Wrong values | Values flagged by each | caught by plain OCR | by token probability |
|---|---|---|---|---|
| batch | 2 | 116 | 0 | 2.0 |
| expiry | 5 | 117 | 5 | 5.0 |
| name | 0 | 117 | 0 | 0.0 |

**Plain OCR**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 125 on 16 bills | 94.4 (82.64 to 100.0) | 2 | 116 | 0 | known exactly |
| expiry | 125 on 16 bills | 93.6 (80.17 to 100.0) | 1 | 116 | 0 | known exactly |
| name | 125 on 16 bills | 93.6 (80.17 to 100.0) | 1 | 116 | 0 | known exactly |

Plain OCR, batch, 118 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Least certain token below 0.35 | 0.0 (0.0 to 21.44) | 0 of 118 | 0.0 (0.0 to 21.44) | 94.4 | 100.0 | nothing shown |
| Least certain token below 0.70 | 0.0 (0.0 to 21.44) | 0 of 118 | 0.0 (0.0 to 21.44) | 94.4 | 100.0 | nothing shown |
| Least certain token below 0.90 | 0.0 (0.0 to 21.44) | 0 of 118 | 0.0 (0.0 to 21.44) | 94.4 | 100.0 | nothing shown |
| Least certain token below 0.99 | 2.4 (0.0 to 7.44) | 2 of 118 | 1.69 (0.0 to 6.0) | 95.08 | 97.6 | nothing shown |

### Where is the reading silently wrong, and what catches it: Invented bills, 8 layouts, 9 kinds of damage and a clean scan, split `test`

Silently wrong: misread without a mark of the reader's own, or not shown at all. Risk: wrong values left per 100 values not flagged. Coverage: share of values not flagged. An empty value counts as flagged by every signal. 95% intervals by bill. The signals are described; only the one test below compares two of them.

**Patram, one look at the page**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 1113 on 100 bills | 6.47 (4.13 to 9.32) | 72 | 0 | 6 | known exactly |
| expiry | 1114 on 100 bills | 0.09 (0.0 to 0.29) | 1 | 0 | 0 | known exactly |
| name | 1114 on 100 bills | 0.0 (0.0 to 3.81) | 0 | 0 | 0 | known exactly |
| strips | 1114 on 100 bills | 0.72 (0.09 to 1.7) | 8 | 0 | 0 | known exactly |
| amount | 1114 on 100 bills | 2.87 (0.96 to 5.45) | 32 | 0 | 200 | known exactly |

Patram, one look at the page, batch, 78 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 16.26 (8.5 to 25.44) | 28 of 78 | 35.9 (19.44 to 52.83) | 5.33 | 84.28 | yes |
| Least certain token below 0.35 | 1.89 (1.01 to 3.01) | 17 of 78 | 21.79 (12.5 to 33.79) | 5.59 | 98.11 | yes |
| Least certain token below 0.70 | 9.61 (7.16 to 12.83) | 43 of 78 | 55.13 (41.49 to 69.49) | 3.48 | 90.39 | yes |
| Least certain token below 0.90 | 19.23 (16.08 to 22.97) | 62 of 78 | 79.49 (68.42 to 90.2) | 1.78 | 80.77 | yes |
| Least certain token below 0.99 | 45.64 (40.89 to 50.76) | 71 of 78 | 91.03 (83.33 to 98.11) | 1.16 | 54.36 | yes |
| Enlarged strips read something else, or only one of the two has it | 6.92 (4.96 to 9.62) | 49 of 78 | 62.82 (48.72 to 79.66) | 2.79 | 93.53 | yes |
| Plain OCR reads something else, or only one of the two has it | 13.84 (10.4 to 18.12) | 64 of 78 | 82.05 (72.45 to 92.86) | 1.45 | 86.7 | yes |
| The page look alone does not prove the row count (whole page) | 7.37 (2.72 to 13.41) | 11 of 78 | 14.1 (4.3 to 28.77) | 6.5 | 92.63 | nothing shown |
| Any of the first four, token limit 0.35 | 27.67 (19.72 to 36.71) | 70 of 78 | 89.74 (83.33 to 96.05) | 0.97 | 73.85 | yes |

Patram, one look at the page, expiry, 1 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 6 | 6 | 0 of 1 |
| Least certain token below 0.35 | 0 | 0 | 0 of 1 |
| Least certain token below 0.70 | 0 | 0 | 0 of 1 |
| Least certain token below 0.90 | 2 | 0 | 1 of 1 |
| Least certain token below 0.99 | 13 | 0 | 1 of 1 |
| Enlarged strips read something else, or only one of the two has it | 6 | 5 | 1 of 1 |
| Plain OCR reads something else, or only one of the two has it | 25 | 6 | 1 of 1 |
| The page look alone does not prove the row count (whole page) | 77 | 0 | 1 of 1 |
| Any of the first four, token limit 0.35 | 32 | 17 | 1 of 1 |

Patram, one look at the page, name, 0 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 6 | 6 | 0 of 0 |
| Least certain token below 0.35 | 2 | 0 | 0 of 0 |
| Least certain token below 0.70 | 136 | 0 | 0 of 0 |
| Least certain token below 0.90 | 287 | 0 | 0 of 0 |
| Least certain token below 0.99 | 654 | 0 | 0 of 0 |
| Enlarged strips read something else, or only one of the two has it | 5 | 5 | 0 of 0 |
| Plain OCR reads something else, or only one of the two has it | 14 | 6 | 0 of 0 |
| The page look alone does not prove the row count (whole page) | 77 | 0 | 0 of 0 |
| Any of the first four, token limit 0.35 | 23 | 17 | 0 of 0 |

Patram, one look at the page, strips, 8 wrong values. Fewer than 10: counts only.

| Signal | Values flagged | Rows only the other look has | Wrong values caught |
|---|---|---|---|
| Patram's own marks and blanks, two requests | 6 | 6 | 0 of 8 |
| Least certain token below 0.35 | 2 | 0 | 1 of 8 |
| Least certain token below 0.70 | 15 | 0 | 3 of 8 |
| Least certain token below 0.90 | 26 | 0 | 3 of 8 |
| Least certain token below 0.99 | 105 | 0 | 3 of 8 |
| Enlarged strips read something else, or only one of the two has it | 53 | 5 | 6 of 8 |
| Plain OCR reads something else, or only one of the two has it | 200 | 6 | 8 of 8 |
| The page look alone does not prove the row count (whole page) | 77 | 0 | 0 of 8 |
| Any of the first four, token limit 0.35 | 232 | 17 | 8 of 8 |

Patram, one look at the page, amount, 232 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Patram's own marks and blanks, two requests | 18.76 (11.23 to 27.74) | 200 of 232 | 86.21 (72.86 to 95.29) | 3.51 | 81.78 | yes |
| Least certain token below 0.35 | 18.13 (10.62 to 26.95) | 200 of 232 | 86.21 (72.86 to 95.29) | 3.51 | 81.87 | yes |
| Least certain token below 0.70 | 19.48 (11.85 to 28.3) | 206 of 232 | 88.79 (77.21 to 96.65) | 2.9 | 80.52 | yes |
| Least certain token below 0.90 | 21.18 (13.69 to 29.67) | 208 of 232 | 89.66 (79.16 to 96.83) | 2.73 | 78.82 | yes |
| Least certain token below 0.99 | 26.75 (19.76 to 35.1) | 209 of 232 | 90.09 (80.13 to 96.9) | 2.82 | 73.25 | yes |
| Enlarged strips read something else, or only one of the two has it | 20.47 (12.87 to 29.54) | 218 of 232 | 93.97 (87.69 to 98.41) | 1.57 | 79.98 | yes |
| Plain OCR reads something else, or only one of the two has it | 21.81 (14.21 to 31.21) | 232 of 232 | 100.0 (87.51 to 100.0) | 0.0 | 78.73 | yes |
| The page look alone does not prove the row count (whole page) | 19.57 (11.9 to 28.62) | 201 of 232 | 86.64 (73.65 to 95.72) | 3.46 | 80.43 | yes |
| Any of the first four, token limit 0.35 | 23.52 (15.69 to 33.0) | 232 of 232 | 100.0 (87.51 to 100.0) | 0.0 | 78.01 | yes |

Our matcher needs a list, so it stands apart. With the true batch on the list, of these 72 silently wrong batch numbers "Aushank, as the app runs it" still stops or sends to a person 70 (1.8 eye checks per 100 innocent lines) and "Patram + fuzzy match + expiry" still stops or sends to a person 45 (1.44 eye checks per 100 innocent lines).

The test of this analysis is made on the public bills alone. The same figures here describe. Plain OCR against Patram's token probability, at the same number of flagged values in each field: 305 and 266.0 of 319 wrong values caught (difference 12.23 points, 95% interval 5.28 to 20.44, exact p = 0.0003).
On 21 bills plain OCR caught more, on 3 fewer. On name, strips and amount alone the difference is 28.0 values.

| Field | Wrong values | Values flagged by each | caught by plain OCR | by token probability |
|---|---|---|---|---|
| batch | 78 | 154 | 64 | 53.0 |
| expiry | 1 | 31 | 1 | 1.0 |
| name | 0 | 20 | 0 | 0.0 |
| strips | 8 | 206 | 8 | 3.0 |
| amount | 232 | 243 | 232 | 209.0 |

**Plain OCR**

| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |
|---|---|---|---|---|---|---|
| batch | 1113 on 100 bills | 9.88 (6.59 to 13.73) | 102 | 8 | 11 | known exactly |
| expiry | 1114 on 100 bills | 1.17 (0.44 to 2.19) | 5 | 8 | 6 | known exactly |
| name | 1114 on 100 bills | 0.81 (0.28 to 1.47) | 1 | 8 | 0 | known exactly |
| strips | 1114 on 100 bills | 1.17 (0.4 to 2.14) | 5 | 8 | 178 | known exactly |
| amount | 1114 on 100 bills | 0.72 (0.24 to 1.36) | 0 | 8 | 197 | known exactly |

Plain OCR, batch, 121 wrong values.

| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |
|---|---|---|---|---|---|---|
| Least certain token below 0.35 | 0.99 (0.39 to 1.69) | 11 of 121 | 9.09 (3.6 to 16.98) | 9.98 | 99.01 | yes |
| Least certain token below 0.70 | 0.99 (0.39 to 1.69) | 11 of 121 | 9.09 (3.6 to 16.98) | 9.98 | 99.01 | yes |
| Least certain token below 0.90 | 1.89 (0.91 to 3.06) | 20 of 121 | 16.53 (8.59 to 25.23) | 9.25 | 98.11 | yes |
| Least certain token below 0.99 | 10.69 (7.57 to 14.42) | 61 of 121 | 50.41 (38.09 to 63.3) | 6.04 | 89.31 | yes |

### CORD v2 test split, public benchmark of receipt photos (CC BY 4.0)

100 pages. Nothing was tuned on them.

| Is every printed row there? | Rows found, % | Pages with a skipped row | noticed | unnoticed | Complete pages | confirmed by arithmetic |
|---|---|---|---|---|---|---|
| Patram, one look | 98.51 | 3 | 3 | 0 | 97 | 47 |
| Aushank, all looks | 99.25 | 1 | 1 | 0 | 99 | 47 |
