# Where to Find the Evidence

One page for judges. Paths start in the folder `aushank`. Every bill named here is synthetic; no figure is a rate for real pharmacies.

**First check, about 90 seconds, no model, no key:** `python3 launch.py results` (Windows: `py launch.py results`). It scores the stored replies again and ends with "Everything recomputed is the same."
**Everything, 11 results, about 6 to 10 minutes:** `python3 launch.py results --all`

| Criterion | What to Look At | File | What Is Missing |
|---|---|---|---|
| **Evaluation Quality (25)** | 340 new synthetic bills, 3,354 batch lines, each put on the list once. Two rivals with the same tolerance. Rules fixed before scoring | [protocol](docs/v3/ELIGIBLE_PROTOCOL.md), [evaluation](docs/EVALUATION.md) sections 1 to 3, [`eligible.json`](results/v3/eligible.json) | No real bill is offered as evidence. Our own program drew the pages |
| | Public benchmark CORD v2: 262 of 268 prices in the right row, rows from plain OCR 215. 28 synthetic GST invoices by another author: 6 and 0 of 88 whole rows | [evaluation](docs/EVALUATION.md) section 4, [`gst_invoices.json`](results/external/gst_invoices.json) | Neither set prints batch numbers |
| **Results (25)** | Misses: Aushank 26, Patram 1.5 alone 100, plain OCR alone 93. Lines for review: 63, 25, 51. With 13 OCR rows that our filter had dropped, OCR misses 85 with 52 lines | [`eligible.json`](results/v3/eligible.json), [`main_trace.json`](results/audit/main_trace.json) | We assume that a person answers each flagged line correctly |
| | Speed and price of reading: 9.0 pages a minute, ₹72 per 1,000 pages on an NVIDIA A30. 16-bit against 8-bit weights: 634 and 638 of 674 batches right | [evaluation](docs/EVALUATION.md) section 6, [`cost_invented.json`](results/v3/cost_invented.json), [`quant_invented.json`](results/v3/quant_invented.json) | Idle time, hosting and people are not in the price. 4 bits not measured |
| | Where it fails: 127 of 1,539 missed on damaged pictures, with 399 lines for review | [`robust.json`](results/v3/robust.json), [limits](docs/LIMITATIONS.md) | The damage is simulated |
| **Use of Patram 1.5 (20)** | Patram reads every page as an image and returns one object per row. Plain OCR is a second, separate reading. Only Patram right on 254 lines, only OCR on 147, both wrong on 119 | [use of Patram](docs/PATRAM_USE.md), [contribution](docs/CONTRIBUTION.md), [`contribution.json`](results/lab/contribution.json), [prompts](src/aushank/prompts.py) | On batch numbers alone, no difference between Patram and OCR was shown |
| **Problem and Impact (15)** | Monthly alerts name batches; the purchase may exist only on paper. A new list is compared with stored bills without reading them again: 336 of 340 found, 4 missed (exploratory) | [impact](docs/IMPACT.md), `new_list_on_stored_readings` in [`contribution.json`](results/lab/contribution.json) | No pharmacy has used it. Two team members did worse with an earlier screen (5 of 20) than by hand (16 of 20); the present screen is untested |
| **Demo and Documentation (15)** | `sh aushank.sh`, or a double click on the start file. Seven sample bills, then the **Evidence Lab** | [quick start](QUICKSTART.md), [reproduce](docs/REPRODUCE.md), [write-up, two pages](docs/WRITEUP.pdf) | The samples use stored replies of Patram 1.5. A new photo needs a Patram server: `python3 launch.py live` |

**Data and licences:** [eligibility](docs/ELIGIBILITY.md), [data](docs/DATA.md), [notice](NOTICE.md). **What we claim, and why:** [claims](docs/CLAIMS.md). **For reuse:** [toolkit](docs/TOOLKIT.md), [`make_synthetic.py`](scripts/make_synthetic.py).
