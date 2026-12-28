# Evaluation report

All figures here rest on invented bills, a licensed public benchmark and public lists ([which documents, and why](ELIGIBILITY.md)). Invented means: drawn by our own program. No rate here is a rate for real bills.

**Four kinds of figures, never mixed.** *Registered*: rules, order and thresholds fixed in a commit before a page was scored, scored once. *Described*: same run, no test. *Exploratory*: looked at afterwards, or on pages seen before. *Changed afterwards*: engineering since, tested by program only.

## 1. What is measured

A bill line is a "failed batch" when its batch number is on the government's list. Such lines are rare, so each printed line in turn is put on a copy of the list with its true batch number and expiry: a mock recall.

- **Slip:** the line is let through, or is not shown, and nothing points a person to it.
- **Lines to check:** lines that the tool sends to a person, and all lines of a page that it asks a person to count.
- "Fewer" needs both: a 95% interval of the difference below zero (whole pages drawn again 4,000 times) and an exact two-sided sign test over pages below 0.05.

**Best case for the tool:** a line that is sent to a person counts as found. Section 7 shows why that is generous.

## 2. Registered test: 340 new invented bills

Protocol: [ELIGIBLE_PROTOCOL](v3/ELIGIBLE_PROTOCOL.md). 120 pages are made of twelve ways to fail and harder than daily work, 220 are everyday layouts, clean and damaged. Patram 1.5 with 8-bit weights on a processor. All thresholds from 60 other invented pages.

<!-- fill:main -->
We put every batch number of 340 new invented bills on the failed list, one at a time, and counted how often it goes through without anybody being asked. Nobody had seen these pages, and the rules were fixed before one was scored. **With the same tolerant search, plain OCR alone let 93 of 3,354 slip by, Patram alone 100, and both together in Aushank 26.** For that a person had to check 63 lines (1.88 of 100), against 51 and 25. Exploratory, with limits set afterwards so that each asks for 67 lines: 91, 99 and 25. Patram with a plain exact search let 257 slip by.
<!-- /fill -->

<!-- fill:main-table -->
| System | Failed batches that slip by, of 3354 | 95% interval, per 100 | Lines a person must check, of 3354 |
|---|---|---|---|
| Patram 1.5, exact search in the list | 257 | 5.81 to 9.8 | 9 |
| Patram 1.5, tolerant rule: one character may differ if the expiry agrees | 100 | 1.81 to 4.38 | 25 |
| Plain OCR, exact search | 342 | 8.37 to 12.13 | 31 |
| Plain OCR, tolerant rule | 93 | 2.05 to 3.59 | 51 |
| **Aushank:** Patram, plain OCR and rules | 26 | 0.4 to 1.23 | 63 |
<!-- /fill -->

**What was tested, and what ships.** Patram read these pages with 8-bit weights on a processor. The test takes its limit from invented pages; the limit that ships was set on real bills, and with it 28 slip by instead of 26, at the same 63 lines. The app also asks some questions that were added later and have no measured benefit: on 100 invented pages seen before, 56 more rows of 1,124 beside the 29 of the tested rules ([product](PRODUCT.md)).

<!-- fill:main-tests -->
**Registered tests, in this order.** (1) Aushank against Patram with an exact search: 26 and 257, difference -6.89 per 100, 95% interval -8.83 to -5.16, p < 0.0001: **fewer**. (2) Aushank against plain OCR with the tolerant rule: 26 and 93, difference -2.0 per 100, 95% interval -2.71 to -1.37, p < 0.0001: **fewer**. (3) Aushank against Patram with the tolerant rule: 26 and 100, difference -2.21 per 100, 95% interval -3.48 to -1.14, p < 0.0001: **fewer**. (4) Patram with the tolerant rule against plain OCR with the tolerant rule: 100 and 93, difference 0.21 per 100, 95% interval -1.09 to 1.62, p = 0.00248: **no difference shown** (the interval holds zero, and both are needed).
<!-- /fill -->

