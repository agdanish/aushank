# How V3 does on worse pictures: simulated damage, and photographs of a screen

Preregistration, 27 December 2026. It replaces the withdrawn test on printed sheets (`PRINT_AMENDMENT.md`). V3 is used as frozen in `V3_LOCKS.json`. Binding with the commit of `ROBUST_LOCKS.json`, which comes before Patram or OCR reads any of these pictures.

## 1. Two parts, and neither is paper

| Part | What it is | What it may be called | What it is not |
|---|---|---|---|
| **A. Simulated** | the sheets, made worse by a program (`v3/camera.py`) | "simulated damage" | no camera, no light, no paper took part |
| **B. Photographs of a screen** | a person photographs the sheets on a laptop or monitor with a phone, by hand | "photographs of a screen" | a real camera and hand, but a flat, bright, glowing picture. No paper, folds, ink or room light on a page |

**Neither part is a validation on physical paper.** That stays untested, and the write-up says so beside every figure of this test.

## 2. Pictures

**Sheets.** The 24 invented bills of `v3data/print/seals.json`. Nobody has looked at them, and no model has read them. They hold hard cases on purpose: very pale rows, free rows, thin tables, a maker's name beside the number, short and look-alike numbers, repeated products, long bills.

**Part A.** Each sheet as it is, and in five kinds of damage in two strengths: 264 pictures.

| Kind | Imitates |
|---|---|
| hand | paper held in the hand: angle, bend, edge of a shadow, dark table around it |
| screen | a screen photographed: pixel grid, coloured stripes, beat patterns |
| dark | little light: low contrast, yellow cast, noise and a phone's smoothing |
| blur | out of focus, with a moving hand |
| sent | sent on by a messenger: made smaller and compressed twice |

The code was written after the freeze of V3 and does not use the code that made the damaged pages on which V1 and V3 were developed. The strengths were set on development pages with plain OCR alone; how many numbers OCR still reads there stands in `results/v3/robust_strengths.json`. Each picture follows from its sheet and a fixed seed. All are made once, before the freeze, and their fingerprints are kept.

**Part B.** One photograph of each sheet, taken by one person who is not one of the two typists if possible, with instructions on the page itself. The first photograph of a sheet whose mark can be read counts. None is left out for its quality. Phone and screen are named. If no photographs have come when its turn in the reading order comes, part B is reported as not done.

## 3. Reading

As in `V3_PROTOCOL.md`, section 3. It comes after the V3 confirmation and V2 in the queue. Order: the sheets as they are, the five strong kinds, the photographs, the five mild kinds; inside a block by SHA-256 of the sheet's number. It ends when all are read or on Monday 28 December, 10:00 IST. **Only blocks of part A that were read whole count.** Which ones were not is reported.

## 4. Measures and systems

Those of `V3_PROTOCOL.md`, section 4: slips by unseen, rows to look at, and the systems V3, simple and careful. Every printed line that the sheet shows counts, also when the damage has made it unreadable: then the right answer is to send a person to the pack.

## 5. Tests

**Unit: the sheet.** All pictures of a sheet are added up before a test, because they show the same bill. So there are 24 units, not 264. "Fewer" needs the same two conditions as in V3 (interval below zero, exact sign test below 0.05).

1. **Primary, part A.** Slips by unseen on all damaged pictures of the whole blocks, V3 against simple.
2. The same at equal work. Tested only if 1 says "fewer".

Everything else is described and decides nothing:
- each kind and strength beside the undamaged sheets: slips, missed lines, rows to look at and pages to count, for all three systems. This shows where V3 breaks and whether it breaks loudly;
- part B: the same counts, and the same comparisons with the word "described";
- whether the simulated screen (part A) resembles the photographs of a screen (part B): slips and rows to look at of both, side by side. If they differ much, the text says that the simulation is a poor guide, for the other kinds too.

With 24 sheets the test is weak. "No difference shown" is no proof of equality.

## 6. What is written

- If V3 lets more slip by on some kind of damage than on the undamaged sheets, that is said first.
- The work it asks for stands in the same sentence as the slips.
- Allowed: "On N simulated bad pictures of 24 invented bills ..." and "On N photographs of a computer screen ...". Not allowed: "on phone photos of bills", "on paper", "in practice", "robust" without the kind of picture.
- One scoring run, `results/v3/robust.json`, never overwritten, never pooled with V1, V2 or the V3 confirmation.
