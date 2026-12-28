# V2, second analysis: which system deserves to be the product?

Preregistration, 27 December 2026. Written before Patram read a V2 page and before a typed label arrived. Binding with the commit of `V2_COMPARISON_LOCKS.json`. It stands **beside** the frozen protocol `V2_CONFIRMATION_PROTOCOL.md`, uses the same bills, replies and labels, changes nothing there, and is scored after it. The headline of V2 stays the first test of that protocol.

## 1. Why

The audit of V1 found a simple system that seemed to do as well as the V1 app with far less work for a person. V3 and V4 were meant to do better and, on bills already seen, did not (`docs/v3/V3_ERRATA.md`, `docs/v4/RESULT.md`). So the question on fresh bills is not "is our newest version best?" but "is the simplest one good enough, and what does it save?".

## 2. Systems, all on the same replies

| System | Reading | A line goes to a person when | The page has to be counted when |
|---|---|---|---|
| **Patram alone** | one look at the page | it holds no batch number; stop at the exact number on the list | never |
| **simple** | the same look and plain OCR | no number was read, or a listed number is one edit away from that of either reader **and** the expiry month agrees; a part of the OCR number counts | the sums do not agree **and** both readers have a different number of rows |
| V1 app | as frozen: more looks where V1 asks for them | V1's doubt rule | V1's arithmetic does not prove the page |
| V3 as shown | thin pages on a sheet | V3's verdicts | V3's account of the page |
| careful | as simple | record linkage | the sums do not agree |

Beside them, described only: **the V1 app with the page rule of simple**. It shows how much of the difference in work comes from that one rule.

Thresholds: V1's own for the app, from V1's 64 real tuning bills for simple (-0.2224) and careful (4.0732), V3's own. None is changed. **V4 is not scored:** it did not pass its criteria.
"Patram alone" is what somebody gets who takes the model's table and searches the list. It is a weak opponent on purpose: test 1 asks whether the code around Patram adds anything. The strong opponents stand in V2's own protocol.

## 3. Measures

- **Slip by unseen (false clear):** a printed line whose true batch is on the list is let through or not shown, and nothing points a person to it. A line that is not shown on a page that has to be counted is no slip: the person finds it.
- **Rows to look at (work):** lines sent to a person, and V3's open places; on a page that has to be counted, all printed rows once. The same count for every system, on the bill as it is, with the real list.
- **Pairing.** Printed and shown rows are paired by number, product, amount, serial number and expiry month. Typed labels hold no product, so the month matters. What is left over on both sides in the same number is paired in order. A row that stands on the screen twice, once from each reader, counts as pointed to when either line is flagged. These three points came from the independent audit and hold for every system.
- Lines whose batch number no person could read are no recall and count as printed rows.

## 4. Tests, in this order

Unit: the bill. "Fewer" needs both the 95% interval of the difference from 4,000 resamplings of bills below zero and an exact two-sided sign test over bills below 0.05. At least 100 bills, or no test.

1. **Slips by unseen, simple against Patram alone.**
2. Only if 1 says "fewer": **rows to look at, simple against the V1 app.** It may be called a saving only together with the slips of both. If simple lets more slip by than the app, that number comes first in the sentence.

**What test 2 is about, and what must be said with it.** An independent audit found before this freeze that the difference in work comes from the page rule alone: with the page rule of simple the app needs as few looks. And that rule has a blind spot. When one priced row was removed from both readings of a seen real bill, simple noticed 5 of 273 cases, V1's arithmetic all 200 that it was tried on (`results/audit/recompute_skipped.json`). So simple is cheap because it trusts that Patram and plain OCR do not skip the same row. On the 132 seen real bills that never happened; with 132 bills it could still happen on up to 3 in 100. Every sentence about the work that simple saves names this blind spot, and V2 reports on how many bills both readers show fewer rows than the typists counted.

Described, no verdict: V3 against simple and against the app; simple against careful; everything by supplier; slips and work for bills on which the two typists had agreed alone; thin pages. **Same review budget:** Patram alone with one edit and the expiry, simple, careful, the app and V3, each with its threshold moved after the fact as low as 1, 2, 3, 5, 10 and 20 rows for 100 allow, pages to count included. A system that needs more than the budget for counting pages alone has no figure there.

**Not tested: that simple is as safe as the app.** With about 330 lines and one slip or two on either side no test could show it. The text gives both counts and the interval of the difference, and never says "as safe".

**Expected** from the 67 seen test bills of V1 (`results/v3/v3_on_seen_bills.json`): on 68 bills with 162 batches Patram alone let 18 slip by at 3 rows to look at, simple 1 at 3, the app 1 at 27, the app with the page rule of simple 1 at 3, V3 2 of 161 at 41. The two tests should succeed if this carries over. For V3 no advantage is expected.

**Audit.** A second program by another agent, which shares no code with ours, was run on the 132 seen real bills. Of 659 comparisons of a bill and a system 655 agree in slips and looks, and all agree in slips. The four others are explained: three times the auditor counts a flagged line and the page that holds it, once we charge simple one look more (`results/audit/compare.json`, `scripts/audit/`).

## 5. What decides the product

The app of the submission follows this result: of Patram alone, simple, the V1 app and V3, the one with the fewest slips among those that ask for at most 5 rows of 100; at equal slips the one with less work. If V2 shows a bill on which both readers skip the same row, V1's arithmetic is offered as a stricter setting, and the text says what it costs. If V2 cannot be finished in time, the simple system goes in, on the strength of the seen bills, and the text says so.

## 6. Limits

As in V2's own protocol, section 9: one chemist, one city, masked scans, 8-bit weights. Besides: the bills left after the privacy gate have letterheads that a program could read, so their print may be better than the average.
