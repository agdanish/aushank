# Aushank itself on pages that nobody has seen, without any real bill

Preregistration, 28 December 2026, in the hour before V3's reading ended. None of the 340 pages had been scored, and nobody had looked at a reply. The time is that of the commit that holds `ELIGIBLE_LOCKS.json`, which binds it.

## Why
1. **Data.** The contest allows "synthetic, public or explicitly permitted documents" and forbids "real Aadhaar, PAN, bank or medical records". Whether masked trade invoices of real firms are allowed is not settled by that text. The entry must not hang on it. This test uses invented bills only; even the thresholds come from invented calibration pages.
2. **The missing rival.** In the choice of the product (`docs/rigour/V2_SELECTION.md`) Patram alone with a tolerant rule was left off the list by mistake. Here it stands on the list from the start.

It changes nothing in V3's own registered test (`V3_PROTOCOL.md`), which is scored first and committed first. It decides nothing about the product: architecture, thresholds and the choice stay as they are, whatever comes out.

## Pages, reading
The pages, replies, order and stopping rule of `V3_PROTOCOL.md`: 120 locked and 220 reserved invented pages, Patram 1.5 with 8-bit weights on a processor, one pass of plain OCR, the end of reading on 28 December at 04:00 IST. Pages not read by then are left out and counted.
The locked part is made of twelve ways to fail and is harder than daily work. So no rate here is a rate for real bills.

## Systems
| System | Rule | Threshold |
|---|---|---|
| Patram exact | one look, the number letter for letter on the list | none |
| Patram tolerant | the same look, one edit and the same expiry month | -0.9427 |
| OCR exact, OCR tolerant | the same two rules on plain OCR; a part of the number counts in the second | none, -0.4855 |
| **Aushank** | `product/simple.py`: both readings, one edit and expiry, the page rule | -0.2449 |

All thresholds come from V1's 60 invented calibration pages, as in `V3_PROTOCOL.md`. The product ships with -0.2224 instead, from 64 real tuning bills; that version stands beside and is no test.

## Measure
Mock recall as in V3: each printed line that can be seen is put on a copy of the list, one at a time. **Slip:** the line is let through or not shown and nothing points a person to it. **Work:** lines sent to a person, and all lines of a page that has to be counted.

## Tests, in this order
Unit: the page, locked and reserved together. "Fewer" needs the 95% interval of the difference below zero (4,000 resamplings of pages) and an exact two-sided sign test below 0.05. Each is tested only if the one before says "fewer". At least 100 pages.

1. Slips, Aushank against Patram exact.
2. Slips, Aushank against OCR tolerant.
3. Slips, Aushank against Patram tolerant.
4. Slips, Patram tolerant against OCR tolerant.

The work of both stands beside every one of them, always. Described, no verdict: the two parts apart, the twelve kinds of difficulty, the same work for all (thresholds moved afterwards), fields read right, common mistakes of the two readers, false stops.

## Expected
From pages seen before: 100 pages of V1's generator (6 slips for Aushank, 27 Patram tolerant, 20 OCR tolerant, 72 Patram exact, of 1,113) and the 60 development pages (2, 22, 11, 25 of 324, `results/v3/eligible_rehearsal.json`). So tests 1 to 3 should say "fewer" if this carries over. For test 4 no difference is expected. On the real bills of V2 the order of Aushank and tolerant Patram was the other way round, without a difference shown.

## What it will not show
A rate for real bills, for phone photographs or for people. The generator is ours.
