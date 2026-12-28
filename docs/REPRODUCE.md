# Reproduce it

Two different things, kept apart on every page of this file:

- **Part 1, replay.** The replies of Patram 1.5 are recorded in this repository. The scoring runs again from them. No model runs, no GPU is needed, nothing is sent anywhere.
- **Part 2, live.** Patram 1.5 itself reads a bill. That needs an address of a server that has it, a GPU, or a processor with 16 GB of memory and patience.

A figure from part 1 shows that our counting is right. It does not show that the model gives these replies. Only part 2 shows that.

## Install

The short way: [`python3 launch.py`](../QUICKSTART.md) makes its own folder of libraries. `python3 launch.py results` computes the main result. By hand:

Python 3.10 or newer. Tested with 3.13.18 on Linux x86-64.

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-tested.txt           # the exact versions of our runs. requirements.txt allows newer ones
```

If a wheel of an exact version does not exist for your Python, use `requirements.txt`. The versions that matter most: numpy 2.5.5, scipy 1.18.1, opencv-python-headless 5.1.0.95, pillow 13.0.0, rapidocr 3.10.1, onnxruntime 1.32.0.

# Part 1: replay, no model

## See the product

```bash
python app/server.py --recorded                  # http://127.0.0.1:8080, seven invented bills answered from recorded replies
```

Your own photo cannot be read this way: no model is running. The app says so.

## Recompute the reported numbers

```bash
python reproduce.py --quick                      # five pages of each result. 20 seconds in one process on our machine
python reproduce.py                              # every value of every result. About 6 minutes on 4 processors, without CORD v2
python reproduce.py --list                       # what is here, and what is missing for the rest
```

It first compares every file with the fingerprints of the freezes. When each freeze was made: [FREEZES.md](FREEZES.md). Then it prints for each result a table `stored / recomputed / same`, and ends with exit code 1 if one value differs. It writes nothing into `results/`.

| Name | What | Stored result |
|---|---|---|
| **`eligible`** | **the main result:** Aushank, Patram alone and plain OCR alone on 340 new invented bills | `results/v3/eligible.json` |
| `cord` | public benchmark CORD v2, Patram beside plain OCR. Needs `python scripts/fetch_receipts.py` first (230 MB, not redistributed) | `results/v3/cord_baseline.json` |
| `precision` | the same invented bills with bf16 and with 8-bit weights | `results/v3/quant_invented.json` |
| `eligible_rehearsal` | the main test on 60 development pages | `results/v3/eligible_rehearsal.json` |
| `v3_confirm`, `v3_confirm_as_shown` | V3 on locked invented pages, by the frozen scorer and as V3 is shown ([why two](v3/V3_ERRATA.md)) | `results/v3/confirm.json`, `results/v3/confirm_as_shown.json` |
| `robust` | the same on worse pictures | `results/v3/robust.json` |
| `contribution_invented` | what Patram, plain OCR and the code around them each add, on the 100 invented test pages of the first evaluation | `results/v3/contribution_invented.json` |
| `v1_invented` | the first evaluation: invented bills and list pages | `results/summary.json` |
| `v3_development_as_shown` | V3 on the pages it was made with | `results/v3/as_shown_development.json` |
| `timing` | a person by hand and with the tool | `results/v3/workflow_ready.json` |

**A second scorer for the main result,** written without code of the first: `python scripts/audit/main_check.py mine.json` counts the same 340 bills again, page by page, and prints where the two differ. About 15 minutes. Our run: `results/audit/recompute_main.json`. It was written by the same AI as the first, not by an outside party.

**The other analyses,** each from recorded replies: `python scripts/audit/main_trace.py` (why the two scorers differ, and plain OCR with every row that it gave), `python scripts/v3/patram_abilities.py` (what the abilities of Patram are worth), `python scripts/v3/cost_processor.py` (times on a processor).

The tables made with plain OCR and without Patram: `python scripts/replay.py codes fresh confirm`.

## What cannot be recomputed here, and why

**Real trade bills.** Nothing about a single one is here, and no result offered as evidence rests on them ([ELIGIBILITY](ELIGIBILITY.md)). The totals in `docs/V1_RESULTS.md` and `docs/V2_RESULTS.md` can therefore not be recomputed here.

**Pictures of the locked invented pages.** Two things that the scoring takes from a picture, the size of the page and the place of the rows of ink, are stored as numbers in `results/page_facts/`, so the pictures are not needed. The program that draws them is here (`scripts/v3/make_challenge.py`).
Their truth lies there too, and `reproduce.py` checks it against the fingerprints made before the freeze.

**`python evaluate.py`** is the frozen program of the first evaluation. In this copy it scores the invented bills, the list pages and, after `python scripts/fetch_receipts.py`, CORD v2. Two minutes. It says that it finds no real bills. Three things to know:

- **It writes into `results/`.** Without the real bills it makes other files than the frozen ones, and `reproduce.py` then stops and says so. Unzip the package again to bring them back (in a clone: `git checkout -- results`). `python evaluate.py --sets lists,synthetic` writes to `results/partial` and changes nothing.
- **"Aushank, as the app runs it" there is our first app** (`--system v1`), not the system that ships. So are its pages a minute and its price. The system that ships is scored by `python reproduce.py eligible`.
- **Its share of amounts read right is lower** than in EVALUATION, because it counts vouchers and registers that print no amount as wrong.

**Time.** A repository with one commit cannot show when something was frozen.

# Part 2: live, Patram 1.5 reads

Model: [bharatgenai/Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B), revision `02bef1fe7f87ee19288aacca852a7314567e3d96`. You need a Hugging Face account that has accepted the conditions of that page, and a read token. We do not redistribute the weights.

| Way | Needs | How long for a page | Status |
|---|---|---|---|
| A. An address of a Patram API | an address and a key | depends on the server, not measured | written for BharatGen's API for teams. Nobody outside can check which weights answer there |
| B. Your own GPU | Docker, 40 GB of GPU memory. 24 GB for one request at a time | on one NVIDIA A30 (24 GB), bf16, 4 requests at once: 12.2 pages a minute, median answer 6.6 seconds, 95th percentile 30.4 (`results/speed_NVIDIA-A30_bf16.json`, the first app, 16 short bills); the two questions of Aushank on invented bills of eleven lines: 9.0 pages a minute (`results/v3/cost_invented.json`) | the V1 test ran on that card, inside a rented container with `serve/start_template.sh`. We have no run of `serve/start_vm.sh` with the real weights on file |
| C. A processor, no GPU, 8-bit weights | 16 GB of memory, 26 GB of free disk, AMX or AVX-512, gcc 13 for the fast way | on 4 cores of an Intel Xeon at 2.3 GHz with AMX: median 1 minute 45 seconds for one of 120 invented pages with two or four questions, longest 5 minutes 51 seconds. | the main test was read this way |

The 8-bit weights of way C are not exactly the published ones. Every recording made with them says `8bit-cpu`.

### A. An address

```bash
export PATRAM_BASE_URL=https://.../v1 PATRAM_API_KEY=... PATRAM_MODEL_NAME=patram1.5-7B
python scripts/day0_probe.py                     # does it answer, and with token probabilities?
python app/server.py                             # http://127.0.0.1:8080, now with your own photo or PDF
```

### B. Your own GPU

```bash
echo 'HF_TOKEN=...' >> ~/.patram.env && chmod 600 ~/.patram.env
bash serve/start_vm.sh && source ~/patram.server.env       # fetches 15.5 GB at the pinned revision and starts the authors' own launcher
python app/server.py
```

A container without Docker: `bash serve/start_template.sh`. Other ways: [serve/README.md](../serve/README.md).

### C. A processor

```bash
export HF_TOKEN=...
bash serve/get_weights.sh ~/models/Patram1.5-7B            # 15.5 GB, each file checked against its published SHA-256
python3 -m venv ~/.venv-cpu && ~/.venv-cpu/bin/pip install torch torchvision transformers==4.57.6 accelerate einops pillow
env -u HF_TOKEN ~/.venv-cpu/bin/python serve/cpu_server.py --model ~/models/Patram1.5-7B --port 8011 --log cpu_requests.jsonl
```

The first start packs the weights to 8 bits and writes them beside the others: the folder then holds 23 GB. Wait for a line that begins with `READY`. A later start took 187 seconds on our machine, right after the machine itself had started. Then, in another window:

```bash
export PATRAM_BASE_URL=http://localhost:8011/v1 PATRAM_CONCURRENCY=1 PATRAM_TIMEOUT=3600 PATRAM_PRECISION=8bit-cpu PATRAM_REVISION=02bef1fe7f87ee19288aacca852a7314567e3d96
python app/server.py
```

### Does the whole product work with your server?

With one of the ways above running and its variables set:

```bash
python scripts/live_check.py                     # draws new invented bills, starts the app, sends a photo, a PDF, a letter and a broken file
```

It says what was expected and what came. This is a smoke test of four files, not a measurement. Ours on 28 December, with 8 bits on a processor: the first run failed on the PDF, because the app ignored a longer `PATRAM_TIMEOUT`. After the repair all four files gave what was expected: the listed batch got STOP SALE, all ten batch numbers of the two new bills were read right, 47 and 76 seconds a bill. `--seed 5` draws other bills.

## Ask the model again and score it

The invented bills are drawn from their seeds, so you can have Patram read the same pages:

```bash
python scripts/make_synthetic.py                           # the same 580 pages
git checkout -- data                                       # in a clone: puts our lists back, the pictures stay. From the ZIP: unzip it again
python evaluate.py --live --sets synthetic --out results/mine
```

The result goes to `results/mine`. It stands beside ours and does not replace it.

# What an answer looks like

`product/simple.py`, function `check`, gives for a page:

| Field | Type | Meaning |
|---|---|---|
| `lines` | list | every line that a reader gave. Nothing is hidden |
| `lines[].product`, `.batch`, `.expiry` | text | as read, empty when nothing was read |
| `lines[].says` | text | `STOP SALE`, `CHECK BY EYE` or `NO MATCH` |
| `lines[].why` | text | the reason for the first two |
| `lines[].listed` | list | at most two entries of the failed list to compare with |
| `count_page` | true or false | a person has to count the printed lines |
| `why_count` | text | why |
| `failed` | list | calls to a reader that gave no answer. Then the page must not be used |

The app sends the same as JSON: `POST /api/check` with a photo or PDF, or `POST /api/sample/issue` for a recorded one. Shortened:

```json
{"pages": [{
  "status": "no_match", "headline": "No match in the lists held (January 2019 to November 2026) for the 11 lines read.",
  "count_page": false, "why_count": [], "finished": true, "replayed": true,
  "coverage": "January 2019 to November 2026", "list_size": 3005,
  "readers": {"Patram": 10, "plain OCR": 10},
  "versions": {"system": "...", "guard": "...", "list": "..."},
  "lines": [{"index": 0, "sno": "1", "product": "AMLODIPINE 5 TAB", "batch": "ET-56X66", "expiry": "Dec-27", "qty": "1",
             "status": "no_match", "evaluated": "NO MATCH", "readings": {"f": "ET-56X66", "o": "ET-56X66"}, "reasons": [], "guards": [], "candidates": []}]
}], "of": 1}
```

`replayed` says whether the answer came from a recording. `status` is `stop`, `check`, `no_match` or `cannot_check`. `readings` holds what Patram (`f`) and plain OCR (`o`) read. `evaluated` is the verdict of the system that was tested; `guards` are questions added later, without a measured benefit ([PRODUCT.md](PRODUCT.md)). `no_match` never means that a medicine is safe.

# When something fails

| You see | Reason and way out |
|---|---|
| `STOPPED: these are not the files of the freeze` | a file was changed, or git changed the line ends. Clone again; `.gitattributes` forbids changed line ends |
| `not here: ... (no result yet)` | that test has no result in this copy. The other results still run |
| `replies are not in ...` | the recording does not hold what was asked: a page or a setting that was never recorded. Nothing is scored |
| `the picture is not in this copy, and its ... was asked for` | a program other than `reproduce.py` needs a picture that is not here |
| a value differs in the last digits | another version of numpy or scipy. Use `requirements-tested.txt` |
| the app says that the model does not answer | live mode without a server. Use `--recorded`, or check `PATRAM_BASE_URL` |
| HTTP 401 or 403 while fetching weights | 401: wrong token. 403: the account has not accepted the conditions of the model page |
| the processor server says `no AMX` | gcc or the matrix unit is missing. The replies are the same, but slower |
| a GPU with 24 GB runs out of memory | `PATRAM_CONCURRENCY=1` or `2` |
| `libGL.so.1` is missing | `apt-get install libgl1 libglib2.0-0`, or use the `Dockerfile` |
| the port is taken | `--port 8081` |
