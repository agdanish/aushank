# Test plan

Written before Patram had read any of our pages or answered any of our questions. Locked at the freeze (`LOCKS.json`). Changes made while tuning are listed in section 8.

## 1. Question

A store photographs a purchase bill. A failed-batch list is published. If a batch on the bill is on the list, how often does the tool let it through, and how
many innocent lines must a person look at to get there?

## 2. Mock recalls

Medicine makers test their recall procedure with mock recalls. We do one on every printed line:

1. The page is read once. The reading step never sees any list.
2. For each printed line, its true batch number and expiry are added to a copy of the real list. If the tool then answers "no match" for that line, or does not
   show the line at all, the batch was **missed**. The bill's own product name is not copied to the list: official lists mostly print the generic name, a bill prints the brand, and only our own method would profit from an exact copy.
3. For each line, a look-alike batch (one character different) is added instead. If the tool answers STOP SALE, that is a **wrong stop**.
4. With the real list untouched, every line sent to a person is an **eye check**.

No failed batch is added to a real or an invented bill. Three of our nine printed sheets carry one entry of the real list each, and the official list pages consist of such entries; a line whose batch really is on the list never counts as an innocent line. Every method gets the same pictures. Real bills are masked, list pages are damaged on purpose, and phone and invented bills are ours. Every printed line counts once.

**A skipped line is a miss for every method, warned or not.** Otherwise a reader that returns nothing and always warns would win. The warning has its own columns: how many of the misses stood on a page marked "a line may be missing", and on how
many pages a person must therefore count the lines.

**The headline uses the route that the app runs**, not the most expensive one. For each mock recall the batch is on the list before the app's rule decides whether to look again, exactly as in the app; a test compares the two line by line.

## 3. Pages

| Set | What | Splits | Truth |
|---|---|---|---|
| `bills` | 134 real distributor bills, public, CC BY 4.0, one chemist in one city, masked before any model reads them | dev 33 and holdout 33 for tuning and calibration, **blind 68** | Batch and expiry: blind bills checked by a person who had not seen Patram's output, starting from two drafts, one by plain OCR and one by Claude (Anthropic) reading the masked pages. Two people did it in two rounds (section 8, 26 December, 18:41 and 20:08): the rows on which both drafts agree were in the end shown one at a time to the second person, the others one by one to the first. About one row in twelve was shown with a mistake planted on purpose, and the report says how many of these were noticed; dev and holdout as read by Claude, unless a person checked them too. Name, strips and amounts: scored only on the lines that the set's author labelled, by the benchmark's rule. The set names every product on a bill, so a row that our OCR draft missed still enters the test |
| `lists` | pages of official failed-batch lists, drawn at 300 dpi and damaged | every third page for calibration, the rest test | PDF text layer; pages with a gap in the serial numbers are refused |
| `synthetic` | invented bills, 8 layouts, 9 kinds of damage and a clean scan | 60 tuning; **60 calibration of 200 and 100 test of 320 that were made**, the pages whose names have the smallest SHA-256 together with a fixed word (`configs/pages.json`, `data.picked`); layouts `reversed`, `voucher` and `handwritten` (a register in handwriting fonts) only in test | exact |
| `receipts` | CORD v2, public benchmark, photos of shop and restaurant receipts, CC BY 4.0 | **official test split, 100**; nothing is tuned on it, train and validation are not touched | the benchmark's own labels: every item row with its price |

Real pages carry the headline. They are from about 2020 to 2023, so they are scored against the complete list including batches that have expired since; the other sets use today's list. Synthetic bills fill the gaps: long bills, stamps over batch numbers, carbon copies, handwritten registers, unreadable photos.
Every second one prints one subtotal per tax rate, and one in eight has goods given free, because both can fool a check by addition.

**Public benchmarks.**

