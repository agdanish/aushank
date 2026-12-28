# What we use of Patram 1.5, and what each part is worth

BharatGen names what Patram 1.5 can do: give structured data, find and read one part of a page, follow instructions while reading ("OCR 3.0"), and hold back where it cannot read ([model page](https://huggingface.co/bharatgenai/Patram1.5-7B), read on 24 December 2026). For each we say where it is used, what we measured and what failed. Every question is in `src/aushank/prompts.py`.

**Three kinds of evidence.** *Registered*: rules fixed before the pages were scored, 340 new invented bills. *Described*: the same run or a public benchmark, no test. *Exploratory*: 100 invented pages that we had seen before. All bills are drawn by our program.

| Ability | Where Aushank uses it | Measured | Kind | In the product? |
|---|---|---|---|---|
| **Structured extraction:** the whole table as JSON, six fields a row | question 1, on every bill | right in every character: 3,088 of 3,354 batch numbers, plain OCR 2,981. Expiry month 3,320 of 3,349, amounts 2,958 of 3,048 | described | yes |
| **Which value belongs to which row** | the same question | public benchmark CORD v2: price in the right row on 262 of 268, rows made from plain OCR 215 | described | yes |
| **Region request:** only the part below the table | question 2: totals and number of items | on 3 receipts of CORD v2 Patram left out a row; the sums showed all 3 | described | yes |
| **Controlled reading:** columns named, "copy every letter and digit exactly", "never skip a row", "do not read total rows", null for what is not there | both questions | not measured apart from the rest | none | yes |
| **Element parsing:** boxes of headings and rows | first app: cuts the table into enlarged strips. Only the height is used | see the next row | none | first app only |
| **Second look at an enlarged strip** | first app | of 1,108 lines 1,033 were right in the first look and 1,042 in the strip: 30 mended, 21 spoiled | exploratory | first app only |
| **Targeted rereading:** a doubtful batch number, sign by sign | first app | of 234 doubtful numbers 165 were right in the first look and 139 in this one: 26 mended, 52 spoiled | exploratory | first app only |
| **Abstention:** "mark anything you cannot read clearly" | first app; also run alone as a rival | marked 27 of 86 wrong batch numbers and 139 of 1,021 right ones | exploratory | first app only |

Sources: `results/v3/eligible.json`, `results/v3/cord_baseline.json`, `results/summary.json`, `results/v3/patram_abilities.json` (made by `scripts/v3/patram_abilities.py` from recorded replies).

## What we learned

**Patram alone is not enough, and neither is OCR.** With the same tolerant search Patram alone let 100 of 3,354 failed batches slip by and plain OCR alone 93. No difference was shown between them. Both together let 26 slip by (registered). On 254 lines only Patram had the batch number right, on 147 only OCR.

**Patram's marks of doubt did not do the job alone.** As a method by itself, Patram with its marks missed 5.39 of 100 batches and sent 15.08 of 100 lines to a person. Patram without them, but with a tolerant search, missed 2.43 and sent 1.44. So the product takes its doubt from two readers that differ. This is one kind of page and one wording of the request, not a verdict on the ability.

**A second reading may add doubt. It should not remove any.** Asked sign by sign, Patram spoiled twice as many right numbers as it mended wrong ones. But on 107 lines it gave another number than the first look, and on 55 of these the first look was wrong. So a different second answer is a reason to ask a person, and no reason to replace the first.

**Why the product has no rereading.** We looked at it again on the last day. The first app has it (`python app/server.py --system v1`): on the 100 seen pages it let 3 of 1,113 slip by where the product let 6, and sent 114 lines to a person where the product sent 25. A new version would have come without a fair test. So the product stays as it was tested.

## Where Patram failed

- **Short bills in wide pictures.** On ten pages with one to three lines, Patram alone lost 17 of 19 batch numbers. Plain OCR read them, and Aushank let none slip by, but asked for 6 lines. On a white sheet Patram stopped inventing rows on 20 such development pages.
- **The cell beside it.** 62 of its 266 wrong batch numbers were the true number with other text stuck on.
- **Look-alike characters.** 61 of the 266.
- **Together with OCR.** On 119 lines both were wrong, on 36 of them with the same number. Comparing the two shows nothing there. 34 of the 36 were still caught, by the tolerant comparison with the list or because the bill had to be counted ([analysis](CONTRIBUTION.md), exploratory).

## Not used

Questions about a page in words, hiding of private details, several pages in one request, and answers in another language are abilities that the product does not need. We measured none of them.