**Counted a second time.** A second program, which shares no scoring code with the first, counted the same 340 bills again (`scripts/audit/main_check.py`, `results/audit/recompute_main.json`). For Aushank it gives the same slips and the same lines to check on every bill: 26 and 63. All four verdicts are the same.
For the rivals it differs on a few bills: Patram exact 259 instead of 257 slips (one bill), Patram tolerant 101 instead of 100 (two bills), plain OCR exact 335 instead of 342 and tolerant 86 instead of 93 (the same seven bills). The registered figures stand. We traced every difference (`scripts/audit/main_trace.py`, `results/audit/main_trace.json`), and there are three causes:

1. **Our own code had dropped rows of plain OCR.** A filter for stray rows, made for the case that Patram is there too, also ran when OCR stood alone. On six bills it cost OCR 8 slips that OCR had not earned.
2. **Which printed line belongs to which line shown.** Where a reader invents rows or runs two together, the two programs pair them differently: one slip more for OCR, two for Patram.
3. **Whose warning counts.** On one bill a line was flagged because of another number on the list. The second program takes any flag as found, the first does not: one slip less for tolerant Patram.

**What the first cause means for the comparison.** We scored plain OCR once more with every row that it gave, by the first program (exploratory, after the registered test): 9 bills change, tolerant 85 slips at 52 lines instead of 93 at 51, exact 334 at 32 instead of 342 at 31. Aushank still lets fewer slip by: 26 against 85, difference -1.76 per 100 (95% interval -2.41 to -1.18). With at most 2 of 100 lines to check, OCR has 82 instead of 91, Aushank 25. So the registered figure was about a tenth too hard on plain OCR, and the finding holds.

Its first run had two mistakes of its own, which we found by comparing it with the first program and then corrected: that run is kept (`recompute_main_first.json`), and the program's head names both. The same AI wrote both programs, so this is a check of the counting and no outside review.

**The two parts apart**

<!-- fill:main-parts -->
| Pages | Batch numbers | Patram exact | Patram tolerant | OCR exact | OCR tolerant | Aushank |
|---|---|---|---|---|---|---|
| Twelve ways to fail: 120 pages | 666 | 78 / 5 | 61 / 11 | 32 / 8 | 22 / 12 | 10 / 10 |
| Everyday layouts, clean and damaged: 220 pages | 2688 | 179 / 4 | 39 / 14 | 310 / 23 | 71 / 39 | 16 / 53 |

Slips / lines to check.
<!-- /fill -->

**By kind of page**

<!-- fill:main-family -->
| Kind of page | Pages | Batch numbers | Patram exact | Patram tolerant | OCR exact | OCR tolerant | Aushank |
|---|---|---|---|---|---|---|---|
| boxed | 22 | 93 | 4 / 1 | 0 / 1 | 10 / 0 | 2 / 1 | 1 / 1 |
| capture | 10 | 58 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 |
| clean | 10 | 63 | 9 / 0 | 8 / 1 | 1 / 0 | 0 / 0 | 0 / 0 |
| dense | 79 | 1746 | 113 / 2 | 12 / 10 | 187 / 15 | 21 / 25 | 11 / 40 |
| dotmatrix | 24 | 248 | 7 / 0 | 1 / 1 | 29 / 3 | 7 / 5 | 0 / 0 |
| faint free | 10 | 59 | 1 / 0 | 0 / 1 | 7 / 0 | 6 / 0 | 0 / 0 |
| faint priced | 10 | 60 | 2 / 0 | 1 / 1 | 4 / 0 | 4 / 1 | 1 / 1 |
| free row | 10 | 52 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 1 | 0 / 0 |
| handwritten | 19 | 139 | 24 / 1 | 1 / 1 | 41 / 0 | 29 / 1 | 1 / 10 |
| hard codes | 10 | 52 | 11 / 0 | 4 / 1 | 1 / 3 | 0 / 3 | 2 / 0 |
| hidden fields | 10 | 64 | 7 / 0 | 3 / 0 | 2 / 3 | 2 / 4 | 3 / 1 |
| maker beside | 10 | 66 | 23 / 0 | 22 / 0 | 4 / 0 | 1 / 0 | 0 / 0 |
| open | 19 | 113 | 29 / 0 | 25 / 1 | 27 / 2 | 9 / 4 | 3 / 2 |
| repeated | 10 | 52 | 2 / 0 | 2 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| reversed | 19 | 135 | 0 / 0 | 0 / 0 | 7 / 0 | 2 / 0 | 0 / 0 |
| row damage | 10 | 66 | 2 / 3 | 0 / 3 | 5 / 2 | 3 / 3 | 0 / 2 |
| ruled | 24 | 47 | 1 / 0 | 0 / 0 | 2 / 3 | 0 / 3 | 0 / 0 |
| shared band | 10 | 55 | 0 / 0 | 0 / 0 | 2 / 0 | 2 / 0 | 0 / 0 |
| thin | 10 | 19 | 17 / 2 | 17 / 4 | 1 / 0 | 0 / 0 | 0 / 6 |
| voucher | 14 | 167 | 1 / 0 | 0 / 0 | 7 / 0 | 1 / 0 | 0 / 0 |

