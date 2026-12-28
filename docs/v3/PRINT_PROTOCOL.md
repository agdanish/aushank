# V3 on real paper: protocol of the photographs

Preregistration, 27 December 2026, before any photograph was received or read. It uses V3 as frozen in `docs/v3/V3_LOCKS.json`, unchanged. Binding with the commit of `docs/v3/PRINT_LOCKS.json`.

**Pages.** 24 invented bills, printed on A4 (`v3data/print/seals.json`). Two people photograph each sheet twice with their own phones: flat and careful, and careless (at an angle, with a shadow, crumpled or in the hand). At most 96 photographs. A program names them by the mark on the sheet. The first photograph of each kind counts. None is left out for its quality; one whose mark cannot be read is counted and reported.

**Order and stopping.** Careless ones first, then flat ones, in the fixed order of `scripts/v3/read_challenge.py`. Reading ends when all are read or on Monday 28 December, 08:00 IST. What was not read by then is counted. If only one person sends photographs, the test runs on theirs and says so.

**Reading, measures and systems.** As in `docs/v3/V3_PROTOCOL.md`, sections 3 and 4.

**Unit.** The sheet. The up to four photographs of a sheet are added up before any test, because they show the same bill.

**Tests** (`scripts/v3/print_score.py`), "fewer" by the same two conditions as in V3:
1. Slips by unseen, V3 against simple.
2. The same at equal work. Tested only if 1 says "fewer".

With 24 sheets a real difference will often not be shown. "No difference shown" is the likely outcome and no proof that there is none. The use of this part is the plain count: how many batches slip by on paper and phones, and how many rows a person has to look at. Those are given whatever the tests say, for flat and careless and for each person apart.

**What it cannot show.** The bills are invented and freshly printed on plain paper: no carbon copies, no faded dot matrix, no wholesaler's own paper.

**Beside, not instead.** The result stands under its own heading. It neither replaces nor is added to the 340 pages of the main test or to V2.
