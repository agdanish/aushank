# Our matching against strong rivals, plain OCR, 300 invented pages of seed 90417, the confirming run. No Patram. Not a test result.

## invented: 300 pages, 2542 batch numbers, 2244 read right, 99 one character off, 53 with no reading

| Rule | Missed per 100 at equal eye checks: 1 / 2 / 3 / 5 / 10 | At its own threshold: missed, eye checks, wrong stops per 100 | Always sent per 100 | Ours minus rule at 3 eye checks (95% interval), pages better / worse, p |
|---|---|---|---|---|
| Exact match | 10.76 / 10.3 / 10.23 / 10.23 / 10.23 | 10.23, 1.57, 0.04 | 1.57 | -8.38 (-10.24 to -6.6), 104 / 0, p = 0.0: fewer |
| Look-alike pairs as equal | 10.53 / 9.97 / 9.87 / 9.87 / 9.87 | 9.87, 1.57, 0.04 | 1.57 | -8.03 (-9.88 to -6.27), 100 / 0, p = 0.0: fewer |
| OCR confidence | 10.72 / 9.8 / 9.01 / 8.12 / 6.45 | 9.13, 2.95, 0.04 | 1.57 | -7.16 (-8.98 to -5.41), 96 / 13, p = 0.0: fewer |
| Fuzzy match | 8.79 / 7.79 / 6.77 / 6.08 / 5.04 | 7.32, 2.68, 0.04 | 1.57 | -4.92 (-6.22 to -3.76), 75 / 0, p = 0.0: fewer |
| Fuzzy match + expiry | 6.83 / 5.86 / 5.25 / 5.0 / 4.52 | 5.63, 2.48, 0.04 | 1.57 | -3.4 (-4.6 to -2.33), 51 / 0, p = 0.0: fewer |
| Fuzzy match + expiry, or confidence | 7.09 / 6.4 / 5.58 / 4.6 / 3.76 | 5.74, 2.95, 0.04 | 1.57 | -3.73 (-4.98 to -2.62), 66 / 10, p = 0.0: fewer |
| Weighted edit distance + expiry | 7.05 / 6.24 / 5.59 / 5.03 / 4.96 | 5.9, 2.36, 0.04 | 1.57 | -3.74 (-4.95 to -2.67), 60 / 0, p = 0.0: fewer |
| Weighted edit distance + expiry, or confidence | 7.09 / 6.4 / 5.73 / 4.68 / 3.86 | 5.86, 2.75, 0.04 | 1.57 | -3.88 (-5.09 to -2.77), 68 / 7, p = 0.0: fewer |
| Fuzzy match + expiry, a part of the number counts | 3.73 / 2.84 / 2.4 / 2.16 / 2.01 | 2.6, 2.44, 0.04 | 1.57 | -0.55 (-0.93 to -0.22), 14 / 2, p = 0.0042: fewer |
| Record linkage, weights from real Patram recordings | 5.91 / 5.33 / 5.04 / 4.37 / 3.97 | 5.07, 2.24, 0.04 | 1.57 | -3.19 (-4.36 to -2.15), 49 / 0, p = 0.0: fewer |
| Record linkage, fitted on the other half | 6.06 / 5.41 / 5.04 / 4.32 / 3.67 | 5.11, 2.2, 0.04 | 1.57 | -3.19 (-4.36 to -2.15), 49 / 0, p = 0.0: fewer |
| Logistic classifier, fitted on the other half | 6.48 / 5.56 / 5.04 / 4.76 / 3.93 | 5.23, 2.56, 0.04 | 1.57 | -3.19 (-4.38 to -2.16), 49 / 0, p = 0.0: fewer |
| Logistic classifier that sees a matching part, fitted on the other half | 4.64 / 3.79 / 3.29 / 2.56 / 1.97 | 3.46, 2.4, 0.04 | 1.57 | -1.45 (-2.05 to -0.94), 35 / 1, p = 0.0: fewer |
| Our doubt matching | 3.04 / 2.27 / 1.85 / 1.69 / 1.65 | 1.97, 2.48, 0.0 | 1.61 | ours |
| Our doubt matching, OCR slips priced as Patram's | 3.11 / 2.35 / 2.01 / 1.81 / 1.69 | 1.97, 2.71, 0.0 | 1.61 | -0.16 (-0.37 to 0.0), 3 / 0, p = 0.25: no difference shown |

OCR seconds per page, median, one thread, on a shared machine: [13.7].