Slips / lines to check. Small groups: no comparison inside one row is a test.
<!-- /fill -->

**Where the gain comes from.** Against Patram with the tolerant rule it is concentrated: 61 of the 74 fewer slips are on three drawn kinds of page (maker beside, open, thin: 64 against 3). On the other 17 kinds it is 36 against 23. Against plain OCR with the tolerant rule it is the other way round: 10 against 3 on those three kinds, 83 against 23 on the others. So how much a shop would gain depends on what its bills look like, and we cannot say that.

**The same work for everybody**

<!-- fill:main-budget -->
| Lines to check, at most | Patram exact | Patram tolerant | OCR exact | OCR tolerant | Aushank |
|---|---|---|---|---|---|
| 1 of 100 | 257 | 99 | 342 | 119 | costs more |
| 2 of 100 | 257 | 99 | 342 | 91 | 25 |
| 3 of 100 | 257 | 99 | 342 | 86 | 22 |
| 5 of 100 | 257 | 86 | 342 | 85 | 22 |
| 10 of 100 | 257 | 85 | 342 | 70 | 20 |

Slips when each system's limit is moved afterwards as low as the work allows. Exploratory.
<!-- /fill -->

**Asked afterwards, exploratory.** Which slips of one reader the comparison finds again and which it adds, bill by bill; leaving out one family of bills at a time; a list that holds none of these batches; and a new list for stored readings, where 336 of 340 batches were found and nobody was asked on 3: [CONTRIBUTION](CONTRIBUTION.md).

**The design that we dropped.** V3, with a check of every row of ink, had its own registered test on the same pages:

<!-- fill:v3 -->
V3 adds a check of every row of ink. On 340 invented pages kept for the test (3354 batch numbers) it let 7 slip by unseen and Aushank 27: fewer, difference -0.6 per 100, 95% interval -0.93 to -0.3, exact p < 0.0001. It asks for more: 149 lines for a person against 63. With as many lines for both, 7 and 21: fewer. The scorer that we had frozen gives 3 and 27, but it does not see the lines that V3 hides ([errata](v3/V3_ERRATA.md)). Both scorers say fewer, as the rule fixed before asks. V3 does not ship: which system ships was decided before this test, and we change nothing after it. On masked real bills, which are no evidence here, V3 asked for many more lines ([disclosure](V2_RESULTS.md)).
<!-- /fill -->

## 3. What each reader reads right

<!-- fill:main-fields -->
| Read right, of 100 | Patram 1.5 | Plain OCR |
|---|---|---|
| Batch number, every character | 92.07 | 88.88 |
| Expiry month | 99.13 | 97.22 |
| Amount | 97.05 | 98.75 |
| All three on the line | 89.92 | 87.33 |
<!-- /fill -->

