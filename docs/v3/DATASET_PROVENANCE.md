# Dataset provenance

Read 26 December 2026 (UTC) unless another date is given.

| Data | Licence, where stated | Credit we must give | Private data, and what we do |
|---|---|---|---|
| "Medical Bills Dataset", dhruvasingh, Kaggle, **version 1**; exported from Roboflow "docparse" (otb-lu8tk). Planned source of 180 V2 bills | CC BY 4.0, written in the archive's README.dataset.txt and data.yaml (`results/rigour/v2_source.json`). The [Kaggle page](https://www.kaggle.com/datasets/dhruvasingh/medical-bills-dataset) gave no text here. Its interface, read on 27 December, says **MIT** and lists version 1 (27 October 2025) and version 2 (18 December 2026). Both licences allow our use with credit; we keep to CC BY 4.0, which the files of version 1 state. **Not verified:** that the uploader had the right to license bills of real firms | As in `NOTICE.md`: dataset, author, Roboflow project, CC BY 4.0 with link, "masked before use" | PAN, GSTIN, bank and contact details are printed. Originals stay in memory; masked before any model reads them; no page image is redistributed. Version 2 of 18 December renamed files and added invented bills (`scripts/rigour/v2_source.py`), so cite version 1 |
| [rajdeepsingh67/indian-pharmacy-invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices) (V1 bills and benchmark) | CC BY 4.0 ([card](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices/raw/main/README.md)) | "Please credit both the original dataset and this one." | Card: wholesale bills between a distributor and a chemist in Surat, "not patient receipts". Same masking. We publish labels, item lines and table-cell OCR only. Known limits: parts of red stamps remain; two replies listed earlier bills of the same buyer, nobody named (a private note) |
| Recorded leaderboard answers, [dawasaathi-reader-4b](https://huggingface.co/rajdeepsingh67/dawasaathi-reader-4b) | Apache 2.0 (`NOTICE.md`, not reopened) | Name the repository | We store right or wrong per line |
| [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), test split | CC BY 4.0 ([card](https://huggingface.co/datasets/naver-clova-ix/cord-v2), [authors' page](https://github.com/clovaai/cord)) | Park et al. 2019, "CORD: A Consolidated Receipt Dataset for Post-OCR Parsing" | Neither page says anything about blurring. **Not verified.** Not redistributed |
| Failed-batch list, [blacklisted.co.in](https://blacklisted.co.in/data) | CC BY 4.0, read 25 December (`data/registry/failed.meta.json`). Site refused today | "Source: CDSCO / FSSAI, compiled by blacklisted.co.in", with link, licence link and our changes | Batch numbers and public firm facts; no patient data |
| CDSCO and state tables: October and November 2026 (`late_2026.csv`, via Medical Dialogues), `nsq_sample.csv` | We found no open licence. Search summaries of [CDSCO's copyright page](https://cdsco.gov.in/opencms/opencms/en/Copyright-Policy/) show two conflicting texts, one asking for permission. **Open** | Name CDSCO and link each row | Facts only; we publish no page copies |
| Invented bills, phone kit | Ours, Apache 2.0 | none | Fictional firms; GSTINs use PAN serial 0000, never issued |
| Codes read by Patram for other teams (`data/public_readings/`) | MIT or Apache 2.0, per `data/public_readings/LICENSES.txt` | The nine repositories in `NOTICE.md` | Tax, bank and vehicle numbers kept as edit steps only |

## What the organiser says

[bharatgen.hackerearth.com](https://bharatgen.hackerearth.com/), exact words:

- "Safe data only: use synthetic, public or explicitly permitted documents. Never real Aadhaar, PAN, bank or medical records. Respect benchmark licences and never train on benchmark test data."
- "Use synthetic or public documents, or documents you have clear permission to use. Never upload real Aadhaar, PAN, bank or medical records. Check every benchmark's licence; some allow only non-commercial or academic use. Never train on benchmark test data."
- "Judges then test on documents of their own, beyond your team's data."

The [HackerEarth event page](https://www.hackerearth.com/community/challenges/hackathon/bharatgen-hackathon-2026/) has a "T & C" tab whose text did not load here. **Not read.** a private note quotes no rule on real invoices or personal data. It does record that Playground terms let BharatGen train on uploads.

## Masked public real bills: allowed, forbidden or open?

**Decided by the team on 27 December, not by the organisers.** No text we could read names invoices or masking. After reading the rules and the privacy policy the team goes on, only with pages that pass a written gate (`docs/rigour/V2_PRIVACY_GATE.md`): trade invoice between two firms, no identifier left, removal cannot be undone, looked at by a separate reader. If the organisers say no, these results are taken out.

- For: the bills are public, with a stated licence, and "public documents" are allowed. The masked pages are meant to hold no PAN or bank data. A distributor's bill to a chemist is not a medical record in the ordinary sense (our reading).
- Against: the originals print real PAN and bank details, and "Never real ... PAN, bank" can be read to cover any use of such a document. Masking happens after download. Permission from the firms is not shown.

**What follows.**

1. A person should read the T & C tab and put the drafted question to the organisers (a private note). We found no answer on file.
2. Upload no real page anywhere. Keep originals and page images out of the repository, video and write-up.
3. Show only invented bills in the demo.
4. Say in the write-up that real bills were public and masked. Keep a version of the claims that stands on invented bills and CORD alone, in case the answer is no.
5. Before publishing, search labels and recordings for private data again.
