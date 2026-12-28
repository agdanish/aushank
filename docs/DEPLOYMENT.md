# What it takes to run Aushank for medicine shops

Measured times, a rental price that we paid, and sums made from them. What a person's work costs is not measured: where it stands in a table below, it is an assumption and marked as one. We have no user in a shop, and no figure for money saved or harm prevented.

## Three ways to run the reader

| | A rented graphics card (NVIDIA A30, 24 GB, bf16) | A processor alone (4 cores, 8 bits) | Somebody else's Patram API |
|---|---|---|---|
| The two questions for one bill, median | 20.9 s, with four at a time | 118.3 s, one at a time | not measured |
| 95 of 100 bills are done within | 54.0 s | 273.0 s | |
| Bills in a day without a pause | 12,960 | 626 | |
| Price | 38.88 rupees an hour before tax | none that we can show: we paid for no such machine by the hour | |
| Memory | the weights take 15.5 GB, so there is room for a few requests at a time | about 9 GB for the weights, a machine with 16 GB | none |
| Measured on | 100 invented bills of about eleven lines | the 340 invented bills of the main test | |
| Batch numbers right, on the same 56 bills | 634 of 674 | 638 of 674 | |

Plain OCR takes a median of 4.5 s on the processor and needs no graphics card. Processor times: `scripts/v3/cost_processor.py`, `results/v3/cost_processor.json`. Card times: `results/v3/cost_invented.json`. The two columns of times come from different bills, so they show the size of the difference and no exact factor.

**A processor alone is enough for one shop that can wait.** Two minutes for a bill is slow at a counter. For a pile in the evening it may do: at the mean of 138.0 s, 30 bills take 69 minutes. It has to be a processor with AMX or AVX-512, as in servers. We have not tried an ordinary shop computer and do not expect it to do.

## The card is cheap only when it is shared

The A30 costs 933 rupees for a whole day, however little it reads.

| Bills in that day | Rupees for one bill |
|---|---|
| 100 | 9.33 |
| 1,000 | 0.93 |
| 5,000 | 0.19 |
| 12,960, never idle | 0.07 |

So it does not pay for one shop to rent a card for the day. Two forms fit the figures:

- **A pile once a day.** One rented hour reads 540 bills for 38.88 rupees. Loading 15.5 GB of weights comes on top. We did not time it.
- **One reader for many shops,** for example at a chemists' association or a hospital group. This is a proposal. Nobody has asked us for it, and the app has no user accounts: today it is a tool for one computer or one trusted Wi-Fi.

## Five examples for one month

| Example, for one month | Bills a day, lines each | Reader, hours a day | Reads a day | Reading | Idle and start | People: hours, rupees | Total | For one bill |
|---|---|---|---|---|---|---|---|---|
| Independent pharmacy | 10, 10 | processor, 2 | 23 min | no price | no price | 2.4 h, 367 | 367 and the machine | 1.41 and the machine |
| Distributor | 200, 15 | card, 1 | 22 min | 374 | 889 | 73.3 h, 10,998 | 12,262 | 2.36 |
| Multi-branch business | 800, 10 | card, 2 | 89 min | 1,728 | 896 | 225.6 h, 33,840 | 36,464 | 1.52 |
| A processor you already have | 60, 10 | processor, 8 | 138 min | no price | no price | 14.7 h, 2,200 | 2,200 and the machine | 1.41 and the machine |
| A card on demand, one pile a day | 100, 10 | card, 1 | 11 min | 187 | 1,076 | 24.4 h, 3,666 | 4,930 | 1.90 |

Rupees before tax. The reading speed, the price of the card and the share of flagged lines are measured. **All else is an example:** the bills, the hours, 3 minutes and 150 rupees an hour for a person, 15 minutes to start the card. They are round numbers that we chose. "Idle and start" is what the card costs while it does not read. `scripts/cost_facts.py` does the sums, `product/costs.json` holds every value with its source, and the Evidence Lab in the app has a calculator for your own numbers.

- **With these numbers people cost more than the card in all three examples with a card.** The result hangs on the 3 minutes, which nobody has timed.
- **With bad pictures it does not work.** In the simulation 25.9 of 100 lines were flagged, against 1.88 in the main test.
- **For ten bills a day** a person can type the numbers into the app. That needs no model.
- The times were measured on bills of about ten lines. Longer bills, like those of the distributor here, take longer.

## What people have to do

| Per 1,000 invented bills | Lines a person must check |
|---|---|
| The main test | 185 |
| Simulated bad pictures | 1,847 |

**A bad photograph costs about ten times the work, and still more batches slip by.** The cheapest improvement is a sharp, straight picture. We have not measured how long it takes to fetch a pack from the shelf and type its number, so every price for it below or above is an assumption.

In the test every line in turn was made a failed batch. We do not know how often a real shop holds one.

## Is Patram worth its cost?

Plain OCR alone runs on an ordinary processor in seconds. So the question is what Patram adds. With 67 lines to check for each, plain OCR let 91 of 3,354 failed batches slip by and Aushank 25. When plain OCR gets back every row that our own code had dropped, it is 82. Both are exploratory, with limits set afterwards ([evaluation](EVALUATION.md)). That is what 72 rupees of card time for 1,000 bills buy, on bills that we drew ourselves. Without Patram there is also no second reading to compare with, so a misread number is noticed less often.

## The next list needs no reading

Lists come out every month. The app keeps the readings of a bill. When a new list comes, stored bills are compared again by code alone. Patram reads each bill once.

## What a pilot would have to find out

1. How long a storekeeper needs for a flagged line, and whether the answer is right. In our own small test two team members named fewer batches rightly with our first test page than by hand ([evaluation](EVALUATION.md), section 7). The new screen has not been tried with people.
2. How often real photographs are bad.
3. Whether shops may send bills to a shared computer. A bill holds the shop's licence and tax numbers. With the model on one's own machine nothing leaves it.
4. What a year costs: storage, updates of the list, support. We have no figures.
