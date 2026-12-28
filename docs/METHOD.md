# Method

```
photo ─► straighten ─► Patram, look 1: whole page ─► table, position of the table, totals
                    ├► Patram, look 2: strips with the headings on top, enlarged to fill the tile budget
                    ├► plain OCR witness, CPU only
                    └► Patram, look 3: only doubtful batch numbers, one character at a time
                                    │
              all looks joined line by line, doubt kept
                                    │
     arithmetic: may a line be missing?         matcher: does the doubt reach a failed batch?
                                    │
            STOP SALE  ·  CHECK BY EYE  ·  NO MATCH in the lists held  ·  CANNOT CHECK
```

## What Patram is asked

All prompts are in `src/aushank/prompts.py`. They follow examples that BharatGen has published, some of which it marks as illustrative.

| Request | Patram ability | Use |
|---|---|---|
| Read the table of medicines, six fields a row, serial numbers included | schema extraction | the reading, and the baseline |
| Find the table; give the boxes of headings and rows | element parsing | strips. Only the vertical position is used |
| Read only the part below the table | region request | totals and item count, for the check for skipped lines |
| Read this strip | region request on enlarged pixels | second look |
| Copy the batch number one character at a time | reading with probabilities | each character gets its own doubt and alternatives. In an ordinary answer one token can hold three digits, so its probability cannot say which digit is unsure |
| Mark anything you cannot read clearly | abstention | blur tags and the `unclear` list become doubt. Also run alone as a baseline |

## Straightening first

A page is turned upright, trimmed and levelled before any look. A photo taken at an angle spreads the printed rows like a fan, so one rotation is not enough: a row can climb by two
lines between the serial number and the amount, and a strip would cut it. We estimate the slope of the print at the top and at the bottom of the page and undo both in one drawing step.
The baseline "Patram, page as it arrived" gets none of this.

## Why strips

The released image processor covers a page with at most 24 tiles of 378 pixels, so an upright A4 page is never seen wider than about 1,176 pixels, however good the camera. After
pooling, one token covers 28 by 28 pixels: two or three characters of small print. A strip of a few rows can use the same budget. On small scans this adds little
real detail; on phone photos and dense lists it can add more. The results table shows whether it helped.

## Doubt that matters

For each reading `r` and each failed batch `c` we compute how well "the page shows `c` and Patram misread it" explains `r`, compared with "the page shows some other batch". The
first part is a small noisy-channel model of substituted, missing and doubled characters, using Patram's own token probabilities where the server gives them. Expiry and product add
evidence. The answer may also be another text altogether, which no comparison of characters can see: its chance is taken from the least certain token and mixed in, unless a second look gives the same number. One threshold decides. This is standard record linkage.

Three details come from the recordings described below. The chance of a lost or added character follows the doubt of the characters beside it. Several doubtful characters mostly belong to one token and go wrong together, so the chance that the whole number holds a slip has its own measured curve. And makers number their batches upwards: an innocent neighbour of a failed batch may differ from it in one digit or in two of the last three. A neighbour in two digits is accepted only where Patram gave both digits a probability above 0.98. Otherwise the line may be the failed batch itself, with two digits misread, and a person looks.
 An unclear character that cannot turn into a failed batch is left alone, so people are not asked to check it.

What a token's probability is worth was measured before our first run, on codes that the real model had read for other teams (`scripts/real_readings.py`): a character from a token at 0.99 or better was wrong in about 1 of 1,000 cases, one from a token below 0.5 in 1 of 3. The same recordings show
that asking the same picture again with other words mostly repeats the mistake; that an enlarged crop read 47 of 80 wrong codes right and spoiled 24 of 1,060 right ones (one team's data); that in long tax numbers four slips in ten lose or add a character, in shorter codes one in four, so that forgiving look-alike letters alone is not enough;
and that of 55 answers that were another text altogether, 49 held a token below 0.35, against 0.9 of 100 right answers.

STOP SALE needs every look to give the same failed batch **and** a second printed key (expiry or product) to agree.

Unreadable is not "no match". A batch cell that holds "illegible", "N.A.", a ditto mark, a price, a month, a tax code or a piece of the next cell counts as not read, and a person looks. Two batch numbers in one cell are both checked.

**Text from the next cell.** This is for the plain OCR reading only. OCR cuts a row into cells by position, so it sometimes reads `OMELT77213` for a printed `T77213`, or only the end of a number. One slip per character makes such a reading look impossible. The matcher therefore also asks how likely the reading is if a whole block was added or lost at one end, with a small prior (`affix` in `configs/policy.json`). Patram's readings are not treated this way.

## A check for skipped lines

A medicine bill is also a tax invoice. We treat the lines as complete when the line amounts add up to an amount printed below the table that stands for the whole bill, or when the number of lines equals the
printed item count and nothing contradicts it. Otherwise the answer says that a line may be missing. That warning costs a person a count, and the results table shows how often it is given.

It is strong evidence, not a proof. Four ways to fool it are closed as far as we know them:

- Many bills print one subtotal per tax rate. If every line of one rate is skipped, the rest adds up to such a subtotal. So the words beside an amount decide what it stands for.
- Goods given free are billed at 0.00 and add nothing. So a gap in the serial numbers, a table that starts with line 2, or a slightly higher printed count overrules a sum that agrees.
- When Patram gives no table at all, the lines come from plain OCR alone. Such a page is always marked, whatever the sum says.
- A row that Patram gave and that our code could not use also marks the page, whatever the sum says.

A free line that every look skips, on a bill without serial numbers and without a count, stays invisible. In the results a skipped line is a miss, marked or not.

## Read once, check again

The store keeps the reading with its doubt, not the picture. When a new list comes out, all stored bills are matched again in moments. Bills on which a line may be missing stay marked, and a page that could not be read is not stored.

## Close work, and what differs

Record linkage with a clerical-review class: Fellegi and Sunter, 1969. Querying the alternatives of an OCR system: Kumar and Ré, 2011. Matching misread number plates with
weighted edit distance: Oliveira-Neto and others, 2012. Mock recalls: standard practice in medicine distribution.

Many public projects check one medicine pack at a time against these lists. A purchase bill names every batch that a shop took in that day.

Products come close too. [MedLens](https://medlens.in/ai-pharmacy-software) and [Retayo](https://retayo.com) fill in batch and expiry from a photographed distributor bill.
[StripSafe](https://github.com/Ritesh-Root/stripsafe) matches a chemist's CSV or PDF invoice with the government lists and forgives look-alike characters. [Nazar](https://github.com/pranshurastogi/Nazar) checks a batch typed or scanned from the pack, asks "did you mean" for four pairs of look-alikes and never says "safe". Its rule is one of our baselines; it was made for a person who types a number, not for a model that reads one. [Asli](https://builder.aws.com/content/3JawuZpHjeya1puyW2oKmx7D6jV/the-medicine-in-your-cabinet-might-already-be-on-a-government-recall-list-youd-never-know)
(September 2026) is the nearest: it scans strips and pharmacy bills, compares them with the same lists by plain code, checks saved medicines again when a new list comes out, and never says "safe". Its authors report 50.0% of the lines found on 6 real bills, and 12 of 15 batch numbers right on strips.

What we put together: the doubt of an open document model is kept and compared with the list, a check for skipped lines, and a measurement of misses and cost, on a public benchmark and with mock recalls. Each part is known from earlier work; on real bills our matching rule was not shown to be better than a simple one ([errata](ERRATA.md)).
