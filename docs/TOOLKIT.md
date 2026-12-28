# What another team can reuse

Parts of this repository that work without our product. They were made for medicine purchase bills and Patram 1.5, by BharatGen (Apache 2.0, not included here). The code is under the Apache License 2.0; other licences stand beside the part and in [NOTICE](../NOTICE.md). Run the commands from the folder of the repository, with the libraries of `requirements.txt`. Every command without a note was run on 28 December 2026 on Linux with 4 processors. No graphics card is needed for them.

| Part | Where | Command | Know this first |
|---|---|---|---|
| **Invented bills with exact answers.** Several layouts, page totals, tax rows, lines billed at 0.00 | `src/aushank/synth/bills.py` | `python scripts/make_synthetic.py --tune 2 --calibration 2 --test 2 --out FOLDER` | Same seed, same bill. Fonts under the SIL Open Font License. Drawn bills are cleaner than real ones |
| **Hard pages.** Twelve families: repeated numbers, a hidden field, a damaged row, two rows in one band | `v3/challenge.py` | `python scripts/draw_development.py` | 60 open pages with truth in `v3data/challenge-development/manifest.jsonl`, checked by fingerprint |
| **Damage.** Sent by messenger, blur, held in the hand, dark, photographed from a screen; each mild and strong | `v3/camera.py` | see below | A simulation. Nobody has shown that it equals a phone camera |
| **The two questions for Patram,** one for the table and one for the totals | `src/aushank/prompts.py` | see below | They were tuned for this kind of bill. Why two: [use of Patram](PATRAM_USE.md) |
| **Baselines.** Patram exact and tolerant, plain OCR exact and tolerant | `src/aushank/methods.py`, `scripts/v3/eligible.py` | `python reproduce.py eligible` | Give a baseline the same work as your own system before you compare ([evaluation](EVALUATION.md)) |
| **A scorer for missed lines.** Every printed batch in turn is put on the list; what goes through unasked is counted, with the work it costs | `src/aushank/mock.py`, `evaluate.py` | `python scripts/make_synthetic.py`, then `python evaluate.py --live --backend simulated --sets synthetic --limit 5` | Takes about 4 minutes. Placeholder replies: it shows that the program works, and its numbers mean nothing. It writes over our lists in `data`: use a second copy of the folder, or unzip the package again afterwards (in a clone: `git checkout -- data`) |
| **Recorded replies of Patram,** 14 MB, on the main test, the damaged pages and the development pages | `v3data/recordings/` | `python reproduce.py --list` | A recording answers only the question it was made with. Our invented bills, no real one |
| **What went wrong, by kind** | `scripts/v3/patram_abilities.py`, `results/v3/` | `python scripts/v3/patram_abilities.py FILE.json` | Exploratory, on pages seen before |
| **A check on documents of others:** 28 synthetic GST invoices | `scripts/external_gst.py` | `python scripts/external_gst.py score --check` | The set is by Divya52, CC BY 4.0. It prints no batch number, so it says nothing about medicine batches |
| **Cases of the Evidence Lab,** picked by a written rule, failures included | `app/lab/` | `python scripts/make_lab.py --check` | Examples and no rates. They need the drawn pages from above and a Git clone: in the unzipped package the lock on one test sheet cannot be checked, and the program stops |
| **Cost sums** | `scripts/cost_facts.py` | `python scripts/cost_facts.py --check` | Measured values and our assumptions are kept apart |

A damaged copy of a picture, and the questions as text:

```bash
python -c 'from PIL import Image; from v3 import camera; camera.take(Image.open("app/samples/carbon.jpg"), "blur", "strong", 1).save("worse.jpg")'
PYTHONPATH=src python -c 'from aushank import prompts; print(prompts.table()); print(prompts.totals())'
```

**Another model.** `evaluate.py` and the app talk to any server with the OpenAI chat interface: set `PATRAM_BASE_URL`, `PATRAM_API_KEY` and `PATRAM_MODEL_NAME`. We only did this with Patram 1.5. Another model needs its own thresholds.

**Another list.** `src/aushank/registry.py` reads the list, `data/registry/` holds ours: CC BY 4.0, compiled by blacklisted.co.in from government lists. A list of other recalled goods with a batch number and an expiry has the same form. We have not tried one.

## Limits

- The test set of invented bills was drawn by the same people who built the system. Whoever tunes on these pages can no longer test on them: the seeds are public now.
- No real trade bill is included ([eligibility](ELIGIBILITY.md)).
- Nobody outside the team has used these parts yet.

If you publish something made with it, please name BharatGen's Patram 1.5 for the replies, and the sources in [NOTICE](../NOTICE.md) for lists and fonts.
