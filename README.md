# <img src="docs/figures/aushank-mark.svg" width="36" alt=""> Aushank

<!-- name -->
*Aushank* (औषांक) is an invented word: *aushadh*, medicine, and *ank*, number. Between them you hear *shanka*, doubt.
<!-- /name -->

**The alert came today. Did we buy this batch?**

Aushank reads a medicine purchase bill with Patram 1.5 and shows which lines could be a batch that failed a government quality test. A person looks at those lines and decides.

Patram Innovision Hackathon by BharatGen. Track 4, Built for Bharat.

<a href="https://youtu.be/fckd92ERg7s"><img src="docs/figures/button-film.png" height="44" alt="Watch the film on YouTube"></a>&nbsp;
<a href="https://agdanish.github.io/aushank/"><img src="docs/figures/button-demo.png" height="44" alt="Open the demo in the browser"></a>

[![Play the film of Aushank on YouTube: an invented bill under a magnifier, one batch number marked, and the warning STOP SALE in the app](docs/figures/readme-film.jpg)](https://youtu.be/fckd92ERg7s)

*The film, three minutes. The bill is invented, and the list entry that it meets is simulated.*

**[Film](https://youtu.be/fckd92ERg7s)** · **[Demo](https://agdanish.github.io/aushank/)** · **[Quick Start](#start-in-seconds)** · **[Two-Page Write-Up](docs/WRITEUP.pdf)** · **[Results](docs/EVALUATION.md)** · **[Judge Index](JUDGE_INDEX.md)** · **[Limits](docs/LIMITATIONS.md)**

The demo is a **Recorded Patram Demonstration, Included Samples Only**. It reads no upload. For your own bill, see [Read Your Own Bill](#read-your-own-bill).

## Start in Seconds

Unzip `Aushank-Source.zip`, or clone this repository. No account, key, model or graphics card is needed for the samples.

| System | Start |
|---|---|
| Linux | `sh aushank.sh` in the folder |
| Windows | double click `Aushank-Windows.cmd`, or type `py launch.py` in the folder |
| macOS | double click `Aushank-macOS.command`, or `sh aushank.sh` in Terminal |

The browser opens on `http://127.0.0.1:8080` or the next free port. The first start needs the internet for about 200 MB of libraries and 1.5 GB of free disk. After that the samples work offline. Your Python 3.10 to 3.14 is used; if there is none, the start file fetches one into its own folder.

**Check our main result.** This scores the stored replies again, without a model:

```bash
python3 launch.py results
```

On Windows write `py` for `python3`. It takes about 90 seconds and ends with `Everything recomputed is the same.`

<details>
<summary><b>What was tried on which system, and what to do when Windows or macOS blocks the file</b></summary>

- **Linux:** started, all seven samples answered, all tests run inside the package.
- **Windows and macOS, automated:** GitHub's own Windows and macOS machines started the app with `python launch.py`, and all seven samples answered ([runs](https://github.com/agdanish/aushank/actions/workflows/launch.yml)). Nobody double clicked there.
- **Windows, by hand:** one Windows 11 computer of the team started an earlier build with `py launch.py`. Smart App Control blocked the double click there.
- **macOS, by hand:** the team reports a start. We hold no record of it.
- The files are not signed. Leave the protection of your system on. Windows: use `py launch.py`. macOS: System Settings, Privacy & Security, "Open Anyway", or `sh aushank.sh`.

[Quickstart with every detail](QUICKSTART.md). The same start as native programs: [`launcher`](launcher/README.md).

By hand:

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app/server.py --recorded                  # the product with sample bills, at http://127.0.0.1:8080
python reproduce.py eligible                     # the main table below, computed again from recorded replies
python reproduce.py                              # every result, value by value: about 6 minutes on 4 processors
```

<!-- fill:recorded -->
No GPU needed. The replies of the model are recorded in this repository.
<!-- /fill -->

</details>

## Why It Matters

India's drug regulator [publishes failed samples as monthly alerts](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2349673). An alert names a medicine and its batch. A shop may have bought that batch months ago, and the number may stand only on the wholesaler's paper bill. In a [survey of 56 pharmacies in Ujjain](https://www.jrnls.org/jppcm/13/2/368) 37 had no digital billing or stock system.

One misread character is enough to pass a failed batch, and nobody notices. So Aushank keeps the doubt visible: it shows the printed line, both readings and the entry on the list, and asks.

**For whom:** the person who files bills in a pharmacy, a hospital store or a distributor. **Where it fits, and what nobody has shown yet:** [Impact](docs/IMPACT.md).

## The Evidence at a Glance

A registered test on synthetic bills. A miss is a listed batch that passes with nobody asked.

<!-- fill:main-table -->
| System | Failed batches that slip by, of 3354 | 95% interval, per 100 | Lines a person must check, of 3354 |
|---|---|---|---|
| Patram 1.5, exact search in the list | 257 | 5.81 to 9.8 | 9 |
| Patram 1.5, tolerant rule: one character may differ if the expiry agrees | 100 | 1.81 to 4.38 | 25 |
| Plain OCR, exact search | 342 | 8.37 to 12.13 | 31 |
| Plain OCR, tolerant rule | 93 | 2.05 to 3.59 | 51 |
| **Aushank:** Patram, plain OCR and rules | 26 | 0.4 to 1.23 | 63 |
<!-- /fill -->

**67 fewer misses than plain OCR with the tolerant rule, and 12 more lines to check.** The count assumes that a person answers each flagged line correctly.

What stands against it:

- **We drew these bills.** No figure here is a rate for real bills.
- **A correction in favour of plain OCR.** A filter of ours had dropped 13 of its rows. With every row it misses 85, not 93.
- **The app ships with another limit.** With it 28 slip by, at the same 63 lines. Questions added later are not in this test.
- **Bad pictures hurt it badly** ([by kind of damage](docs/EVALUATION.md)). <!-- fill:damage-short -->
On 216 simulated bad pictures of 24 invented bills Aushank let 127 of 1,539 batches slip by (8.3 of 100), although it asked for 399 lines. On the undamaged pictures of the same bills it let 0 of 171 slip by. Worst was strong blur: 44 of 171
<!-- /fill -->
- **People.** With our earlier screen two members of the team named 5 of 20 listed batches, by hand 16 of 20. The new screen is untested, so we claim no gain.

<details>
<summary><b>How it was counted, and the registered tests</b></summary>

<!-- fill:main -->
We put every batch number of 340 new invented bills on the failed list, one at a time, and counted how often it goes through without anybody being asked. Nobody had seen these pages, and the rules were fixed before one was scored. **With the same tolerant search, plain OCR alone let 93 of 3,354 slip by, Patram alone 100, and both together in Aushank 26.** For that a person had to check 63 lines (1.88 of 100), against 51 and 25. Exploratory, with limits set afterwards so that each asks for 67 lines: 91, 99 and 25. Patram with a plain exact search let 257 slip by.
<!-- /fill -->

<!-- fill:main-short -->
3 of the 4 registered comparisons say fewer: Aushank against Patram with an exact search (p < 0.0001); Aushank against plain OCR with the tolerant rule (p < 0.0001); Aushank against Patram with the tolerant rule (p < 0.0001).
<!-- /fill -->

**What was tested, and what ships.** Patram read these pages with 8-bit weights on a processor. The test takes its limit from invented pages; the limit that ships was set on real bills, and with it 28 slip by instead of 26, at the same 63 lines. The app also asks some questions that were added later and have no measured benefit: on 100 invented pages seen before, 56 more rows of 1,124 beside the 29 of the tested rules ([product](docs/PRODUCT.md)).

Against Patram alone most of the gain, 61 of 74 fewer slips, comes from three drawn kinds of page.

</details>

<details>
<summary><b>The same work for everybody (exploratory)</b></summary>

<!-- fill:main-budget-short -->
| A person checks at most | Plain OCR alone | Patram 1.5 alone | **Aushank** |
|---|---|---|---|
| 2 of 100 lines | 91 slip by (67 lines) | 99 slip by (67 lines) | 25 slip by (67 lines) |
| 3 of 100 lines | 86 slip by (93 lines) | 99 slip by (98 lines) | 22 slip by (88 lines) |
| 5 of 100 lines | 85 slip by (135 lines) | 86 slip by (167 lines) | 22 slip by (88 lines) |

**Exploratory, not a registered test.** Tolerant search for all three. Each limit was moved afterwards on these same pages as low as the work allows, so every column is flattered in the same way, and no interval or p value belongs to this table. The registered comparisons above use limits fixed on other pages.
<!-- /fill -->

With every row that our filter had dropped, plain OCR has 82 instead of 91 in the first row ([how we found it](docs/EVALUATION.md)).

</details>

<details>
<summary><b>What Patram 1.5 contributes, and what other people's documents show</b></summary>

Patram sees the page, so it knows which number belongs to which row. <!-- fill:cord -->
On the public benchmark [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (official test part, 100 photographed receipts, 268 item rows, CC BY 4.0) Patram read 262 of 268 prices right in the right row, rows made from plain OCR 215. Even counting every price that stands anywhere in the OCR text, OCR reaches 233. Name and price together: 249 and 140.
<!-- /fill -->
Patram also showed 56 rows that are no item, mostly totals, the rows from OCR 39. CORD holds no batch numbers and no medicine.

On 28 synthetic GST invoices drawn by somebody else the count fixed beforehand was weak: 6 of 88 whole rows for Patram, 0 for plain OCR. Counted afterwards by name, Patram read all 61 item names on three unknown layouts, plain OCR 59, but on 3 of 6 till receipts it returned nothing. These invoices print no batch numbers either ([evaluation](docs/EVALUATION.md), section 4).

<!-- fill:main-readers -->
On the new invented bills Patram read 92.07 of 100 batch numbers right in every character, plain OCR 88.88. On 401 lines exactly one of the two was wrong. That is what the tool lives on: there it has something to compare. On 119 lines both were wrong, where 29.58 would be expected by chance, and on 36 of these with the same number. Comparing the two shows nothing there. 34 of the 36 were still caught, by the tolerant comparison with the list or because the bill had to be counted ([analysis](docs/CONTRIBUTION.md), exploratory).
<!-- /fill -->

</details>

[The whole evaluation](docs/EVALUATION.md): twelve kinds of difficulty, damage, what each reader reads right.

## Try the Evidence Lab

Open it with the list icon on the left ("Lab" on a phone). The readings are recorded, the rules run when you press.

**1. The Readers Disagree.** Patram read TZ70-15. Plain OCR joined the maker's name to it. A search with OCR alone finds nothing; Aushank asks a person. The next case shows it the other way round.

![Evidence Lab: printed TZ70-15, Patram read TZ70-15, plain OCR read OMELTZ70-15, answer CHECK BY EYE](docs/figures/readme-readers.jpg)

**2. A New List Arrives.** Press "Run it now". Stored bills are checked again when a new list names batch `WDH-007291`. No bill is read a second time. This recheck can miss a batch too ([count, exploratory](docs/EVALUATION.md)).

![Evidence Lab: two invented lists, three stored bills, and one new STOP SALE on a stored bill](docs/figures/readme-new-list.jpg)

**3. A Miss of Aushank.** A fold hides part of T8033. Both readers get it wrong, and the app does not point at the line. We show it because it is the real limit.

<details>
<summary><b>Picture of the miss, and more cases</b></summary>

![Evidence Lab: a fold hides part of printed batch T8033, both readers got it wrong, the answer is No match, marked as a miss of Aushank](docs/figures/readme-miss.jpg)

More under "Challenge Aushank": a blurred photo, a bill without batch numbers, two bills in one photo. "What it costs" computes a month from your own numbers. Every stored bill has an evidence record to print or save as JSON.

</details>

## How It Works

```mermaid
flowchart TD
    A["Photo or PDF of a bill"] --> O["Plain OCR<br/>on your computer"]
    A --> P["Patram 1.5<br/>on the server you name"]
    O --> R["Rules in plain code<br/>compare both readings"]
    P --> R
    L[("Failed-batch lists<br/>3,005 batches")] --> R
    R --> S["STOP SALE"]
    R --> C["CHECK BY EYE"]
    R --> X["CANNOT CHECK"]
    R --> N["NO MATCH"]
    S --> H["A person looks<br/>and decides"]
    C --> H
    X --> H
    H --> E["Evidence record"]
    N --> E
    E -. "a new list arrives" .-> R
```

[![The workspace of Aushank: an invented bill with a listed batch marked, the readings of Patram and plain OCR above the entry of the failed list, and the question to the person](docs/figures/readme-workspace.jpg)](https://agdanish.github.io/aushank/)

*An invented bill. The readings are stored replies of Patram 1.5. The check against the list and the questions run in the app.*

- **Two readers.** Patram answers two questions about the picture: the whole table, and the totals. Plain OCR reads the same page once.
- **STOP SALE** needs a listed number on which every reader that gave one agrees. If only one says so, if one character differs and the expiry month agrees, or if no number can be read, a person looks.
- **A person decides.** One press can confirm a STOP SALE. No press rules a warning out: the number on the pack has to be typed. A bill stays NOT COMPLETE until every flagged line is answered.
- **NO MATCH clears nothing.** It means only that the read number is not near a batch on the lists held. Both readers can make the same mistake.
- **On your own computer, nothing is sent away,** except to the Patram server that you name.

[Architecture](docs/ARCHITECTURE.md) · [Each ability of Patram that we use, with its result](docs/PATRAM_USE.md)

## Reproduce and Inspect

| Command, in the Folder | What It Does | Time |
|---|---|---|
| `python3 launch.py results` | scores the main test again | about 90 seconds |
| `python3 launch.py results --all` | recomputes 11 results, value by value | 6 to 10 minutes, 4 processors |
| `python3 launch.py live` | reads your own bill | needs a Patram 1.5 server |

The first two run on stored replies: they prove the counting, not a new reading. [How to reproduce every figure](docs/REPRODUCE.md) has versions, fingerprints and the way to run Patram again. The rules and times of each freeze are in [Freezes](docs/FREEZES.md); a copy with one commit cannot prove the times.

| Official Criterion | Where to Look |
|---|---|
| Evaluation Quality | [protocol, registered before scoring](docs/v3/ELIGIBLE_PROTOCOL.md), [test and rivals](docs/EVALUATION.md) |
| Results | [`results/v3/eligible.json`](results/v3/eligible.json), the replay above |
| Use of Patram 1.5 | [Patram use](docs/PATRAM_USE.md), [what each reader adds](docs/CONTRIBUTION.md) |
| Problem and Impact | [Impact](docs/IMPACT.md), [limits](docs/LIMITATIONS.md) |
| Demo and Documentation | [demo](https://agdanish.github.io/aushank/), [write-up](docs/WRITEUP.pdf), [quickstart](QUICKSTART.md) |

Every claim with its file: [Judge Index](JUDGE_INDEX.md) and [Claims](docs/CLAIMS.md).

### Speed and Cost

₹72 for 1,000 bills is the price of reading alone, on a rented card that is always busy.

<details>
<summary><b>What is measured, what is left out, and what fewer bits cost</b></summary>

<!-- fill:cost-invented -->
On a rented NVIDIA A30 with bf16 weights (38.88 rupees an hour before tax), four requests at a time, the two questions that Aushank asks took a median of 20.9 seconds for an invented bill of about eleven lines (95th percentile 54.0). That is 9.0 pages a minute and **72 rupees for 1,000 pages**, worked out from the recorded times of 100 pages. Start-up, idle time, plain OCR and people are not in it. Short bills of two or three lines ran faster: 16.5 pages a minute, 39.2 rupees, measured on 16 pages.
<!-- /fill -->

<!-- fill:cost-total -->
**That is the price of reading, not of a service.** The same card rented for a whole day costs 933 rupees however little is read on it, so shops would have to share one. People come on top, and we have no price for them: 63 lines on 340 invented bills are 185 lines to check for 1,000 bills, and on simulated bad pictures 399 lines on 216 pictures are 1,847.
<!-- /fill -->

<!-- fill:precision-invented -->
**What fewer bits cost.** The same 56 invented bills (60 planned, 4 not read by the end fixed beforehand), read with bf16 weights on the A30 and with 8-bit weights on a processor: batch numbers right 634 and 638 of 674, expiry months 674 and 674 of 675, amounts 543 and 543 of 553. Slips with Aushank 3 and 4 of 674. Weights with 4 bits, and 8 bits on a graphics card, were not measured.
<!-- /fill -->

What it takes to run this for shops: [Deployment](docs/DEPLOYMENT.md).

</details>

## Deployment and Portability

| Mode | What Runs | What It Needs |
|---|---|---|
| Web demo | the app's Python code in your browser, on stored replies | a browser; the first visit downloads the parts |
| Samples on your computer | the app, on stored replies | see [Start in Seconds](#start-in-seconds) |
| Live | the app, and Patram 1.5 reading your file | a Patram 1.5 server, see below |

The demo and the samples never replace a reading that failed: without a model a new photo is refused.

### Read Your Own Bill

<details>
<summary><b>With a Patram API, or with your own machine</b></summary>

The weights are not in this repository. With an address and a key for a Patram API, such as BharatGen's for hackathon teams:

```bash
export PATRAM_BASE_URL=https://.../v1 PATRAM_API_KEY=... PATRAM_MODEL_NAME=patram1.5-7B
python app/server.py                             # a photo or a PDF of any medicine purchase bill
python app/server.py --host 0.0.0.0              # the same, and it prints the address for a phone in the same network
```

With a GPU of your own you need Docker, 40 GB of GPU memory (24 GB for one request at a time, `PATRAM_CONCURRENCY=1`), and a Hugging Face account that has accepted the conditions of the
[model page](https://huggingface.co/bharatgenai/Patram1.5-7B), with a read token in `~/.patram.env` (`HF_TOKEN=...`):

```bash
bash serve/start_vm.sh && source ~/patram.server.env     # Patram 1.5 with the authors' launcher; other ways in serve/README.md
python app/server.py
```

`python3 launch.py live` does the same through the start file, also on a 64-bit Linux machine with 16 GB of memory, slowly ([quickstart](QUICKSTART.md)). [`serve/colab.ipynb`](serve/colab.ipynb) is written to run the app on Google Colab with 4-bit weights. It has not been run from start to end yet.

When the government publishes a new list, `python scripts/fetch_registry.py --pdf <file>` takes it in, and "Check stored bills again" in the app names every old line that is on it.

Do not upload documents of patients. Stored bills stay as text in `app/store` on your computer.

</details>

### Known Limits

<details>
<summary><b>What went wrong, and what it cannot do</b></summary>

**People did worse with our first test page.**

<!-- fill:people -->
Two members of our team looked for failed batches on invented bills. **With the tool they named 4 and 1 of 10 rightly, by hand 9 and 7**, although they were faster (21.8 and 32.5 against 50.9 and 50.7 seconds a bill). Found afterwards: our test page showed the tool's lines without their numbers, and most of the wrong answers named the right line by its place in that table. But where the tool only said "check by eye", they named the batch on 1 of 4 bills. A question to a person is not yet a right answer.
<!-- /fill -->

We changed the app since. Nobody has tested the new screen with people ([details](docs/v3/WORKFLOW_DEFECT.md)).

- **Its warning for blur misses many bad pictures.** <!-- fill:blur-short -->
The app's warning "This photo is blurred" came on the pictures of 44 of these 127. On the pictures of the other 83 it said nothing, so take a sharp, straight photograph of the paper itself
<!-- /fill -->
- **Two readers that agree can both be wrong,** and then the app can be silent.
- **If both readers skip the same row, the app does not notice,** unless the amounts or the numbering show it.
- **We may have shipped the lesser design.** V3 does not ship, because we had chosen before the test, and it hides a printed line now and then ([errata](docs/v3/V3_ERRATA.md)). A fourth design failed ([V4](docs/v4/RESULT.md)). [The test](docs/EVALUATION.md) of V3: <!-- fill:structure -->
A stricter design, V3, checks every row of ink. On these bills it let 7 batches slip by where Aushank let 27 (as that test counts; 26 in the main test), and asked for 149 lines instead of 63
<!-- /fill -->
- **On masked real bills the picture was less kind.** We studied public scans of real trade bills too. The contest's rule does not settle whether they may be used, so they are no evidence here, and no page, line, label or reply of one is in this repository, only totals ([disclosure](docs/V2_RESULTS.md)). But you should know: <!-- fill:less-kind -->
there Patram alone with the tolerant rule let 6 of 254 batches slip by and Aushank 9, no difference shown, and both readers often made the same mistake
<!-- /fill -->

</details>

No shop uses it, no authority has approved it, and we have measured no money or lives saved. [All limits](docs/LIMITATIONS.md).

## What BharatGen Can Reuse

- **Bills with known answers.** `python scripts/make_synthetic.py` draws them, so any reader can be scored without labelling.
- **Damage, scorers, prompts and recordings** as separate parts: [Toolkit](docs/TOOLKIT.md). Nobody outside the team has used them yet.
- **A question for the next model.** With the maker beside the batch, Patram often joined the two cells, and plain OCR did better. Why? [What each reader adds](docs/CONTRIBUTION.md).
- **Next, not started:** pharmacy staff check permitted, unseen bills with this screen and by hand. We would count missed batches, false stops and minutes.

<details>
<summary><b>Repository map</b></summary>

| Path | What |
|---|---|
| `reproduce.py` | one command for the results, from recorded replies |
| `product/`, `app/` | the system that ships, and its page and small server; no external service |
| `src/aushank/`, `evaluate.py` | reading, matching and scoring, frozen since 26 December 2026; the tables of the first evaluation |
| `serve/` | the ways to run Patram |
| `results/` | recorded replies and result files |
| `docs/rigour/`, `docs/v3/`, `docs/v4/` | protocols, [freezes](docs/FREEZES.md), amendments, failures |

</details>

## Data, Credits and Licence

**Data.** The evidence rests on invented bills, the public benchmark [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (CC BY 4.0), [synthetic GST invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices) (CC BY 4.0) and public government lists: [every document, with source, licence and decision](docs/ELIGIBILITY.md). No real bill, and no line, label or reply about one, is in this repository. Totals over them stand in the two disclosure pages and in a few result files, which name them as such.

**Lists.** CDSCO / FSSAI, compiled by [blacklisted.co.in](https://blacklisted.co.in/data), CC BY 4.0.

**Model.** [Patram 1.5](https://huggingface.co/bharatgenai/Patram1.5-7B) by BharatGen, not included. BharatGen has not endorsed this project. Plain OCR is PP-OCR through RapidOCR.

**Who did what.** The labels of the invented bills come from the program that draws them. Members of the team did the timing test. Claude, an AI by Anthropic, wrote most of the code and did the audits. It reads nothing in the product.

**Code.** [Apache 2.0](LICENSE), with [notices](NOTICE.md). This is a stock-checking aid. It is not medical advice.
