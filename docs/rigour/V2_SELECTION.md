# Why the simple system ships although tolerant Patram alone missed fewer

27 December 2026, 23:32 IST. Written after the result, because the project lead asked. It changes neither the rule nor the choice.

## The frozen rule
`V2_COMPARISON_PROTOCOL.md`, section 5, frozen in 2325ce0 before Patram read a V2 page and before a label arrived:

> The app of the submission follows this result: of Patram alone, simple, the V1 app and V3, the one with the fewest slips among those that ask for at most 5 rows of 100; at equal slips the one with less work.

Section 2 defines "Patram alone": one look at the page, and "stop at the exact number on the list". So there were **four candidates**, and Patram alone with tolerant matching (one edit and the expiry month) was not one of them. Section 4 names it only among the things "described, no verdict".

## The rule applied, on the frozen figures
| System | Slips, of 254 | Rows to look at, of 265 | per 100 | Candidate? | At most 5? |
|---|---|---|---|---|---|
| Patram alone, exact | 36 | 0 | 0.00 | yes | yes |
| **simple** | **9** | 8 | 3.02 | yes | yes |
| first app (V1) | 1 | 66 | 24.91 | yes | no |
| V3 | 3 | 64 | 24.15 | yes | no |
| Patram alone, tolerant | 6 | 9 | 3.40 | **no, described only** | would be |
| careful | 3 | 92 | 34.72 | no, described only | no |

The recount by a second program changes the work, not the slips of these systems and not the choice: 9 rows for simple (3.40 per 100), 61 for the first app (23.02), 10 for tolerant Patram (3.77), 1 for Patram alone (0.38) (`results/rigour/v2_audited.json`).

Of the two candidates within the limit, simple has the fewest slips. That is the whole reason. **It is not the system with the fewest slips of all systems within the limit.** Had tolerant Patram been on the list, the same rule would have chosen it.

## Leaving it off the list was our mistake
Tolerant Patram was known, it was in the same program, and the protocol itself calls the exact search "a weak opponent on purpose". On the bills seen before, simple had looked better: 1 against 4 slips on the test bills and 0 against 1 on the tuning bills. That explains the omission and does not excuse it. A list of candidates has to hold the strongest simple rival.

## What the difference of three is worth
Exploratory, not registered: simple minus tolerant Patram 1.18 per 100, 95% interval -0.79 to 3.33, exact p = 0.45. Two bills better, five worse. The three other sets of labels point the same way (3 against 1, 8 against 4, 10 against 7), none beyond chance. So V2 does not show that tolerant Patram is better, **and it does not show that the second reader helps**. On seen bills the order was the other way round.

## What follows
1. The rule is not changed after the result, and the simple system ships by it.
2. Every text says that tolerant Patram alone missed fewer on these bills and was not a candidate.
3. We do not claim that adding plain OCR lowers the misses. What it does do in the app is described, not measured as a benefit: a second reading beside each line, and a place on the picture for it.
4. A next comparison has to have tolerant Patram alone on its list from the start, on bills that nobody has read.
