# Our matching against strong rivals, plain OCR, tuning pages. No Patram. Not a test result.

## invented: 400 pages, 3809 batch numbers, 3371 read right, 150 one character off, 85 with no reading

| Rule | Missed per 100 at equal eye checks: 1 / 2 / 3 / 5 / 10 | At its own threshold: missed, eye checks, wrong stops per 100 | Always sent per 100 | Ours minus rule at 3 eye checks (95% interval), pages better / worse, p |
|---|---|---|---|---|
| Exact match | 10.57 / 9.99 / 9.74 / 9.74 / 9.74 | 9.74, 1.91, 0.08 | 1.91 | -7.8 (-9.16 to -6.5), 139 / 0, p = 0.0: fewer |
| Look-alike pairs as equal | 10.4 / 9.73 / 9.43 / 9.43 / 9.43 | 9.43, 1.91, 0.08 | 1.91 | -7.48 (-8.8 to -6.23), 135 / 0, p = 0.0: fewer |
| OCR confidence | 10.56 / 9.65 / 8.91 / 7.94 / 6.38 | 8.95, 2.86, 0.08 | 1.91 | -6.97 (-8.33 to -5.66), 128 / 11, p = 0.0: fewer |
| Fuzzy match | 8.59 / 7.5 / 6.47 / 5.84 / 4.42 | 7.53, 2.86, 0.08 | 1.91 | -4.52 (-5.43 to -3.72), 109 / 2, p = 0.0: fewer |
| Fuzzy match + expiry | 6.57 / 5.64 / 4.8 / 4.37 / 3.57 | 5.28, 2.62, 0.08 | 1.91 | -2.86 (-3.63 to -2.18), 76 / 6, p = 0.0: fewer |
| Fuzzy match + expiry, or confidence | 6.9 / 6.1 / 5.37 / 4.52 / 3.41 | 5.67, 2.62, 0.08 | 1.91 | -3.43 (-4.3 to -2.64), 92 / 11, p = 0.0: fewer |
| Weighted edit distance + expiry | 6.95 / 6.07 / 5.2 / 4.43 / 4.15 | 5.36, 3.2, 0.08 | 1.91 | -3.25 (-4.08 to -2.53), 89 / 4, p = 0.0: fewer |
| Weighted edit distance + expiry, or confidence | 6.93 / 6.12 / 5.51 / 4.62 / 3.52 | 5.7, 2.62, 0.08 | 1.91 | -3.57 (-4.44 to -2.79), 93 / 6, p = 0.0: fewer |
| Fuzzy match + expiry, a part of the number counts | 3.8 / 2.95 / 2.49 / 2.26 / 1.97 | 2.47, 2.75, 0.08 | 1.91 | -0.55 (-0.9 to -0.23), 25 / 7, p = 0.0021: fewer |
| Record linkage, weights from real Patram recordings | 6.17 / 5.2 / 4.57 / 3.89 / 3.28 | 4.78, 3.07, 0.08 | 1.91 | -2.63 (-3.34 to -1.97), 75 / 4, p = 0.0: fewer |
| Record linkage, fitted on the other half | 6.02 / 5.08 / 4.52 / 3.89 / 3.11 | 4.44, 3.15, 0.08 | 1.91 | -2.57 (-3.26 to -1.95), 76 / 4, p = 0.0: fewer |
| Logistic classifier, fitted on the other half | 6.09 / 5.19 / 4.49 / 4.1 / 3.2 | 4.7, 3.2, 0.08 | 1.91 | -2.55 (-3.28 to -1.89), 74 / 6, p = 0.0: fewer |
| Logistic classifier that sees a matching part, fitted on the other half | 4.69 / 3.73 / 2.91 / 2.49 / 1.84 | 3.2, 2.96, 0.08 | 1.91 | -0.97 (-1.39 to -0.57), 41 / 7, p = 0.0: fewer |
| Our doubt matching | 3.54 / 2.71 / 1.94 / 1.65 / 1.58 | 2.0, 2.88, 0.03 | 1.97 | ours |
| Our doubt matching, OCR slips priced as Patram's | 3.72 / 2.81 / 2.26 / 1.73 / 1.63 | 2.26, 2.75, 0.03 | 1.97 | -0.32 (-0.51 to -0.15), 12 / 0, p = 0.0005: fewer |

OCR seconds per page, median, one thread, on a shared machine: [5.06].
