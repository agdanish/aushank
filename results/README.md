# Results

Written by the scripts, never by hand.

| File | Written by | Holds |
|---|---|---|
| `summary.json`, `report.md` | `python evaluate.py --live` | every table and every missed batch |
| `recordings/` | the same | each reply of the model, so that the numbers can be recomputed without a GPU: invented bills, list pages, receipts of CORD v2 |
| `public_filter.json` | the export, by the rule in `tools/public_filter.py`; public copy only | how many real trade bills are held back: all ([why](../docs/ELIGIBILITY.md)) |
| `page_facts/` | `python reproduce.py --facts all` | size of a page and place of its rows of ink, as numbers, so that a replay needs no picture |
| `speed_*.json` | `scripts/speed.py` | pages a minute, response time, cost |
| `ocr_at_scale.json` | `scripts/ocr_at_scale.py` | plain OCR, without Patram, on 260 invented tuning pages; not a test result |
| `v3/eligible.json` | `scripts/v3/eligible.py score` | **the main result:** Aushank, Patram alone and plain OCR alone on 340 new invented bills |
| `v3/cord_baseline.json` | `scripts/v3/cord_baseline.py` | Patram beside plain OCR on the public benchmark CORD v2 |
| `v3/quant_invented.json`, `v3/cost_invented.json` | the scripts of the same names | 8 bits against bf16; speed and price on invented bills |
| `v3/robust.json` | `scripts/v3/robust.py score` | simulated bad pictures |
| `v3/workflow_ready.json` | `scripts/v3/workflow_ready.py` | two people, by hand and with the tool |
| `compare.json`, `.md` | `scripts/compare.py` | the same rivals on 260 invented tuning pages. In the private repository also on real tuning bills |
| `compare_fresh.json`, `.md` | `scripts/compare.py` | every strong rival on 400 invented pages read by plain OCR; not Patram |
| `compare_confirm.json`, `.md` | `scripts/compare.py` | the same rivals on 300 other invented pages, the confirming run of 26 December; not Patram |
| `ocr_fresh_plain.json`, `ocr_fresh_block.json` | `scripts/ocr_at_scale.py` | the same pages, the OCR block model off and on |
| `short_numbers.json` | `scripts/short_numbers.py` | a simulation of slips in short and long batch numbers; no reading of Patram |
| `power.json` | `scripts/power.py` | a simulation of what the test can find; assumed error rates, not a measurement |
| `public_readings.json` | `scripts/real_readings.py` | how the real Patram misread codes for other teams, and which rule stops it |
| `ocr_baseline.json` | `scripts/ocr_baseline.py` | plain OCR on invented bills, without Patram |

If `summary.json` is missing, Patram has not been run yet.

## The tables without Patram again

```bash
python scripts/replay.py
```

In the public copy take `python scripts/replay.py codes fresh confirm`: the other two need real bills, which are not there. All results at once: [`docs/REPRODUCE.md`](../docs/REPRODUCE.md).

It takes what the OCR read from [`data/ocr_readings`](../data/ocr_readings), runs the scripts named above and compares every number with the files here. It needs no pictures and no network.

To read the pages anew instead, which takes much longer (5 seconds a page for the OCR on one busy core):

```bash
python scripts/make_synthetic.py --tune 0 --calibration 400 --test 0 --seed 7711 --out fresh/data        # the 400 pages of the fresh runs
python scripts/compare.py --root fresh --sets invented --name compare_fresh
python scripts/ocr_at_scale.py --data fresh/data --splits calibration --out results/ocr_fresh_block.json
python scripts/make_synthetic.py                    # the invented pages
git checkout -- data                                                                                     # puts our labels back, the pictures stay
python scripts/compare.py && python scripts/ocr_at_scale.py
```
