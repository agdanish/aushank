# Aushank: finding failed medicine batches on paper bills

Track 4, Built for Bharat. Patram 1.5 reads, plain code decides, a person has the last word. Open code.

**Problem.** Every month the regulator CDSCO lists medicine samples that failed a quality test: [305 for November 2026](https://ehealth.eletsonline.com/2026/12/cdsco-nsq-alert-november-2026/). Whoever keeps a medicine store then has to find the batch on the shelf. In Ujjain [37 of 56 pharmacies](https://www.jrnls.org/jppcm/13/2/368) in a survey had no digital billing or stock system. What every shop has is the wholesaler's bill, on which [Rule 65](https://indiankanoon.org/doc/147665881) of the Drugs Rules puts the batch number. Delhi now has chemists type batch, expiry and quantity from it into a [government portal](https://drugsmonitoring.delhi.gov.in/Uploads/66582effed584effaafc542b89503bef.pdf), for 13 controlled medicines ([where Aushank fits](IMPACT.md)).
That it goes wrong is known from hospital stores: in Kerala the national auditor counted [530 instances in 148 hospitals](https://www.niyamasabha.org/codes/15kla/session_13/English_PHIMHS_20.01.2025.pdf) in which stopped batches were still issued; the State disputed it, the auditor upheld it. We found no such count for shops. A batch number has no check digit: misread one character, and a failed medicine is reported as fine.

**Approach.** Patram 1.5 answers two questions about the photograph: the whole table, and the totals. Plain OCR reads the same page. Code compares both readings with 3,005 failed batches. A listed number on which the readers agree says STOP SALE. If only one says so, if a number is one character off with the same expiry month, or if none can be read, a person looks at the line and types the number of the pack. If the amounts do not add up and the readers show different numbers of rows, the person counts the lines. The answer is never "safe". Readings are kept, so the next list is checked against old bills.

**Result.**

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

**A correction in favour of plain OCR.** A filter of ours had dropped 13 of its rows. With every row it lets 85 slip by, not 93. Aushank still lets fewer slip by ([evaluation report](EVALUATION.md)).

**What Patram contributes.** It sees the page, so it knows which number belongs to which row.

<!-- fill:cord -->
On the public benchmark [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (official test part, 100 photographed receipts, 268 item rows, CC BY 4.0) Patram read 262 of 268 prices right in the right row, rows made from plain OCR 215. Even counting every price that stands anywhere in the OCR text, OCR reaches 233. Name and price together: 249 and 140.
<!-- /fill -->
Patram also showed 56 rows that are no item, mostly totals, the rows from OCR 39.
A small check on 28 synthetic GST invoices drawn by somebody else has no batch numbers in it: Patram read all 61 item names on three unknown layouts, plain OCR 59, but on 3 of 6 till receipts it returned nothing ([evaluation](EVALUATION.md), section 4).

**How we tested.** We drew the bills with a program, so the right answers are exact and no private data is involved; the price is that no figure here is a rate for real bills. Pages, code, thresholds and the order of the tests were fixed in a commit before a page was scored. Thresholds come from 60 other pages. "Fewer" needs a 95% interval below zero and an exact sign test over pages. A line that is sent to a person counts as found, which is the best case. Damage by blur, shadow, low light and screens, twelve kinds of difficulty and all intervals: [evaluation report](EVALUATION.md).

**What went wrong.** Where both readers make the same mistake, or skip the same line, the tool can be silent. Bad pictures hurt it badly.

<!-- fill:damage-short -->
On 216 simulated bad pictures of 24 invented bills Aushank let 127 of 1,539 batches slip by (8.3 of 100), although it asked for 399 lines. On the undamaged pictures of the same bills it let 0 of 171 slip by. Worst was strong blur: 44 of 171
<!-- /fill -->
([by kind of damage](EVALUATION.md)).

<!-- fill:structure -->
A stricter design, V3, checks every row of ink. On these bills it let 7 batches slip by where Aushank let 27 (as that test counts; 26 in the main test), and asked for 149 lines instead of 63
<!-- /fill -->
(registered, p < 0.0001). It does not ship: we had chosen before the test, and it hides a printed line now and then ([V3](v3/V3_ERRATA.md)). A fourth design failed. And with people:

<!-- fill:people -->
Two members of our team looked for failed batches on invented bills. **With the tool they named 4 and 1 of 10 rightly, by hand 9 and 7**, although they were faster (21.8 and 32.5 against 50.9 and 50.7 seconds a bill). Found afterwards: our test page showed the tool's lines without their numbers, and most of the wrong answers named the right line by its place in that table. But where the tool only said "check by eye", they named the batch on 1 of 4 bills. A question to a person is not yet a right answer.
<!-- /fill -->

We changed the app: each line carries its number, no press rules a warning out, a bill stays open until each flagged line is answered. Its Evidence Lab shows bills on which one reader, both, or Aushank itself fails, and what a new list finds on stored bills. Nobody has tested the new screen with people ([details](v3/WORKFLOW_DEFECT.md)).

**Cost.**

<!-- fill:cost-invented -->
On a rented NVIDIA A30 with bf16 weights (38.88 rupees an hour before tax), four requests at a time, the two questions that Aushank asks took a median of 20.9 seconds for an invented bill of about eleven lines (95th percentile 54.0). That is 9.0 pages a minute and **72 rupees for 1,000 pages**, worked out from the recorded times of 100 pages. Start-up, idle time, plain OCR and people are not in it. Short bills of two or three lines ran faster: 16.5 pages a minute, 39.2 rupees, measured on 16 pages.
<!-- /fill -->

<!-- fill:cost-total -->
**That is the price of reading, not of a service.** The same card rented for a whole day costs 933 rupees however little is read on it, so shops would have to share one. People come on top, and we have no price for them: 63 lines on 340 invented bills are 185 lines to check for 1,000 bills, and on simulated bad pictures 399 lines on 216 pictures are 1,847.
<!-- /fill -->

<!-- fill:precision-invented -->
**What fewer bits cost.** The same 56 invented bills (60 planned, 4 not read by the end fixed beforehand), read with bf16 weights on the A30 and with 8-bit weights on a processor: batch numbers right 634 and 638 of 674, expiry months 674 and 674 of 675, amounts 543 and 543 of 553. Slips with Aushank 3 and 4 of 674. Weights with 4 bits, and 8 bits on a graphics card, were not measured.
<!-- /fill -->

**Data and limits.** The evidence rests on invented bills, the public benchmark CORD v2 and public government lists ([every document, with source and licence](ELIGIBILITY.md)). We also studied masked public scans of real trade bills. The contest's rule does not settle whether they may be used, so we offer nothing from them as evidence. But they were less kind: 
<!-- fill:less-kind -->
there Patram alone with the tolerant rule let 6 of 254 batches slip by and Aushank 9, no difference shown, and both readers often made the same mistake
<!-- /fill -->
([disclosure](V2_RESULTS.md)). English print only; phone photographs only simulated. The government list is late and incomplete, and "no match" clears nothing. No shop uses the tool and no authority has approved it.

![The app: an invented bill with one marked line, both readings, and the question to the person](figures/app.jpg)

**Next.** Storekeepers with their own bills, counting what they have to look at and what they decide. Bills in Hindi and other scripts. Real phone photographs. Bills that firms give us with their permission.

**Disclosure.** Claude, an AI, wrote most of the code and did the audits. We tuned the questions and rules on 64 masked real bills. It reads nothing in the product.
