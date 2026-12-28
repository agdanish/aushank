# What each reader adds, asked again from the recordings

**Everything on this page is exploratory.** We asked these questions after the main test was scored, on the same 340 invented bills with 3,354 batch numbers. The registered result stays in `results/v3/eligible.json` and did not change. No model ran for this page. The bill is the unit of every interval, because the lines of one bill share a layout and a picture.

```
python scripts/lab_contribution.py --check      # computes everything again and compares it with results/lab/contribution.json, about two minutes
python reproduce.py lab_contribution            # the same, as a table
```

## Two readers, one line

| Batch number | Lines of 3,354 |
|---|---|
| both readers right | 2,834 |
| only Patram right | 254 |
| only plain OCR right | 147 |
| both wrong | 119 |

If the readers failed independently, 29.58 lines would be wrong in both. It is 119, so their errors go together. On 36 lines both give the *same* wrong number. Comparing readers cannot show that; 34 of these were still caught, by the tolerant search or because the bill has to be counted. All 26 batches that slip past Aushank are lines that both readers misread.

## What comparing them finds, and what it loses

| Against | Slips alone | Found again by Aushank | Missed by both | Newly missed by Aushank | Difference for 100 batches (95 percent) |
|---|---|---|---|---|---|
| Patram, tolerant: the best single reader here | 100 | 82 | 18 | 8 | -2.21 (-3.48 to -1.14) |
| Plain OCR, tolerant | 93 | 76 | 17 | 9 | -2.00 (-2.71 to -1.37) |
| Patram, exact | 257 | 232 | 25 | 1 | -6.89 (-8.83 to -5.16) |
| Plain OCR, exact | 342 | 324 | 18 | 8 | -9.42 (-11.28 to -7.72) |

- **It is not free.** Aushank sends a person to 63 lines that are in order, 18.5 for 100 bills. Patram alone with the same tolerance sends them to 25, plain OCR to 51. Of the 63 lines, 36 belong to 5 bills that have to be counted whole.
- **At the same work the order stays.** With every threshold moved until 2 lines of 100 are looked at: Aushank 25 slips, Patram 99, plain OCR 91. The thresholds were moved on these same bills. With 13 rows of plain OCR that our filter had dropped, plain OCR has 82.
- **A second reader can silence a question.** On 7 of the 9 batches that only Aushank misses against plain OCR, OCR had read no number and would have asked. Patram gave a wrong number there, and nobody was asked.
- **Leaving out one family of bills at a time** changes no verdict about slips. Against Patram the difference stays between -4.54 and -1.58, against plain OCR between -3.54 and -1.21. One verdict about work changes: without the dense bills Aushank no longer shows more work than Patram with exact search.

## Where it is weak

- **Patram is behind plain OCR on some pages.** On the 120 challenge bills Patram has 583 of 666 batch numbers right, plain OCR 626. On thin pictures of one to three rows it has 0 of 19, plain OCR 18. Where the maker stands beside the batch it has 43 of 66, plain OCR 62, because it joins the two.
- **Patram is ahead on dense bills** (1,631 against 1,544 of 1,746), on the handwritten font (114 against 98 of 139) and on carbon copies photographed with a phone (251 against 208 of 281).
- **Worst family: bad captures.** 4 of 58 batches slip, for every system alike. Aushank adds nothing there.
- **Most work: strong phone damage.** 36 of the 63 lines come from 26 such bills.
- The families are small. They show where to look and prove nothing alone.

Three failures, chosen by a rule and not by us (`worst` in the result file):

| Bill | Printed | Patram read | Plain OCR read |
|---|---|---|---|
| `v3l-100`, bad capture | `54M658` | `SAHA 54M658` | row missing |
| `test-0250`, open table | `8` | `ZENA 8` | `10'5` |
| `test-0263`, dense | `SL 401644` | `SK01644` | nothing |

## A list without these batches, and a list that arrives later

**Control.** None of the printed batches is on the official list of 3,005, so whatever is flagged is a false alarm. The rule of the product flags 28 of 3,400 lines: 1 STOP SALE, 27 CHECK BY EYE, 8 of them because no number could be read. The one STOP is a misread number that happens to be listed. The extra questions of the product touch 12 more lines. On 304 of 340 bills there is nothing to do.

**A new list.** For each bill one batch, chosen by a fingerprint, was added to the list. The stored readings were screened again, with 0 calls to a model. The batch was found on 336 of 340 bills, 291 times as STOP SALE and 45 times as CHECK BY EYE. One bill was to be counted anyway. **On 3 bills nobody is asked.** No open question disappeared, and 1 other line was newly flagged.

## What each benchmark establishes, and what it cannot

| Benchmark | It establishes | It cannot establish |
|---|---|---|
| Main test: 340 invented bills, registered | fewer batches slip by than with either reader alone, under rules fixed before | anything about real bills. We drew the pages, one batch at a time stands on the list, and the layouts are ours |
| Simulated damage: 216 pictures of 24 invented bills | how fast it gets worse: 127 of 1,539 batches slip on bad pictures, 44 of 171 with strong blur alone | the mix of damage in a shop. The camera is a program |
| Synthetic GST invoices made by others: 28 pages | that the reading runs on pages we did not draw. By the count fixed before, Patram had 6 whole rows of 88 and plain OCR 0. By name, counted afterwards, 72 and 59 | recognition of batch numbers: these invoices have none |
| CORD v2, public, 100 receipts | that Patram puts a price into the right row more often than rows made from plain OCR: 262 against 215 of 268 | medicine bills, batch numbers, Indian layouts |

No row of this table is a test in a pharmacy. Sources: `results/lab/contribution.json`, `results/v3/eligible.json`, `results/v3/robust.json`, `results/external/gst_invoices.json`, `results/v3/cord_baseline.json`, `results/audit/main_trace.json`.