<!-- fill:main-errors -->
**Mistakes that both make.** Patram had 266 batch numbers wrong and plain OCR 373; 119 of them on the same lines, where 29.58 would be expected if the mistakes were unrelated. On 36 lines both gave the same wrong number. Two readers that agree can both be wrong, and then the tool can be silent.
<!-- /fill -->

On the 100 invented test pages of the first evaluation, seen before, read with bf16 weights:

<!-- fill:seen-table -->
| System | Slips, of 1113 | Lines to check, of 1114 |
|---|---|---|
| Patram, exact | 72 | 7 |
| Patram, tolerant | 27 | 16 |
| Plain OCR, exact | 112 | 12 |
| Plain OCR, tolerant | 20 | 24 |
| Aushank | 6 | 25 |
| Our first app | 3 | 114 |
<!-- /fill -->

## 4. Public benchmark: CORD v2

<!-- fill:cord-more -->
| CORD v2, of 268 rows | Patram 1.5, one look | Rows made from plain OCR | Upper limit for OCR |
|---|---|---|---|
| Price right | 97.76% (95.42 to 99.59) | 80.22% (69.26 to 90.0) | 86.94% |
| Name right | 92.91% | 52.24% | |
| Name and price right | 92.91% | 52.24% | |
| Rows shown that are no item | 56 | 39 | |

By receipt Patram has more whole rows right on 50 and fewer on 2 (p < 0.0001). Described afterwards, not registered. The OCR program was made while looking at these receipts, which favours OCR. Patram's 56 extra rows are mostly totals and payments, set aside by code in our experiments. On 3 receipts Patram left out a printed row; the sums gave it away on 3 of them. CORD holds no batch numbers, so it tests reading and the check of sums, not the search in the list.
<!-- /fill -->

**Why this one.** We looked for a public benchmark with medicine bills and batch numbers under a licence and with permission that we can show. We found one with medicine bills. It is made of scans of real trade bills, so it is withheld. Others do not fit: [TEST_PLAN](TEST_PLAN.md), section 3.

### A small outside check: invoices drawn by somebody else

Supplementary, never added to the main test, and **no evidence about batch numbers: these invoices print none.** 28 pages of a [synthetic set of Indian GST invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices) (CC BY 4.0), fixed by a rule before Patram read one ([rules](EXTERNAL_PROTOCOL.md)). Patram with 8-bit weights on a processor, prompts of the product unchanged. All 28 pages were read, no call failed.

**The count fixed before came out near zero for both:** whole rows right, Patram 6 of 88, plain OCR 0 of 88, on 24 English pages. Better on 2 pages, worse on none (p = 0.5). Two reasons, found afterwards: the product takes the last column of money, which is a tax on these invoices, and the pairing drops a row whose amount differs. **So on an invoice whose last column is a tax, the amount that Aushank shows is the wrong one.**

Counted again by name, for both readers alike (added afterwards, a description and no test):

| | Rows | Name right, Patram | Name right, rows from plain OCR | Quantity right, Patram | Quantity right, plain OCR |
|---|---|---|---|---|---|
| Three layouts across the page, 18 pages | 61 | 61 | 59 | 48 | 48 |
| Thermal receipts, 6 pages | 27 | 11 | 0 | 6 | 0 |
| All English pages, 24 | 88 | 72 | 59 | 54 | 48 |
| clean, 8 | 24 | 16 | 10 | 11 | 9 |
| scanned, 8 | 25 | 22 | 21 | 17 | 15 |
| photographed, 8 | 39 | 34 | 28 | 26 | 24 |
| Pages with Hindi, 4 | 15 | 12 | 6 | 12 | 6 |

