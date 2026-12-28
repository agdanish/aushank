# V3: an account of the page. Protocol of the confirmation

Preregistration, 27 December 2026. Written after V3 was built on pages that we had seen, and before any page of the confirmation was opened. Binding with the commit of `docs/v3/V3_LOCKS.json`. After it nothing here or in the locked files changes. A mistake found later is reported with the result before and after.

## 1. What V3 is

Patram 1.5 reads a purchase bill once. V3 then asks what the page itself says about that reading:

1. **A picture that Patram can take in.** The image processor of Patram 1.5 turns a picture with a side under 112 pixels into one square tile. On 20 thin invented pages Patram then got 0 pages and 0 of 33 batch numbers right and invented 35 rows; on a plain white sheet the same pages gave 20 and 33 and no invented row (`results/v3/crop_scores.json`). V3 puts such pages on a sheet.
2. **An account of the page** (`v3/ledger.py`). Every row of ink inside the table must be claimed by one line that was read, and every line must stand on a row of ink or be seen by plain OCR. The sums of the bill are a second proof. What stays open is a place on the page for a person, not an order to count everything.
3. **One verdict for each line** (`v3/decide.py`, `v3/pipeline.py`): STOP, LOOK, CLEAR or CANNOT, from one look by Patram and one by plain OCR. A line that the doubt model would clear still goes to a person when the best simple rule asks for one. That second opinion was added on 27 December, 07:45, from development pages: alone, the doubt model cleared numbers of which both readers had lost the same character (`results/v3/decide_short.json`); on the 60 calibration pages it costs one look more (`results/v3/either.json`).

Two questions to Patram a page; the V1 app asked 4.1 on the same kind of page. Each part is known from earlier work (`docs/v3/PRIOR_ART.md`). What is tested is whether the whole helps.
**Not part of V3 and of this test:** second looks at rows or columns. They are studied separately.

## 2. Pages

All pages are invented, with exact truth, so no question of private data arises. None was looked at by a person or by Claude, or read by a model or by OCR, before the freeze. A program made them, and a program compared their fingerprints once in a rehearsal (`state/LOG.md`, 27 December, 07:04).

| Part | Pages | What |
|---|---|---|
| locked | 120 | challenge set `v3/challenge.py`, seeds 20271000 to 20271959: ten pages for each of twelve ways to fail (very faint rows with and without a price, free rows, fold or stain, thin tables, wrapped names, the same product or batch twice, maker's name beside the number, short and look-alike numbers, missing or two expiries and stamps, bad capture, clean). Fingerprints in `v3data/challenge-locked/seals.json`, committed on 27 December, 02:17 IST |
| reserved | 220 | invented test pages of V1's generator that V1 did not use: its layouts, clean and damaged |

The mix of the locked part is our choice and harder than daily work, so no rate from it is a rate for real bills. Some of its pages are masked like real bills, by a rule in the code; they count like the others.
**Order and stopping.** Locked first, then reserved, each in its fixed order. Reading ends when all are read or on Monday 28 December, 04:00 IST. Pages not read by then are left out and counted; nobody looks at a result before.

## 3. Reading

Patram 1.5, revision `02bef1fe7f87ee19288aacca852a7314567e3d96`, 8-bit weights on a processor, greedy, the table and totals questions of V1 word for word. Plain OCR as in V1. Thin pages are also read as they are, for the comparison. A failed call is asked again.

## 4. Measures (`scripts/v3/v3_score.py`)

Mock recall as in V1: each printed line that can be seen is put on a copy of the list with its true batch and expiry, one at a time. New: a line whose number nobody can read counts too, because the right answer there is to send a person to the pack.

- **Slips by unseen:** the line is let through or not shown, and nothing points a person to it.
- **Rows to look at:** lines sent to a person, plus open places, plus all printed rows of a page that has to be counted. Counted the same way for every system.

| System | Reading | Matching | When is a page complete |
|---|---|---|---|
| V3 | thin pages on a sheet | decide | account of the page or sums |
| **simple** | the page as it is | one edit and expiry, a part of the number counts (`fo_part`) | sums agree, or Patram and OCR have the same number of rows |
| careful | the page as it is | record linkage (`fo_linkage`) | only when the sums agree, as in V1 |

All read the same bills with one look by Patram and one by plain OCR. Thresholds come from the 60 invented calibration pages. `simple` is the best rule without V3's ideas that our audit and a table of about 60 rules found.

## 5. Tests

Unit: the page. "Fewer" needs both: the 95% interval of the difference from 4,000 resamplings of pages lies below zero, and an exact two-sided sign test over pages gives p below 0.05.

1. **Primary.** Slips by unseen, V3 against simple, all pages of both parts together.
2. **At equal work.** The same, against the simple system with its threshold lowered after the fact until a person has at least as many rows to look at as with V3. This errs in favour of the simple system. Tested only if 1 says "fewer".
3. **Rows that nobody printed.** Rows shown to the user beyond the printed ones, V3 against simple. Tested only if 2 says "fewer".

The fixed order needs no adjustment. All three differences are printed whatever happens.
**Guard.** V3 sends more to a person than the simple system; that was so on development pages. The number of rows to look at stands in the same sentence as the slips, always. Above 5 rows for every 100 printed, V3 is not called an improvement, whatever test 1 says.

Always beside them: each part alone, each family, V3 against careful, slips on legible lines only, thin pages, matching alone, pages without any work for a person, and every slip of V3 one by one.

**Expected**, from pages that were seen while V3 was made, so probably too good (`results/v3/system_seen.json`, `system_development.json`):

| Seen pages | V3: slips, rows to look at | simple | simple with more looks | careful |
|---|---|---|---|---|
| 100 ordinary pages, 1,113 lines | 0, 43 | 6, 27 | 4, 76 | 12, 143 |
| 60 challenge pages, 324 lines | 0, 11 | 2, 10 | 2, 11 | 4, 29 |

If the rates stay about the same, tests 1 and 2 should find the difference on 340 pages. On thin pages no slip is expected from either system, because plain OCR reads them; there V3 only saves needless looks.

## 6. What this cannot show

Real paper, cameras, real firms' layouts, or how often such failures happen in a shop. The pages come from our own generators. The faults were drawn by the same project that built V3, although by a separate agent and before V3 was put together. The photographed sheets (24 sheets, locked in the same way) and V2 on real bills answer other parts; each has its own protocol and heading.

## 7. Afterwards

One scoring run writes `results/v3/confirm.json` and never overwrites it. The result is reported whole. If the primary fails, V3 is reported as an idea that did not hold, and the simple system goes into the app.
