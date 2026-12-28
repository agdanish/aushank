# Our matching against strong rivals, plain OCR, tuning pages. No Patram. Not a test result.

## invented: 260 pages, 2320 batch numbers, 2067 read right, 92 one character off, 47 with no reading

| Rule | Missed per 100 at equal eye checks: 1 / 2 / 3 / 5 / 10 | At its own threshold: missed, eye checks, wrong stops per 100 | Always sent per 100 | Ours minus rule at 3 eye checks (95% interval), pages better / worse, p |
|---|---|---|---|---|
| Exact match | 9.94 / 9.19 / 9.09 / 9.09 / 9.09 | 9.09, 1.89, 0.0 | 1.89 | -7.67 (-9.72 to -5.76), 79 / 0, p = 0.0: fewer |
| Look-alike pairs as equal | 9.92 / 9.15 / 9.05 / 9.05 / 9.05 | 9.05, 1.89, 0.0 | 1.89 | -7.63 (-9.66 to -5.74), 79 / 0, p = 0.0: fewer |
| OCR confidence | 9.94 / 9.02 / 8.31 / 7.41 / 6.03 | 8.36, 3.01, 0.0 | 1.89 | -6.89 (-8.82 to -5.09), 78 / 8, p = 0.0: fewer |
| Fuzzy match | 8.2 / 6.89 / 5.93 / 5.17 / 4.04 | 6.9, 2.76, 0.0 | 1.89 | -4.51 (-5.54 to -3.57), 66 / 0, p = 0.0: fewer |
| Fuzzy match + expiry | 6.07 / 5.19 / 4.48 / 4.05 / 3.36 | 4.53, 2.84, 0.0 | 1.89 | -3.06 (-4.02 to -2.23), 53 / 0, p = 0.0: fewer |
| Fuzzy match + expiry, or confidence | 6.26 / 5.37 / 4.73 / 4.22 / 3.15 | 4.83, 2.8, 0.0 | 1.89 | -3.31 (-4.32 to -2.42), 59 / 5, p = 0.0: fewer |
| Weighted edit distance + expiry | 6.18 / 5.34 / 4.92 / 4.05 / 4.05 | 5.04, 2.54, 0.0 | 1.89 | -3.49 (-4.46 to -2.64), 59 / 0, p = 0.0: fewer |
| Weighted edit distance + expiry, or confidence | 6.27 / 5.39 / 4.78 / 4.31 / 3.41 | 4.96, 2.84, 0.0 | 1.89 | -3.36 (-4.36 to -2.48), 60 / 4, p = 0.0: fewer |
| Fuzzy match + expiry, a part of the number counts | 3.59 / 2.58 / 2.11 / 1.85 / 1.63 | 2.2, 2.93, 0.0 | 1.89 | -0.69 (-1.07 to -0.35), 14 / 0, p = 0.0001: fewer |
| Record linkage, weights from real Patram recordings | 5.63 / 4.79 / 4.48 / 3.91 / 3.21 | 4.53, 2.76, 0.0 | 1.89 | -3.06 (-4.07 to -2.22), 52 / 0, p = 0.0: fewer |
| Record linkage, fitted on the other half | 5.67 / 4.72 / 4.35 / 3.93 / 2.95 | 4.48, 2.71, 0.0 | 1.89 | -2.93 (-3.94 to -2.1), 50 / 0, p = 0.0: fewer |
| Logistic classifier, fitted on the other half | 5.91 / 4.98 / 4.4 / 4.14 / 3.32 | 4.44, 2.58, 0.0 | 1.89 | -2.98 (-3.99 to -2.13), 50 / 1, p = 0.0: fewer |
| Logistic classifier that sees a matching part, fitted on the other half | 4.44 / 3.47 / 2.93 / 2.16 / 1.85 | 3.02, 2.54, 0.0 | 1.89 | -1.51 (-2.08 to -1.01), 31 / 0, p = 0.0: fewer |
| Our doubt matching | 3.17 / 2.02 / 1.42 / 1.21 / 1.12 | 1.34, 2.84, 0.0 | 1.89 | ours |
| Our doubt matching, OCR slips priced as Patram's | 3.25 / 2.19 / 1.77 / 1.25 / 1.16 | 1.81, 2.63, 0.0 | 1.89 | -0.34 (-0.63 to -0.11), 7 / 0, p = 0.0156: fewer |