- **Unknown layouts across the page are no problem for the names.** There Patram and plain OCR are level.
- **Patram returned no row at all on 3 of the 6 thermal receipts,** 16 rows. The app asked for a count on all six.
- Clean pages look worse than photographs only because a long thermal receipt fell among them. With 8 pages each, the levels cannot be compared.
- **Names in Hindi:** Patram 12 of 15, plain OCR 6. Four pages.
- The program that makes rows from OCR words was written for medicine bills, so it is at a disadvantage. Somewhere in the OCR text stand 82 of the 88 names.
- **It showed a gap in the product.** Of 73 lines the app showed on the English pages, 45 said NO MATCH without a question, although no batch number is printed: both readers had put the tax code in its place. A new question asks when the headings hold none for a batch (`no_column`, [PRODUCT](PRODUCT.md)). It was made on these pages.
- Patram's two questions took a median of 83.8 seconds for a page, 126.9 at most. Other programs ran on the same processor, so these times are too long rather than too short. Plain OCR: 4.7.

Source: `results/external/gst_invoices.json`, again with `python scripts/external_gst.py fetch` and `score --check`.

## 5. Bad pictures

<!-- fill:damage -->
**Coverage.** 257 of 264 simulated pictures of 24 invented bills were read before the end that had been fixed. By the protocol only kinds of damage count of which all 24 bills were read: 9 of 10. Read in part and not counted: sent through a messenger (mild), 17 of 24. The order was fixed before: undamaged, then the strong kinds, then the mild ones. So what is missing is the milder damage, and the total over the damaged pictures leans to the hard side. The bills themselves are hard cases on purpose.

On the 216 damaged pictures that count (1539 batch numbers, each bill several times) Aushank let 127 slip by and asked for 399 lines; undamaged the same bills gave 0 of 171 and 0 lines. V3 let 33 slip by and asked for 930, undamaged 0 and 2.

**Registered, by bill.** V3 against Aushank, slips: 33 and 127, 95% interval -8.13 to -4.14 per 100, p < 0.0001: **fewer**. With as many lines to check for both: 33 and 70, p = 0.05737: **no difference shown**. So V3 gains on bad pictures mostly by asking more often.

| Damage | Pictures read | Batch numbers | Aushank | V3 | Two readers, every sum checked |
|---|---|---|---|---|---|
| undamaged | 24 of 24 | 171 | 0 / 0 | 0 / 2 | 0 / 6 |
| held by hand, askew (strong) | 24 of 24 | 171 | 21 / 116 | 6 / 177 | 17 / 150 |
| photographed from a screen (strong) | 24 of 24 | 171 | 18 / 42 | 1 / 132 | 9 / 147 |
| low light and shadow (strong) | 24 of 24 | 171 | 2 / 10 | 2 / 19 | 0 / 60 |
| blur (strong) | 24 of 24 | 171 | 44 / 127 | 13 / 242 | 35 / 171 |
| sent through a messenger (strong) | 24 of 24 | 171 | 26 / 19 | 5 / 155 | 16 / 148 |
| held by hand, askew (mild) | 24 of 24 | 171 | 14 / 59 | 6 / 146 | 10 / 128 |
| photographed from a screen (mild) | 24 of 24 | 171 | 1 / 13 | 0 / 8 | 0 / 63 |
| low light and shadow (mild) | 24 of 24 | 171 | 1 / 1 | 0 / 3 | 0 / 31 |
| blur (mild) | 24 of 24 | 171 | 0 / 12 | 0 / 48 | 0 / 79 |
| sent through a messenger (mild), **not whole, not counted** | 17 of 24 | 95 | 1 / 1 | 1 / 2 | 0 / 13 |

Slips / lines to check. The unit of the test is the bill, so there are 24 units, not hundreds.
<!-- /fill -->

<!-- fill:blur-warning -->
**Does the app notice?** It has one warning about the picture itself, "This photo is blurred", with a limit from 25 December that was not changed. It came on 24 of 24 strongly blurred pictures, where 44 of the 127 slips are, on none of the 24 undamaged ones and on none of the 340 bills of the main test. On the pictures of the other 83 slips (askew, screen, messenger, low light) it said nothing. The warning asks for a better photograph; it does not make the slips fewer by itself. Looked at after the scoring.
<!-- /fill -->

Protocol: [ROBUST_PROTOCOL](v3/ROBUST_PROTOCOL.md). The damage is made by a program. No camera, no light and no paper took part.

## 6. Speed, cost, fewer bits

