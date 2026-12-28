# V4 did not pass, and does not meet unseen bills

27 December 2026, 11:50 IST. Judged by `ENTRY_CRITERIA.md`, committed (5c1b568) before a figure of V4 had been read. Figures: `results/v4/dev.json`, `report`. All pages were seen before.

V4 keeps V3's reading and repairs two things: no line that a reader gave disappears, and "there may be room for another row" needs a second witness.

| Pages, seen before | simple: slips, looks | V3 as shown | V4 |
|---|---|---|---|
| real test bills of V1 that passed the privacy gate, 38 bills, 89 rows | 1, 0 | 1, 22 | 2, 13 |
| invented test pages, 100 pages, 1,114 rows | 6, 27 | 0, 50 | 0, 40 |

| Criterion | V4 | |
|---|---|---|
| 3. no more slips than simple on the real bills | 2 against 1 as first counted. The independent audit showed that both were a fault of the scorer; it counts 0 for V4 on all 67 bills | met after the audit |
| 4. at most 5 looks for 100 rows on the real bills | 14.6 on the 38, 19 on the 67 | **failed** |
| 5. the same in a second program | not the same: the two slips above | failed |

The table uses 38 bills and not the 67 that the criteria name, because its author worked only with bills that had passed the privacy gate. For all 67 bills the criterion allows 8 looks. The audit counts 31 for V4 there, 19 for 100 rows.

**What it means.** On clean invented pages the account of the page adds safety: 0 slips against 6. On real scans it asks for looks that find nothing, because stamps, masks and uneven spacing look like missing rows. The simple cross-check, "do Patram and plain OCR have the same number of rows?", costs almost nothing there. More structure did not help on real paper.

V4 stays in the repository as an attempt. It is not frozen, not in the product and not scored on V2.
