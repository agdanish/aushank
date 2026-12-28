# V3: a fault found after its freeze and before its result

27 December 2026, 11:30 IST. Written while Patram was still reading the locked pages. No locked or reserved page had been scored or looked at. Nothing in the frozen files is changed.

## 1. V3 hides printed lines, and its scorer does not see it

V3 leaves out a line that Patram gave when neither ink nor plain OCR stands behind it (`v3/pipeline.py`, `not_on_paper`). The frozen scorer means to leave out the same lines, but it looks for them in another copy of the reading and finds none (`scripts/v3/v3_score.py`, the set `ghosts`). So `v3_score.py` measures a V3 that shows every line. The V3 that a person would use shows fewer.

On the 60 challenge pages for development V3 hides 9 lines. **All 9 are printed.** On one page, v3d-034, it hides all four lines and still says that the page is accounted for, without a question. That is a silent all-clear on a bill that nobody saw: the kind of failure V3 was built to prevent.

| Development pages, 324 lines | Slips by unseen | Rows to look at |
|---|---|---|
| V3 as the frozen scorer counts it | 0 | 11 |
| **V3 as it is shown** (`scripts/v3/v3_as_shown.py`) | **4** | 12 |
| simple | 2 | 10 |

The table "Expected" in `V3_PROTOCOL.md` holds the first row and is too good.

## 2. How the confirmation is scored now, fixed before it is scored

1. `v3_score.py confirm` runs once, as frozen. Its result is reported as "V3 without its hiding of lines".
2. `v3_as_shown.py confirm` runs once right after it. It is the frozen scorer with this one fault repaired, and with V3's question about a doubtful line counted as a question. **This is the result of V3 as built, and it is named first.**
3. V3 is called better than the simple system only if **both** say "fewer", in the order and with the guard of the protocol. This is stricter than the frozen rule. If they differ, V3 as built has not passed.

## 3. V3 asks for many looks on real scans

On 67 test bills of V1, seen before, each printed line once (`results/v3/v3_on_seen_bills.json`, scored as V3 is shown):

| 161 batches put on the list one by one | Slips by unseen | Rows to look at |
|---|---|---|
| V3 as it is shown | 2 | 41 |
| simple | 1 | 3 |
| V1 app | 1 | 27 |

So on these bills V3 is no safer than the simple system and asks for more than ten times as many looks. (Figures after the independent audit, 12:15 IST; before it the simple system stood here with 2 and 2. Simple and the app are counted on 68 bills, V3 on 67.) Before the fault of section 1 was known, this count gave V3 0 slips and 39 looks. More than half of the looks ask whether there is room for another row. That rule was set on invented layouts. These bills were seen before, so this is an expectation for V2 and no test.

## 4. What follows

V3 stays as it is. The repairs belong to V4, a separate version, with its own freeze and its own test.

## 5. The confirmation, 28 December

All 340 pages were read in time. The frozen scorer, run first: 3 slips for V3 and 27 for the simple system, 130 and 63 lines to look at. Counted as V3 is shown: 7 and 27, 149 and 63. Both say fewer slips, both say more work, and V3 stays under the limit of 5 lines for every 100 printed. The faults of sections 1 to 3 stand: V3 hid lines here too, which is the difference between 3 and 7.
The registered main test gives the simple system 26 instead of 27. On one page a line stands twice on the screen, once from each reader, and that program counts the flagged copy as sending a person to the line.
The first start of the frozen scorer was stopped by a time limit of our own shell before it wrote or printed anything. It was started again unchanged.