<!-- fill:cost-invented -->
On a rented NVIDIA A30 with bf16 weights (38.88 rupees an hour before tax), four requests at a time, the two questions that Aushank asks took a median of 20.9 seconds for an invented bill of about eleven lines (95th percentile 54.0). That is 9.0 pages a minute and **72 rupees for 1,000 pages**, worked out from the recorded times of 100 pages. Start-up, idle time, plain OCR and people are not in it. Short bills of two or three lines ran faster: 16.5 pages a minute, 39.2 rupees, measured on 16 pages.
<!-- /fill -->

<!-- fill:cost-total -->
**That is the price of reading, not of a service.** The same card rented for a whole day costs 933 rupees however little is read on it, so shops would have to share one. People come on top, and we have no price for them: 63 lines on 340 invented bills are 185 lines to check for 1,000 bills, and on simulated bad pictures 399 lines on 216 pictures are 1,847.
<!-- /fill -->

<!-- fill:precision-invented -->
**What fewer bits cost.** The same 56 invented bills (60 planned, 4 not read by the end fixed beforehand), read with bf16 weights on the A30 and with 8-bit weights on a processor: batch numbers right 634 and 638 of 674, expiry months 674 and 674 of 675, amounts 543 and 543 of 553. Slips with Aushank 3 and 4 of 674. Weights with 4 bits, and 8 bits on a graphics card, were not measured.
<!-- /fill -->

<!-- fill:precision-coverage -->
**Coverage.** Planned were 60 pages, read were 56. The other 4 were not read before the end that had been fixed beforehand, 28 December, 12:30 IST, and are left out. The order was fixed before the first page, so no reply decided what is missing. On 25 of the 56 pages both replies are the same letter for letter. 8 bits minus bf16, by page: batch numbers right 0.59 per 100 (95% interval -0.63 to 2.58), slips with Aushank 0.15 per 100 (-0.72 to 0.89). A description of a few pages, not a test: no difference shown does not mean that there is none. The bf16 replies had been seen before.
<!-- /fill -->

Not in these prices: tax, storage, starting the machine, idle time, plain OCR, and the person who checks lines.

## 7. With people

<!-- fill:timing -->
Two members of our team, not chemists, looked for listed batches on 40 invented bills, half by hand with a search box and half with the tool. **By the rule fixed before, they named fewer listed batches rightly with the tool: 4 of 10 and 1 of 10, against 9 of 10 and 7 of 10 by hand.** False alarms: 2 and 0 with the tool, 1 and 3 by hand. With the tool they needed a median of 21.8 and 32.5 seconds a bill, by hand 50.9 and 50.7. Over pairs of bills the time ratio was 0.547 (95% interval 0.316 to 0.945, p = 0.051, 19 pairs) and 0.663 (95% interval 0.412 to 1.179, p = 0.16709, 20 pairs), so neither person alone shows a saving beyond doubt.
<!-- /fill -->

<!-- fill:timing-why -->
*Found afterwards:* our test page put flagged rows on top without a line number, and asked for a line number. 12 of the 15 answers scored as wrong name the right row of that table. Counted so, the two found 8 and 9 of 10. This excuses the persons, not our page. A second point stays: they named the batch on all 16 bills where the tool said STOP SALE, but only on 1 of 4 where it said CHECK BY EYE. A question to a person is not yet a right answer, and our count of batches that slip by assumes that it is.
<!-- /fill -->

The page was changed since ([what and why](v3/WORKFLOW_DEFECT.md)). Nobody has tested the new one, so nothing is claimed for it.

## 8. What this evaluation cannot say

- How often a real bill goes wrong. We made the pages, so their mistakes are the ones that we thought of.
- Anything about photographs by phone, handwriting beyond our two drawn kinds, or scripts other than Latin.
- That a second reader makes the answer safe. Where both make the same mistake, the tool can be silent.
- On masked real bills, which we do not offer as evidence, adding OCR to Patram showed no gain over Patram with a tolerant rule ([disclosure](V2_RESULTS.md)).
