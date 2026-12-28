# The timing test: a fault of our test page, and a failure between person and tool

27 December 2026, 23:05 IST. Written after the result was seen. The registered result stands and is not scored anew: `results/v3/workflow_ready.json`, scored once in commit 36e52c8.

## The registered result
Two members of our team, 40 invented bills, 39 done by the first person. In the texts for the public the same figures stand in one sentence.

| | First person, by hand | with the tool | Second person, by hand | with the tool |
|---|---|---|---|---|
| Listed batches named rightly | 9 of 10 | **4 of 10** | 7 of 10 | **1 of 10** |
| False alarms | 1 | 2 | 3 | 0 |
| Median seconds a bill | 50.9 | 21.8 | 50.7 | 32.5 |
| Time ratio, tool to hand | | 0.547 (0.316 to 0.945), p = 0.051 | | 0.663 (0.412 to 1.179), p = 0.167 |

**With the tool both named fewer listed batches rightly.** That is the result.

## The fault of the test page
The page put the flagged rows of the tool on top and gave them no line number. The buttons below asked "Line 1, Line 2 ...", counted on the paper. So "Line 1" could mean the first line of the bill or the first row of the table. We built the page, tested that it runs, and did not see this.

**Exploratory count, found afterwards** (`results/v3/workflow_described.json`): of the 15 answers scored as wrong with the tool, 12 name the table row that held the listed batch. Counted so, the persons found 8 of 10 and 9 of 10. This reading of the answers was made after seeing them, and it favours the tool. It explains; it is no result. It may also flatter the seconds: pressing "Line 1" is quicker than finding the line on the paper.

## The failure that the fault does not explain
On 4 bills the tool had marked the listed batch only with CHECK BY EYE. The persons named it on **1 of 4**. On the 16 bills with STOP SALE they named it on all 16. Twice a person also named a batch that differs from the listed one in one sign.

So a question to a person was no protection. **Our main measure of V1, V2 and V3 takes a listed batch as found when a person is asked to look. It is a best case**: it says what the tool puts before a person, not what the person then does. We treat this as a critical failure of the design, not of the persons. Four bills and two persons cannot give a rate.

## What we changed in the app afterwards
| Before | Now |
|---|---|
| "Line 3" could be the row on the screen when no number was read | the number of the bill is shown only if both readers gave it or it fits the others; otherwise "Row 3 of 5 as read", with the medicines above and below |
| one press, "I have looked" or "not the listed batch", closed a question | the person types the number of the pack, twice if it would clear the line. The app compares |
| one typing mistake could clear a STOP SALE | the same rule holds there |
| a near match could be waved through | after the typed number, the difference to the listed one is shown and has to be answered |
| no way to say "I cannot check this now" | there is one. The bill stays NOT COMPLETE |
| answers of the earlier screen | they close nothing any more |

While testing this on the bills of the timing test we found that the app itself would have shown a wrong line number: Patram had numbered lines 3, 4 and 5 of one bill as 1, 2 and 12. That is why one reader alone is not enough.

Checked by program: `tests/test_product_verification.py` (misleading order, ignored warnings, ambiguous matches, premature clearance, and the 40 bills of the timing test from recorded replies), `tests/test_product_failures.py`.

## An attack on the changed app, the same night
Another agent of the same AI had one task: get a false all-clear out of the app. It found nine ways, all reproduced on invented bills, and two wrong line numbers. Our own tests of the evening had passed with all of them in place.

| Way | Closed by |
|---|---|
| a listed number on a row that only plain OCR saw was no line, and a count finished the page | such a row has to be answered like a line |
| an added line with a listed number could be taken away with one press | it can only be corrected, by a number typed twice |
| a listed number typed in other signs, with something behind it, or in a text that was too long, was not recognised | digits of other scripts are read, other letters and long texts are refused, a listed number inside the typed one is a question |
| a near number was closed when the expiry was typed once, or had been misread | in this last check the expiry clears nothing |
| "it is not the listed batch" also held for the next number typed, and for a new list | the answer belongs to the typed number and to every listed batch shown beside it |
| an added near number was asked once only | twice, as everywhere |
| one press that arrived two times counted as two | the second time has to come later |
| after an answer in one place, another card still said that all was answered | all cards of a bill are drawn anew |
| the front page said that no line was waiting while a bill was open | it is counted from the bills as they stand |
| a line number from an unbroken count of Patram alone, or from a column of quantities | such a number is not shown as the number of the bill |

The same agent then attacked the fixes. Five ways survived in other forms, and one was new: a typed STOP could be taken back with one press; two look-alike signs, signs such as ? that were dropped, and short listed numbers got past the check; the box for typing a number was not as strict; a third near batch on a new list was not asked about; the page above was not drawn anew after a check of the stored bills; a row that turned out to be no medicine filled a gap in the count. These are closed as well. A third round found one race (two people answering one line at the same moment) and four small gaps; they are closed too. A search over short sequences of calls, complete up to three calls and sampled at four, found no page that became complete without a number typed twice or a confirmed listed batch. A typed number is now compared with every listed one with look-alikes counted as equal, so a flagged line is asked about rather too often.

`tests/test_product_verification.py` holds a test for each way of both rounds. What stays open: reading one of the invented sample bills again drops the answers given on it. A person can type a number that is not on the pack, two times. A count lower than the rows on the screen finishes a page. A listed number in the column of the medicine names is not found; that is the frozen rule. And when both readers make the same mistake, no question is asked at all.

## What is not known
**Nobody has used the new screen in a test.** We do not claim that people now answer better, that fewer failed batches slip by, or that the work takes less time. Typing numbers takes longer than a press, so the seconds above do not hold for the new screen. The tests show that the program refuses to close a bill, not that a person types what the pack says. The frozen system `product/simple.py`, its thresholds and every scored result are unchanged.

## Since then

On 28 December the whole screen was made anew ([PRODUCT](../PRODUCT.md), point 11). The answers, the two times and the open bill work as described above; the browser checks and the app tests ran again. The new screen has not been tested with people either, so the result of the timing test stands and no gain is claimed.
