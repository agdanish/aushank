# Why more structure failed on real bills

27 December 2026. Exploratory, on seen bills that passed the privacy gate. Every place that V3 asked a person to look at was cut out and sorted by eye (by Claude, not by a person of the team). Numbers: `results/v3/why_structure_failed.json`.

V3 checks the page like an accountant: every row of ink needs a line, every line needs a row, and where two rows stand too far apart there may be a third. On invented pages that worked. On real bills it asked 31 times, and **not one place led to a printed line that Patram and plain OCR had both missed**.

| What stood at the place | Places |
|---|---|
| empty space below the last row, often with the vertical rules of the form running on | 15 |
| a delivery note heading ("Chln No."), a second line of the headings, a dashed line or a gap above a row | 7 |
| totals, a tax summary or a printed footer, taken for a row | 5 |
| a printed row that was read and shown, but whose place was not found or was cut in two by a rule | 3 |
| a pale page whose only line V3 itself had hidden | 1 |

## Four lessons

1. **Our invented bills were too long.** A real test bill prints 2 lines in the middle, 2.4 on average, and **41 of 100 print a single line**. The invented test pages print 11.9 on average and 5 of 100 a single one. The rule needs the distance between rows. With one row there is none, so the rule guesses. 16 of the 31 places are on bills with one line. The generator had passed every test of how a page looks, and nobody had compared how many lines it prints.
2. **The failure we hunted does not happen there.** After the doubled labels were taken out, one look by Patram gave as many rows as are printed on every one of the 67 test bills. A detector for something that hardly happens can only be judged by its false alarms, and we judged it by faults that we had injected ourselves.
3. **A second reader is a cheaper witness than geometry.** "Do Patram and plain OCR have the same number of rows?" needs no spacing, no lines, no model of the page. On these bills it asks for almost nothing. It has a blind spot of its own: a row that both leave out.
   What does happen is another failure. On one bill Patram read all four rows and wrote the tax code (HSN) into the batch column of each. Plain OCR had the four right numbers. No count of rows and no sum can see that. A second reader of the same cell can.
4. **A check that hides is worse than no check.** To suppress invented rows V3 left out lines without ink behind them. On pale and badly photographed pages the ink was there and V3 did not see it. It hid printed medicines, once a whole table, and said that the page was accounted for. A safety layer may add a question. It may not take a line away.

## What we keep

- Thin pictures go on a white sheet before Patram sees them. That is a repair of the input, shown on 20 pages, not a check of the output.
- All lines of both readers are shown.
- On invented pages of ordinary length the account of the page lets fewer batches slip by than the simple rule (0 against 6 of 1,113 lines, seen pages). For long bills it may be worth another try. For this chemist's bills it is not.

## What this does not show

One chemist's bills, and pictures whose letterhead and margins are masked: the white space of the mask makes some of the "empty space". The sorting was done once, by one reader that knew the question.