| Benchmark | Decision |
|---|---|
| [Real Indian Pharmacy Invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices), CC BY 4.0 | **Main public benchmark.** 134 real bills. Every tablet and capsule line is labelled with brand, strips bought and printed amounts, and a person confirmed all blind bills. We score by its own rule and split: a line is right when name, strips and amount are right. Its leaderboard gives 81 of 125 blind lines to the best model, from OCR text. Batch and expiry are not labelled, so we add them by hand for the mock recalls |
| [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), CC BY 4.0 | **Second check, for one claim only.** Shop receipts with every row and price labelled: are all printed rows read, and does the arithmetic notice when one is missing? No batch numbers. Run last, and left out if time runs short; the report says which |
| [DocILE](https://docile.rossum.ai/), business invoices with line items | Not used: research purposes only, behind an access form |
| [FATURA](https://zenodo.org/records/10371464), CC BY 4.0 | Not used: generated invoices from 50 templates, no medicines; our own invented bills are closer to the task |
| [SROIE](https://rrc.cvc.uab.es/?ch=13&com=tasks) | Not used: four fields per receipt and no rows, so a skipped row cannot be seen |
| DocVQA and other question sets | Not used: one answer per question shows nothing about what was left out of a table |

## 4. Measures

**The one comparison that decides, fixed before any run.** Failed batches missed per 100 mock recalls on the blind pages of the public bills (`bills`), **Aushank, as the app runs it** minus **Patram + fuzzy match + expiry**. Both see the same replies, each has its
setting from the calibration bills by the rule of section 5, and the 95% interval comes from resampling whole bills, with all photos of one sheet as one unit. We write "ours missed fewer" only if the whole interval lies below zero **and** an exact sign test over bills gives p below 0.05: with few misses the interval alone is too sure of itself (4 bills against 0 gives an interval below zero and p = 0.125).
Five more comparisons are fixed and always printed under the first, with the same two tests: against **Patram + fuzzy match + expiry, or token confidence**, the strongest simple rule on one look; against **Patram and plain OCR differ, or token confidence**; and against **All looks + fuzzy match + expiry**, plain, with doubt, and with a part of the OCR number allowed to match, which have the same evidence as ours. Only these last three can show that the doubt model itself adds something.
One more is described and decides nothing, because it was added on 26 December after the tuning bills had been read (there: 0 against 8 of 159 missed): ours against **Patram, page straightened, exact match**. It shows what the product as a whole adds to one look by the model, not what the doubt model adds.
Two costs always stand beside the misses: lines sent to a person per 100, and bills on which a person must count the lines per 100.
Beside each stands the best that the other rule reaches on these pages with no more eye checks than ours, its threshold picked after the fact; where several lines tie at that threshold, it gets the expected value of drawing among them. Everything else in the report describes; it does not decide.
The blind bills are few, about 170 lines, so this test can only find a large difference (section 4.1). The invented bills give the larger second test of the same comparison (section 4.2).

0. **Medicine lines read right on the public benchmark**, blind split, by its own rule, next to its leaderboard. Paired line by line with the recorded answers of the leaderboard models (exact McNemar test).
   `scripts/fetch_leaderboard.py` first has to reproduce every published total with our copy of the rule. The leaderboard models were given OCR text and we give the picture, and the table says so. Rows for Patram alone, plain OCR, all our looks, and the route that the app runs, which counts as ours.
1. **Failed batches missed per 100 mock recalls.** Main measure of the product.
2. **Eye checks per 100 innocent lines.** Always shown beside the first. The lines that a person is sent to, rows that nobody printed included, for every 100 printed lines whose batch is not on the list. So "3 per 100" is the same number of looks for every method, whether it skips lines or invents some.
3. Bills on which at least one batch would be missed.
4. Is every printed row there: rows found, pages with a skipped row, how many of those the arithmetic noticed, and how many complete pages it confirmed. On every set and on CORD v2.
   Lines dropped silently per 100, and the price of the warning "a line may be missing": pages on which a person has to count the lines, per 100.
5. Values read correctly, per field: product, batch, expiry, quantity, amount. A skipped line counts as wrong in every field. On the real bills only batch and expiry are scored here, because the other fields of our label file are unchecked OCR drafts;
   name, strips and amount come from measure 0.
6. Wrong stops per 100 innocent lines on the real list, and per 100 look-alikes. The same mock recalls with a list that gives the batch number only, because some entries lack an expiry.
7. Pages a minute, response time, cost per 1,000 pages, accuracy at 8 and 4 bits.

Intervals are 95%, from resampling whole bills. When a method misses nothing, resampling would give 0 to 0, so the upper end is the bound for whole bills instead (40 clean bills still allow 9%). Differences are paired: the same resampled bills for both methods. For our own system we also give an upper limit for the
mean share of lines missed per bill, valid however strongly the lines of one bill are linked. It describes bills like these and nothing else.

### 4.1 What the main comparison can and cannot show

Simulated on 25 December, again on 26 December for the smaller invented set, with the lines-per-bill of the tuning bills, 68 bills, 170 lines and the rule of section 4 (interval and sign test). The second figure has errors bunched on some bills. The error rates are assumptions taken from plain OCR, not from Patram. From `scripts/power.py`, in `results/power.json`.

| Missed per 100: reference, ours | Chance that "ours missed fewer" is written |
|---|---|
| 8 and 1 | 98%, 93% |
| 6 and 1 | 83%, 74% |
| 8.8 and 3.8 (plain OCR on the 64 tuning bills) | 84%, 74% |
| the same, but ours alone misses 1 per 100 | 59%, 54% |
| 5 and 1 | 64%, 54% |
| 7.0 and 4.3 (plain OCR on invented tuning pages) | 29%, 25% |
| 5.7 and 3.8 (plain OCR, against fuzzy or confidence) | 10%, 9% |
| 3 and 1 | 12%, 10% |
| 1.6 and 0.9 (slips of the recordings moved onto batch numbers) | under 1% |
| 0.6 and 0 (**what Patram did on the 64 tuning bills, 26 December**) | practically never: about one line in 170, and the test needs six bills |

- The sign test needs at least 6 bills on which ours misses less and none on which it misses more (p = 0.031; 5 against 0 gives 0.063). A gap of about 5 per 100, with no line that ours alone misses, is needed for 4 chances in 5.
- "No difference shown" is therefore the expected result if Patram reads these bills well. It does not mean that the two rules are equal.
- A result speaks for the bills of one chemist in one city and their suppliers. 68 bills come from 53 suppliers or files; resampling bills treats bills of one supplier as unrelated. The same comparison resampled by supplier (`group`) is printed beside it. It never decides.
- The labels of batch and expiry start from a plain OCR draft and a Claude draft. Where both agree the person sees the text of the drafts beside the picture, so a shared mistake can pass. This can favour rules that use OCR, ours among them.
- On other teams' recordings ours stops 46 of 47 wrong codes and the strongest simple rule 46, stopped for nothing 5.0 and 5.2 per 100. This shows no difference. One team gave 28 of the 47; on the 19 others both stop 18. Constants of both rules were chosen on these recordings.
- Listing several batches per line adds nothing: every extra recall is computed from the same reading, so the bill stays the unit. A test by line would assume that the lines of one bill are unrelated. The tuning pages may not be added, and invented pages may not be poured into the main comparison, where they would be 19 lines in 20.

### 4.2 Second analysis: the same comparison on invented bills

Aushank as the app runs it minus Patram + fuzzy match + expiry, on `synthetic:test` (100 pages), thresholds from `synthetic:calibration`, the same two tests. In the simulation, with pages treated as unrelated and no line reversed, a difference of 3 against 1 per 100 is found nearly always, 1.6 against 0.9 in 76 of 100 cases and 1.5 against 1.0 in 46 of 100 (with all 320 pages: nearly always).
Its sentence always says "on invented bills". It is never offered in place of the main comparison and never changes its wording. We made these pages, and the interval holds for this generator only. The same comparison resampled by layout (8 layouts) is printed beside it.
`lists` (16 test pages from 2 files) is described and decides nothing.

### 4.3 Second analysis: where Patram is silently wrong, and what catches it

**Pages.** `bills:blind`. `synthetic:test` is shown the same way, under its own name, with exact labels.
**Reading judged.** Patram's one look at the straightened page. It is the same reading for every signal.
**A value** is one field of one labelled printed line: batch and expiry from our checked labels (legible values), and name, strips and amount from the benchmark's person-confirmed lines, matched by the benchmark's own rule. A labelled line that this rule leaves without a partner is paired with a left-over row of the same strips and amount, so that a misread name is one wrong value and not three skipped ones.
On `synthetic:test` all five fields come from the exact labels, and lines are paired as in the mock recalls.
**Wrong:** the value differs from the label (batch and expiry compared as in `codes.py`; name, strips, amount as in `bench.py`), is empty, or the line is not shown. An empty value is wrong but not silent: a person sees the gap, so every signal counts it as flagged and as caught, token probability included.
**Silently wrong:** wrong, and Patram gave it with no mark of its own: no blur or unreadable tag and no "null". A skipped line is silent.

**Headline number:** batch numbers silently wrong per 100 labelled lines, misread and skipped also shown apart, with its interval from resampling bills (the bound for whole bills if there are none). It describes Patram. No test belongs to it. The same figure is shown for the other four fields.

**Signals.** None sees a label. Each flags values for a person.

| Signal | Flags a value when |
|---|---|
| abstention | the page look or the abstention look leaves it empty or tags it, or (batch) names its row as unclear |
| token probability | its least probable token is unsure: score 1 minus that probability |
| strips | the strip look reads it differently, or only one of the two looks has it |
| OCR | plain OCR reads it differently, or only one of the two has it |
| arithmetic | the page look alone does not prove the row count: every value of the page |

A row that only the other look has is a flagged row and counts in the cost, in every field that is scored. If it is a labelled line that Patram skipped, the skipped values are caught. If no label knows it, it is cost alone, except creams, syrups and injections on the benchmark's fields, which that set names but does not label.
For every signal and field: values flagged per 100, wrong values caught out of how many, and wrong values left per 100 values not flagged (risk) with the share not flagged (coverage). Token probability gets the whole risk-coverage curve, and its row is given at the limits 0.35, 0.70, 0.90 and 0.99. The union of the first four is shown with its cost, with the token limit 0.35, the one that the app uses.
**Our matcher** needs a list, so it is not ranked with these. It has its own row, batch only: of the silently wrong batch numbers, how many the app's rule, and how many Patram + fuzzy match + expiry, still stop or send when the true batch is listed, with the eye checks of each.

**The one test.** It is made on `bills:blind` alone; on `synthetic:test` the same figures describe. OCR against token probability: share of Patram's wrong values caught, the five fields pooled, at the same number of flagged values. In each field token probability flags as many values as OCR does, the most doubtful first; values tied at the cut share the remaining flags equally. A row that only OCR has uses one flag; a skipped line has no token and cannot be flagged by it.
Unit: the bill. Both must agree: an exact two-sided sign test over the bills on which one catches more than the other (less than half a value, which only the sharing of ties makes, counts as none), p below 0.05, and a 95% interval of the difference, from resampling bills, that does not hold 0. The difference must also have the same sign on name, strips and amount alone, whose labels never saw our OCR draft.
**Nothing is shown** if any of the three fails: the words are "no difference shown between the two". It is also nothing shown for a signal if the share of wrong values it catches is not above the share of all values it flags (interval of that difference holds 0). A field with fewer than 10 wrong values is given as counts only. Without token probabilities, or if one of the five fields has none, the test is not made, and the report says so.
No other pair of signals is called better. With 10 wrong values a gap of 40 points is found about once in 6 times, with 20 about once in 2, with 40 about 9 times in 10 (simulated).

### 4.4 Several comparisons, and equal cost

- The first comparison of section 4 decides alone and needs no adjustment.
- "Fewer than" one of the other five rules is written only if its p, adjusted by Holm's method over the five, is below 0.05 and its interval lies below zero. A comparison that cannot be made counts there as one that failed. "More than" one of them is not adjusted: the adjustment guards against claims in our favour. "Fewer than every simple rule" is written only if all five comparisons pass unadjusted.
- Sections 4.2 and 4.3 each have one test, and its sentence names its pages and its question. The tables of the single sets, and those at equal eye checks, print differences without a verdict.
- "Fewer" is about misses, and the thresholds were set on other bills, so the eye checks on the test pages can differ. If a rule, at no more eye checks than ours (threshold picked after the fact), misses as few as ours or fewer, the same sentence says so.
- The McNemar p values against the leaderboard models treat lines as unrelated and there are many of them. They describe.

## 5. Baselines and the one rule for all

All methods draw on one recording of replies; the table in the report names the looks that each may use, and two simple rules get the same looks as ours. On the calibration split, among the settings that send **at most 3 of 100 innocent lines** to a person, each method takes the one that misses
the fewest failed batches; if several tie, it goes half-way, in its own score, between the most careful and the least careful of them. The test split is only scored. The app takes the setting of its own route from the same run.

A call to the model that failed is asked again. As long as one is missing, no result is written. A request that the server refuses for good is recorded as such, counts as a page that could not be read, and is listed in the report. So is a reply without a usable table.

| Method | What it stands for |
|---|---|
| Patram, page as it arrived, exact match | doing nothing special |
| Patram, page straightened, exact match | the same with our page clean-up |
| Patram with its own abstention | asking the model to say what it cannot read |
| Patram + token confidence | the usual strong baseline |
| Patram + look-alike guard | 0/O, 1/I/L, 5/S and 8/B count as equal: the rule of an earlier tool for the same list, [Nazar](https://github.com/pranshurastogi/Nazar), where a person types the number |
| Patram + fuzzy match | one wrong character allowed |
| **Patram + fuzzy match + expiry** | what a competent developer writes first. Differences are quoted against this. Lines at the same distance are ordered by the least certain token, because whole edits are too coarse for a budget of 3 |
| Patram + fuzzy match + expiry, or token confidence | the strongest simple rule we know: within one edit with the same expiry month, or an unsure token, sooner when a listed number is one or two characters away |
| Plain OCR + fuzzy match + expiry | is Patram needed at all? |
| Patram and plain OCR differ, or token confidence | a person looks wherever two independent readers disagree, the least certain first: what is left for a doubt model then? |
| All looks + fuzzy match + expiry | equal evidence: does the doubt model add anything? |
| All looks + fuzzy match + expiry, or doubt | the hardest rival: the strongest simple rule with every look that ours has. Where no two looks agree, it takes the doubt as at least one half |
| All looks + fuzzy match + expiry, a part of the OCR number counts | the plain rule on all looks, which also looks for the listed number inside a longer OCR reading, or the other way round, as ours does. A match of a part costs half an edit; chosen on invented tuning pages |
| Aushank without token probabilities | what is left if a server gives none |
| Aushank without the OCR witness | what Patram does alone |
| Aushank, every bill read twice | all looks, doubt model |
| **Aushank, as the app runs it** | the same, but strips and spelling only for bills with an unproven line count, a line without a batch number, or a listed batch close by. This is the cheaper route, and the headline |

If the server gives no token probabilities, "Patram + token confidence", the two one-look rules that end in "or token confidence" and "Aushank without token probabilities" are left out and the report says so. "Patram and plain OCR differ" stays in, without its second half.
Three more rivals stand in the tables: the weighted edit distance (cost by look-alike characters), the same or token confidence, and record linkage after Fellegi and Sunter, each on one look and the last two on all looks. They describe; the fixed comparisons stay five.

**Changed late, and said here so that nobody has to find it.** Until 26 December, 18:01 IST, this line read: "If one of the simple rules does as well as the doubt model, the product uses the plain rule and the report says so." The first real tuning result (17:34 the same day) had met that condition: a plain rule on all looks missed as few failed batches as ours, none, with fewer eye checks (0.0 against 0.61 per 100 after the repairs).
The person then decided that the strongest rule on the tuning evidence taken together is used, however complex. That is the doubt model: equal on the real bills, better on invented pages read by plain OCR (section 8). It was fixed before the freeze and before any test page was read. The plain rule stays among the five fixed comparisons, and if it does as well on the test pages, the report says so in the same sentence.

## 6. Order of runs

1. Trying changes: `evaluate.py --live --tune-only --on dev --sets bills --out results/try1` (or `--on tune --sets synthetic`). Then calibration pages:
   `evaluate.py --live --tune-only --out results/gate`. As often as needed. Every change is logged.
2. Freeze: `tools/freeze.sh`. The fingerprint (SHA-256) of `LOCKS.json` is noted before step 3 and published with this repository.
3. Test run, once: `evaluate.py --live`, on our own server with the pinned weights: all 68 blind bills, the 16 list pages, 100 invented pages and 100 receipts. Replies to calibration pages that were recorded before the freeze are used again where question, picture setting and model are the same.
4. Second pass, right after it: `evaluate.py --live --fresh --sets bills,lists --out results/rerun`, so all 68 blind bills and the 16 list pages once more, with the thresholds of the first pass, compared by `tools/agreement.py results results/rerun`. The worse of the two passes is quoted next to the first. Invented pages and receipts are read once.
5. Only if money is left after both passes. Precision: the blind bills through Transformers at bf16, 8 bits and 4 bits, same machine:
   `PATRAM_PRECISION=4bit python evaluate.py --live --backend transformers --sets bills --out results/quant/4bit`.
6. Speed: `scripts/speed.py` on the stated GPU, 200 pages at full queue and 20 pages one at a time. The pages are tuning pages, used again until there are enough.

## 7. What would count against us

Published whatever it is: every missed batch with what each look read; pages dropped by masking; cut-off replies; the case where plain OCR wins; the result by layout (invented pages) and by damage, ours and the reference;
the failure of any part to earn its place.

## 8. Changes made while tuning

Format: date, change, before and after on calibration pages, kept or dropped.

- 25 December, before Patram had answered us once: we read what another entrant (pakka) had published about plain Patram on the 68 blind bills of this set: 8 wrong of 235 quantities and amounts, mostly pack sizes read as quantities. Nothing in our requests or settings was changed because of it.
  If the same slip shows on dev or holdout, the request for the quantity may name the pack size, and that change is then listed here.
- 25 December, before Patram had answered us once: the curve from a token's probability to the chance that a character is wrong was fitted on 1,857 codes that the real model had read for other teams on invented invoices and hospital bills (`data/public_readings`, `scripts/real_readings.py`).
  No medicine bill and no batch number is among them. The look-alike guard was added to the baselines on the same day.
- 25 December, before Patram had answered us once: the same recordings showed that a wrong answer is sometimes another text altogether, and that Patram's least certain token gives it away. Such a number now gets a second look (below a probability of 0.35), and its chance of being another text, from the same recordings, is part of the score.
  On 1,260 recorded codes this raised the wrong readings at which our rule stops from 40 to 44 of 47, with fewer stops for nothing (3.5 instead of 4.5 per 100). Curves and settings for each team's codes came from the other teams.
- 25 December, before Patram had answered us once: an independent review found the reference baseline too coarse, a strong baseline missing, and a verdict that could rest on four bills. All three are corrected in sections 4 and 5. The stronger baseline stops at 37 of the 47 wrong readings, where the two halves of it had stopped at 23 each and ours at 44.
- 25 December, before Patram had answered us once: the review's checks showed that plain token confidence does as well as our rule on short codes when mistakes are rare. Reason: our score took every other batch number for a random text, but makers count upwards, and 17 of 100 listed batches have a listed neighbour of the same maker one character away.
  The score now holds that second explanation. How two neighbours differ comes from the official list; how often an innocent batch has a listed neighbour comes from the tuning bills (4 of 153). On the recorded slips moved onto batch numbers the change helps where mistakes are frequent and changes nothing where they are rare.
- 25 December, before Patram had answered us once: a red team with hand-made replies found fourteen defects, eleven of them ways to a false all-clear (a private note, `tests/test_redteam.py`). All are fixed. The largest: a date or a price beside the batch number in one cell hid a listed batch; a few entries of the official lists hold two batch numbers or a remark and could never be found;
  a line whose batch number only plain OCR had read was cleared; probabilities were lost when a server split one character. On the labels of the tuning bills, taken as a perfect reading, none of the new rules sends a line to a person (one of 159 legible lines goes there, for a listed neighbour).
- 25 December, before any run on a test page: the main comparison takes the public blind bills alone. Before, it pooled them with our own phone photos, and we could have taken any number of those of nine sheets that we designed ourselves. The photos are still reported in their own table. The public benchmark's rule that an answer of more than twelve items counts as empty now holds for our answers too.
- 25 December, before Patram had answered us once: three changes to the score, judged on other teams' recordings with one team left out at a time. A lost or added character now follows the doubt beside it. The chance of a slip in the whole number has its own curve from the same recordings, because characters of one token go wrong together.
  A neighbour in a maker's series may differ in two of the last three digits, and only a sure reading is taken for one. At a target of 3 stops in 100 the rule stops at 45 of the 47 wrong readings, before 44, with 3.7 stops for nothing per 100, before 3.5; at a target of 2 it is 45, before 41. With 47 mistakes such differences prove little, and about a dozen variants were tried on them.
  The two shares for lost and added characters were not fitted anew for each team; half or double of them gives the same 45. On simulated slips the misses fall at every error rate we tried. On plain OCR of the 64 tuning bills nothing changes. Kept.
- 25 December, the same day: a background learned from the order of letters was tried and dropped. It stopped at 41 instead of 45 at a target of 2 stops in 100.
- 25 December, the same day: the strongest simple baseline was made stronger. It now looks sooner at a number one or two characters from a listed one, and stops at 43 of the 47, before 37, with 4.0 stops for nothing per 100. Its two constants were chosen on those same recordings. By calculation on real batch numbers it misses fewer than ours where mistakes are rare, and more where they are frequent.
- 25 December, the same day: a second attack on the code found that the wider series, two of the last three digits, opened a new way to a false "no match". With both digits misread at a probability of 0.6 each and the right expiry, 90 of 100 failed batches passed at equal eye checks, against 28 before that change.
  Now such a neighbour counts only where Patram gave probabilities and both digits stand above 0.98: 3.6 of 100 pass. At 0.90 the result is the same, except that digits at 0.98 pass again. 0.98 was chosen. No other kind of slip we tried got worse, and the counts on the recordings stay 45 of 47 at 3.7 stops for nothing per 100. Two digits misread with full confidence still pass, 99 of 100: no rule on the text can see them.
  Measured by simulation: 250 listed batches with invented slips, 500 other listed batches taken off the list in the place of innocent ones.
- 25 December, before Patram had answered us once: a review by an independent reader found that ours saw up to four kinds of looks and the strongest simple rule only one. Two rivals were added and stand beside ours in every comparison: that simple rule with all looks, and "a person looks where Patram and plain OCR differ". They have no constants fitted to bills.
  The same review found that without the team that gave 28 of the 47 recorded mistakes, ours stops 17 of 19 and the simple rule 18 of 19. The public texts say so.
- 25 December, before any reply of Patram to us was seen and before any run on a test page: sections 4.1 to 4.4 added. The main comparison is unchanged. Two second analyses are fixed (invented bills; where Patram is silently wrong), with Holm's adjustment for the four other rules and a sentence about equal cost.
  Two stale sentences of section 4 are corrected: the code already compares against five rules, not three, and the main comparison takes the blind bills alone. No threshold, prompt or setting changes.
- 26 December, before any reply of Patram to us was seen: a block model for the OCR reading (`affix = 0.01`). On 400 invented pages made for the purpose (seed 7711), with the rule written down first: ours 3.91 missed per 100 without it, 2.28 with it, the strongest one-look rule 4.49 at more eye checks. Kept. `results/ocr_fresh_plain.json`, `results/ocr_fresh_block.json`.
- 26 December: stronger rivals added to the tables (confusion-weighted edit distance, Fellegi-Sunter record linkage), and every method is also shown at equal eye checks. The thresholds are now chosen on a finer grid that leaves out lines stopped at every threshold. The pre-registered comparisons of section 4 are unchanged.
- 26 December: two experiment switches for Patram (`scripts/look_ab.py`: markdown tables, more tiles), both off.
- 26 December: the freeze was moved to three hours after the first real tuning numbers, 27 December 20:00 IST at the latest. It was moved before Patram had answered us once and before any test page was read by a model for scoring, so that the reading of real replies can be repaired.
- 26 December, before any reply of Patram to us was seen and before any run on a test page: `evaluate.py` was held against sections 3 to 7 of this plan sentence by sentence. **The main comparison is unchanged**: same pages, rules, thresholds, interval and sign test. What the plan promised and the code did not do is now done:
  Holm's adjustment, the sentence about a rule that does as well at no more eye checks, the intervals by supplier and by layout, the second analysis on invented bills, the headline of silently wrong batch numbers, the one test of section 4.3, and the result by layout and by damage. Tests: `tests/test_riskcover.py`, `tests/test_match_extra.py`.
  Where the plan was unclear it now says what is done (sections 4 to 5): empty values, rows that only the other look has, a misread name, ties, the token limit of the union, labels on invented pages, comparisons that cannot be made, and which rules are left out without probabilities.
  Two sentences are stricter than before. The one test of section 4.3 is made on the public blind bills alone. Tables of single sets no longer print a verdict. The number of eye checks that the other rule gets is no longer rounded; the rounding could take a hundredth of a line from it.
- 26 December, after the first replies of Patram on invented tuning pages had come, before `evaluate.py` had scored any of them and before any run on a test page: eye checks are counted per printed innocent line. Until then the divisor was the innocent rows that a method shows. A method that adds rows, as those with plain OCR do, ours among them, could then send more lines at the same rate.
  This holds for the budget of 3, for the tables and for the comparisons at equal eye checks. The rules, pages and tests of section 4 stay as they are. Found by our own red team.
- 26 December, before Patram had read a real bill for us: red team, round 3 (a private note). Its first finding: our lead with plain OCR came mostly from an idea that no rival had been given, looking for a piece of the next cell in the reading. That idea is now a rule of its own among the rivals ("a part of the number counts") and a fifth fixed comparison.
  Until this is shown otherwise on new pages, no text says that our matching beats the best other rule on OCR readings. Eye checks are now counted per printed innocent line, the same number of looks for every method.
- 26 December, the same time: ways to a false "No match" closed. Every piece of a batch cell is compared, not only the joined text. A number that stands on the list is never cleared, short ones included. Rows of print far above the lines read overrule a sum that agrees. One batch number on two strengths of a brand goes to a person. A date with the month first is read or left open.
  Cost on the 174 lines of the tuning labels, taken as a perfect reading: 16 lines go to a person, before 14.
- 26 December, before any real bill read by Patram had been scored: the confirming run on 300 invented pages of seed 90417 (`results/compare_confirm.json`, plain OCR, no Patram). The rule for it was written before (a private note): the first 300 pages, or as many as were read at 15:00 IST. All 300 were read by then.
  An own slip rate for the OCR witness: 1.85 missed per 100 at 3 eye checks, 2.01 without it, 3 pages better and none worse, no more wrong stops, fewer eye checks at its own threshold. Kept, not shown to be better (p = 0.25). An order for the lines when looks are short: at 1 and 2 eye checks ours misses 3.04 and 2.27, the best other rule 3.73 and 2.84; no line changes at 3 or 5. Kept.
  Between writing the rule and this run the defects of red team round 3 were repaired, in both arms alike, and the rival that counts a part of the number was added. Against that rival ours misses 1.85 against 2.40 at 3 eye checks, 14 pages better and 2 worse, p = 0.004. This comparison was not the one written down before.
  On the 400 pages of seed 7711 the same two rules had shown no difference (2.26 against 2.49, p = 0.18, before these two changes). Both are always reported together. Same generator, made by us, and no Patram: nothing here speaks about real bills.
- 26 December: the count on other teams' recordings was made again with the rules as they are now. Ours stops 46 of 47 at 5.0 stops for nothing per 100, the best simple rule 46 at 5.2. The earlier 45 against 43 is no longer true and is taken out of the texts that speak of today; entries above keep the numbers of their day.
  The comparison on tuning pages with plain OCR (`results/compare.json`) was made again after the two changes to the matcher. On the 64 real tuning bills ours misses 1.89 per 100 at 3 eye checks, the best other rules 3.14 (fuzzy match with expiry, record linkage): 3 bills better, 1 worse, p = 0.625, no difference shown. No Patram in it.
- 26 December, after the first complete reading of the 64 real tuning bills by Patram (bf16, A30; labels not yet checked by a person), before the freeze and before any test page was read by a model. Three repairs in how the lines of one page are put together, on recorded replies:
  a quantity or rack column taken for serial numbers no longer sends a whole bill to a person, if the amounts add up and the OCR counted exactly the rows that were read; one line and its total rounded to a rupee agree under the same condition; a row that OCR read with the same batch number and amount is not shown as a second line. A date or a pack size in the batch column is no batch number.
  Before and after, app route: failed batches missed 0 and 0 of 159, lines sent to a person 3.07 and 1.84 per 100, bills on which a person must count the lines 39.7 and 22.2 per 100, printed rows found 99.39 and 100 percent. The plain rule on the same looks (fuzzy match and expiry, a part of the OCR number counts): 0 missed at 0.0 before and 1.23 after; the dates that are no longer batch numbers now send two lines there as well.
  The table "Is every printed row there?" pairs a labelled row whose batch nobody could read by its name, for every reader alike: one row had been counted as skipped that was read.
- **26 December, 18:01 IST, protocol amendment, approved by the person before the freeze and before any model read one of the pages concerned.** Reason: the GPU money (Rs 200 in total, Rs 300 stay in the account) does not pay for all pages.
  Invented bills: 60 instead of 200 calibration pages and 100 instead of 320 test pages. Rule: the pages whose names have the smallest SHA-256 of "word|set|name" with the word in `configs/pages.json`. Neither the content, the difficulty nor any reply had a part in it, and the word was written down once and not varied. All 8 layouts are among the 100.
  Kept whole: all 68 blind bills in both passes, the 16 list pages in both passes, the 100 receipts, the public benchmark and its rule. Read once instead of twice: invented pages and receipts. The first pass uses the replies to calibration pages that exist already, and the second pass takes the thresholds of the first.
  Price of it: the second analysis (section 4.2) finds only larger differences. The one comparison that decides (section 4) is untouched. The phone photos are taken out, because none were made.
- 26 December, before the freeze: which matching rule the product uses. The plan said: the plain rule if it does as well. The person changed this to: the strongest rule on all tuning evidence, however complex. The evidence:
  64 real tuning bills read by Patram: doubt model, plain rule with a part of the OCR number on all looks, and record linkage on all looks each miss 0 of 159 (at 0.61, 0.0 and 0.61 eye checks per 100): no difference. Invented pages read by plain OCR, at 3 eye checks: doubt model 1.85 against 2.40 for the best other rule on the 300 confirming pages (p = 0.004), 1.94 against 2.49 on 400 pages seen before (p = 0.002; the same pages had given 2.26 against 2.49, p = 0.18, before two changes to our rule).
  60 invented calibration pages read by Patram itself (read at 18:10 to 18:31 IST, after the rule had been chosen): doubt model 1 of 549 missed at 1.46 eye checks per 100; the plain rule on all looks 6 at 0.0 (at 3 eye checks 5; 3 pages better, 0 worse, p = 0.25: not shown); one look with fuzzy match and expiry 21 at 0.91 (8 pages better, 0 worse, p = 0.008). Recordings of other teams: 46 and 46 of 47. So the doubt model stays: equal on real bills, better on invented ones. That the real bills show no advantage is said wherever the rule is named.
- 26 December, before the freeze, on recorded replies of the 64 tuning bills: a row that only OCR saw and that has neither a medicine name nor a batch number is no line (it was a ledger below the table; the count of printed rows still holds it). Subtotals of tax rates no longer speak against a total that agrees, if OCR counted exactly the rows that were read.
  Before and after, app route: lines sent to a person 1.84 and 0.61 per 100, bills on which a person must count the lines 22.2 and 17.5 per 100, failed batches missed 0 and 0 of 159, printed rows found 163 of 163 both times.
- 26 December, before the freeze: red team round 4 tried to make today's changes clear a line or a bill that must not be cleared. Seven defects, four of them brought in or left open by the changes above, all repaired and kept as tests (`tests/test_redteam3b.py`):
  a first column that can be a series (2, 3, 4) stays evidence of a skipped line even if the rows were counted, because the count is made inside the table that Patram pointed at; pieces of one cell count as one look; the item count of one bill does not excuse a second bill on the same photo; two rows of OCR never become one; a listed number that stands letter for letter beside something else in the cell goes to a person;
  a row counts as found in our table only if its name agrees. While reading a settings folder that agent saw the names and the mask rectangles of 14 blind bills. It saw no picture, label or text of them, and nothing of it was used.
  The page look, not the strip, is now believed when two looks at the same row disagree. The words of the questions to Patram are unchanged.
  Before and after all of this (first complete run against now), tuning bills, app route: lines read right on the public benchmark 119 and 126 of 132 (one look of Patram: 124), batch numbers right 93.7 and 94.3 percent, lines sent to a person 3.07 and 0.61 per 100, bills on which a person must count the lines 39.7 and 23.8 per 100, failed batches missed 0 and 0 of 159. The changes were found on these same bills, so less may be left of them on the blind ones. For the same reason every comparison with the leaderboard on dev or holdout is a tuning figure, and only the blind split is quoted.
- 26 December, before the freeze, on recorded replies of the 60 invented calibration pages and the 64 tuning bills: a row that only OCR gave is taken out again if Patram had read that printed row already. Evidence for it is needed: the lines of Patram alone add up to the total and are as many as the printed rows, or Patram, asked to spell the number in that row, gave that of the line beside it, which has no row of OCR. A row without a price always stays, because a free line changes no sum.
  Four digits behind a dash (MRCL-7645) are no number of their own. Before and after, invented pages, app route: lines sent to a person 2.37 and 1.46 per 100, bills on which a person must count the lines 10.0 and 0.0 per 100, missed 1 and 1 of 549, lines shown that nobody printed 11 and 4. Real tuning bills: unchanged (0.61, 23.8, 0 of 159).
- 26 December, 18:41 IST, before the freeze: the label check of the blind bills, first round. All 181 rows were answered. 140 of them stood on 31 screens because both drafts agree, with 11 planted mistakes among them; none of the 11 was noticed, and 16 of the 31 screens took less than two seconds a row. So these 140 rows do not count as checked. They are asked again, one on each screen, with other planted mistakes. The 41 rows typed one by one stay: 32 read, 4 not readable, 5 no medicine line.
  Three of the 41 are asked again as well: an expiry with a month 18, and two rows of one bill with nearly the same number. Whatever comes of the second round, both results are published. If it is not made, the report says how many rows nobody checked. Nothing in the reader, the matcher or the settings was looked at or changed because of these answers.
- 26 December, 20:08 IST, before the freeze: the label check of the blind bills, second round, by a second person who, as the team states, worked by hand and without help from an AI. Nobody had seen a reading by Patram of these pages, because there is none.
  All 151 screens and 4 single rows were answered, with 14 seconds a row in the middle. 10 of 11 newly planted mistakes were noticed. Seven real rows were first marked as different and then confirmed unchanged. All 181 rows of the drafts now have an answer by a person: 172 read, 5 not readable, 4 no medicine line. 144 of these answers come from the second person, 37 from the first.
  One row (a bill that is held back, line 6) had contradicting answers: no line there, and then the number of another line of that bill with another expiry. Rule, for any such row: it counts as printed, and its number as not readable, so no method gains or loses by it. The first round, with 0 of 11 noticed, stays on record in `data/labels/checked/blind.planted.jsonl`.
  Nothing in the reader, the matcher or the settings was changed after the first of these answers had come in.
