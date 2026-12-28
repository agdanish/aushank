# Architecture

```
 photo or PDF
      │  straighten, one picture a page
      ├────────────► Patram 1.5, question 1: the whole table        ─┐
      ├────────────► Patram 1.5, question 2: the totals below it     │  two readings of every line
      └────────────► plain OCR (PP-OCR, processor only)             ─┘
                                   │
                 product/simple.py: plain code, no model
                 join the readings line by line · search 3,005 failed batches · may a line be missing?
                                   │
        STOP SALE   ·   CHECK BY EYE   ·   NO MATCH in the lists held   ·   CANNOT CHECK
                                   │
                 app/: a person types the number of the pack; the bill stays NOT COMPLETE until every flagged line is answered
                                   │
                 stored readings are checked again when the next list comes out
```

## What Patram does, and why it has to be a model that sees the page

Patram gets the picture, never OCR text. It returns the table as rows with product, batch number, expiry month, quantity and amount, and in a second question the printed totals. Plain OCR gives words with places and does not know which column a number belongs to; Patram does. On the public benchmark this is the largest difference that we measured ([EVALUATION](EVALUATION.md), section 4).

**Abstention.** What Patram marks as unclear, a cell that holds something other than a batch number, and an empty reply never become "no match". They become a question to a person or CANNOT CHECK.

**Around its limits.** A picture with a side under 112 pixels makes Patram invent rows: on 20 thin invented pages it was right on 0, and on a white sheet on 20 of 20. Our stricter design uses this; the product tells the person to photograph the whole page. More ways that we tried, with what each brought: [METHOD](METHOD.md).

## The rules, in the order in which they act

| Step | Rule | Why |
|---|---|---|
| 1 | A listed number is STOP SALE only when every reader that gave a number gave this one | a false alarm takes good medicine off the shelf |
| 2 | One of the two readers gives a listed number: CHECK BY EYE | one reader can be wrong |
| 3 | A number is one character off a listed one and the expiry month agrees: CHECK BY EYE | a batch number has no check digit |
| 4 | No number, or something that is none: CHECK BY EYE | unread is not clear |
| 5 | The amounts do not add up **and** the readers show different numbers of rows: count the lines | a line may be missing |
| 6 | Otherwise NO MATCH in the lists held, with the months held | never "safe" |

One threshold, chosen on calibration pages. Nothing is learned from test pages. No model was trained.

## Parts

| Part | File | State |
|---|---|---|
| Reading, matching, scoring | `src/aushank/` | frozen 26 December 2026 |
| The system that ships | `product/simple.py` | frozen; evaluated in [EVALUATION](EVALUATION.md) |
| Extra questions, no measured benefit | `product/guard.py` | added later; can only ask more, never clear a line ([PRODUCT](PRODUCT.md)) |
| Page and server | `app/server.py`, `app/simple_page.py`, `app/index.html`, fonts in `app/assets/` | one process, standard library, no outside service; the page shows and asks, the server decides |
| Ways to run Patram | `serve/` | vLLM on a graphics card, 8 bits on a processor, an API |

## When something goes wrong

| What happens | What the app does | Tested in |
|---|---|---|
| The server does not answer, or answers with nothing or half a table | says that the bill was not read; never a clear answer | `tests/test_product_failures.py` |
| Not a picture, a broken file, an empty page | refuses with a reason | same |
| The page is upside down | turns it once | same |
| Two people answer the same bill, or answer twice | the first answer stands, the second is told | `tests/test_product_verification.py` |
| A person wants to close a warning without looking | no press rules it out; one press can only confirm a STOP SALE; the number of the pack is typed twice | same |
| The list is old | the months held stand beside every answer | `tests/test_product_failures.py` |
| Letters that look alike, other scripts' digits, odd spaces | brought to one form before the search | `tests/test_core.py` |
| Both readers make the same mistake, or skip the same line | **not noticed**, unless sums or numbering show it | [LIMITATIONS](LIMITATIONS.md), points 20 and 25 |

These are tests of the cases that we thought of. They are no proof of safety, and the tool never says that a medicine is safe.

## Why this design and not a stricter one

We built four. The first app asks Patram many more questions and checks every sum: it lets the fewest failed batches slip by and sends a person to the most lines. V3, with a check of every row of ink, let fewer slip by than the product in its registered test on invented bills and asked for more than twice the lines ([EVALUATION](EVALUATION.md), section 2); it can hide a printed line ([errata](v3/V3_ERRATA.md)). V4 failed ([result](v4/RESULT.md)). The simplest one ships. That was decided before V3's test, and nothing was changed after it. It is not shown to be the best of all designs: [how it was chosen, with our mistake in the choice](rigour/V2_SELECTION.md).
