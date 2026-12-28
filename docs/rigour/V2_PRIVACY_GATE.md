# V2: privacy and eligibility gate

Written on 27 December 2026, 08:00 IST, before the scan was run and before Patram read any V2 page. It is an addition to the frozen protocol (`V2_CONFIRMATION_PROTOCOL.md`), ordered by the person who leads the team after reading the organiser's rules and privacy policy. **It can only take pages away.** Method, order, labels, thresholds, tests and sentences stay as frozen. No reply of Patram and no score exists yet, so none can have a part in a decision.

## 1. The rule

[bharatgen.hackerearth.com](https://bharatgen.hackerearth.com/), read again on 27 December: "use synthetic, public or explicitly permitted documents. Never real Aadhaar, PAN, bank or medical records. Respect benchmark licences and never train on benchmark test data."

BharatGen's [privacy policy](https://bharatgen.com/privacy-policy/) (26 November 2026, read on 27 December) is about its site and the Playground. It asks people to upload no identity, bank or medical documents and no business documents that are not public, and says that uploads train its models. **We upload no real page anywhere**: Patram runs on our own machine.

No text there names masked invoices, and the organisers have not been heard. The decision to go on is the team's reading of the rule, not a permission of the organisers. The write-up says so. If the organisers answer no, V2 is taken out.

## 2. What the documents are

| Question | Finding | Source |
|---|---|---|
| Public? | Yes. Kaggle, "Medical Bills Dataset" by dhruvasingh, version 1 of 27 October 2025 | Kaggle's interface, read on 27 December |
| Licence | The archive of version 1 states **CC BY 4.0** twice (`README.dataset.txt`, `data.yaml`), as does the public benchmark made from it. Kaggle's page states **MIT** today. Both allow use, change and passing on with credit. We follow the stricter one, CC BY 4.0, name both and pass on no picture | `results/rigour/v2_source.json`; Kaggle's interface |
| Did the uploader have the right to license bills of real firms? | **Not verified, and we cannot verify it.** So we take from the pages only what the test needs: product, batch number, expiry, amounts | |
| Medical records? | The benchmark's authors describe the source as "wholesale invoices, not patient receipts". We do not rely on that: every page has to prove it (section 3, A) | dataset card |
| Training? | None. The pages are only read | |

A business invoice under GST between two registered firms names two tax numbers: the seller's and the buyer's. A bill to a patient names a person, often a doctor, and no second tax number. That is the line we draw.

## 3. A page stays only if it passes all of A to D

Everything unclear counts as failed. Reasons are kept by page name, never with text from the page.

**A. It is a trade invoice, and nothing else.** Plain OCR reads the original, in memory only.
- Needed: two different firms on the page. That is two different tax numbers (GSTIN), or an identity number of the buyer and a tax number that is not the buyer's. The buyer's numbers are those that stand on eight pages or more beside at least five different tax numbers, because these bills go to one chemist and come from many sellers; a seller's own number stands beside its own tax number only, however many bills it wrote. The second way counts only if the buyer's own tax number was found among them; otherwise the chemist's own bill to a patient could look like a bill between two firms. The 66 tuning bills of V1, from the same chemist, help to find these numbers. They are found in memory and not stored. To read small print, the letterhead is read again at twice the size, and the places that the archive marks as tax or phone numbers at four times.
- A first draft also took "one tax number and two drug licences". A rehearsal on V1 tuning bills showed that one seller has two licences, so a bill to a patient could have passed. It was changed before any V2 page was scanned.
- Fails if a word points to a patient or a doctor: patient, doctor, Dr. before a name (not the makers Dr. Reddy's and Dr. Morepen), prescription, diagnosis, ward, bed, age and sex, UHID, IPD, OPD, hospital number.
- Fails if it is a stock statement, ledger, statement of account or outstanding list.

**B. No identifier is left on the masked page.** Plain OCR reads the masked page again, apart from the masker. Fails on: a tax number, PAN, Aadhaar-like number, bank account, IFSC, UPI, e-mail, phone number, drug licence number, a word for bank or tax identity followed by a number, or any tax number or number of nine or more digits that stood outside the table of the original.

*Second pass, added after part D.* The separate reader found bank, licence and address lines that the first pass had missed, some of them sideways in the margin. So every page is read again upright and turned both ways, and any word for a bank, licence, tax or contact entry, a firm's "for ..." line or a signatory takes the page out, also without a readable number (`scripts/rigour/v2_gate_second.py`).

**C. What was removed cannot be brought back.** Each pixel of the masked page is either exactly the original's or pure white. The file is a PNG with no text, place, time or program data in it, no transparency and no second layer. A scan has no hidden text layer; the masked file is written new from pixels.

**D. Eyes.** A separate reader (Claude, an agent that takes part in nothing else) looks at each page that passed A to C, for stamps, signatures, handwriting, names and letterheads that OCR cannot see. It reports page names and one of four reasons and nothing of the content. Because the program had found only 2 of the 10 pages that this reader took out, a second one, who did not know the first one's answers, looked at all that were left, at twice the size, and took out none. Both are the same AI model, so they may share a blind spot. The typists have a button for the same purpose; a page on which either presses it is taken out, also after reading.

## 4. After the gate

- `results/rigour/v2_gate.json` lists every page with its verdict and the SHA-256 of each picture that may be used. It is committed before the first question to Patram.
- Only those pages stand in the list that the frozen reader, typing pages and scorer use. Typing files made before the gate are withdrawn.
- **Publication:** no V2 picture, no letterhead, no firm's name. What is published: page numbers, labels (batch, expiry, amount), the replies after a scan for identifiers, and scores.
- The masked pictures are deleted from the working machine after the submission.

## 5. What it means for the test

Pages that fail are left out like the ones that could not be masked: counted, with the reason. The minimum of 100 bills stays. If fewer pass, no test is made. Bills left out may differ from the others, for example by poorer print, because the two tax numbers must be readable; the text says so.