OCR seconds per page, median, one thread, on a shared machine: [16.95].

## real: 64 pages, 159 batch numbers, 142 read right, 9 one character off, 3 with no reading

| Rule | Missed per 100 at equal eye checks: 1 / 2 / 3 / 5 / 10 | At its own threshold: missed, eye checks, wrong stops per 100 | Always sent per 100 | Ours minus rule at 3 eye checks (95% interval), pages better / worse, p |
|---|---|---|---|---|
| Exact match | 10.18 / 10.06 / 10.06 / 10.06 / 10.06 | 10.06, 1.84, 0.0 | 1.84 | -8.18 (-13.08 to -4.37), 13 / 0, p = 0.0002: fewer |
| Look-alike pairs as equal | 8.64 / 7.79 / 7.55 / 7.55 / 7.55 | 7.55, 1.84, 0.0 | 1.84 | -5.66 (-10.29 to -2.42), 9 / 0, p = 0.0039: fewer |
| OCR confidence | 10.18 / 9.66 / 9.43 / 9.43 / 9.31 | 10.06, 2.45, 0.0 | 1.84 | -7.55 (-12.08 to -3.87), 12 / 0, p = 0.0005: fewer |
| Fuzzy match | 10.06 / 5.26 / 4.74 / 4.4 / 3.77 | 8.18, 2.45, 0.0 | 1.84 | -2.86 (-6.4 to 0.0), 6 / 1, p = 0.125: no difference shown |
| Fuzzy match + expiry | 6.29 / 3.77 / 3.14 / 3.14 / 3.14 | 3.77, 3.07, 0.0 | 1.84 | -1.26 (-4.08 to 1.12), 3 / 1, p = 0.625: no difference shown |
| Fuzzy match + expiry, or confidence | 6.29 / 5.66 / 5.66 / 4.4 / 4.4 | 5.66, 1.84, 0.0 | 1.84 | -3.77 (-7.48 to -1.19), 6 / 0, p = 0.0312: fewer |
| Weighted edit distance + expiry | 6.29 / 3.77 / 3.77 / 3.14 / 3.14 | 5.66, 2.45, 0.0 | 1.84 | -1.89 (-5.03 to 0.63), 4 / 1, p = 0.375: no difference shown |
| Weighted edit distance + expiry, or confidence | 6.29 / 5.66 / 5.66 / 4.4 / 4.4 | 5.66, 1.84, 0.0 | 1.84 | -3.77 (-7.48 to -1.19), 6 / 0, p = 0.0312: fewer |
| Fuzzy match + expiry, a part of the number counts | 4.4 / 3.77 / 3.77 / 3.14 / 3.14 | 3.77, 1.84, 0.0 | 1.84 | -1.89 (-4.46 to 0.0), 3 / 0, p = 0.25: no difference shown |
| Record linkage, weights from real Patram recordings | 4.52 / 3.14 / 3.14 / 3.14 / 3.14 | 3.77, 3.68, 0.0 | 1.84 | -1.26 (-4.08 to 1.12), 3 / 1, p = 0.625: no difference shown |
| Record linkage, fitted on the other half | 5.15 / 4.4 / 3.14 / 3.14 / 3.14 | 3.77, 3.68, 0.0 | 1.84 | -1.26 (-4.08 to 1.12), 3 / 1, p = 0.625: no difference shown |
| Logistic classifier, fitted on the other half | 5.03 / 4.4 / 4.4 / 3.14 / 3.14 | 5.03, 1.84, 0.0 | 1.84 | -2.52 (-6.04 to 0.0), 5 / 1, p = 0.2188: no difference shown |
| Logistic classifier that sees a matching part, fitted on the other half | 4.4 / 3.77 / 3.77 / 3.14 / 3.14 | 4.4, 4.91, 0.0 | 1.84 | -1.89 (-4.4 to 0.0), 3 / 0, p = 0.25: no difference shown |
| Our doubt matching | 2.0 / 1.89 / 1.89 / 1.26 / 1.26 | 1.89, 2.45, 0.0 | 1.84 | ours |
| Our doubt matching, OCR slips priced as Patram's | 2.0 / 1.89 / 1.89 / 1.89 / 1.26 | 1.89, 3.07, 0.0 | 1.84 | 0.0 (0.0 to 0.0), 0 / 0, p = 1.0: no difference shown |

OCR seconds per page, median, one thread, on a shared machine: [11.04].
