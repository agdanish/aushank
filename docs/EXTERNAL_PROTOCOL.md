# A small check on documents made by somebody else: rules

Written on 28 December 2026, after the main test and before Patram read one of these pages. Git shows the order: this file and the sample stand in a commit before the replies.

**Question.** The bills of our main test were drawn by us. Does Patram 1.5, asked exactly as in the product, also read item rows from purchase invoices that somebody else drew?

**Not the question.** These invoices print no batch number and no expiry. The result says nothing about finding failed medicine batches, and it is never added to the main test.

## Data

[Divya52/indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices), revision `fece40b9a96a`, CC BY 4.0. Synthetic Indian GST invoices with exact labels. Its card says that no real business data is in it and that the tax registration numbers are invented. We do not redistribute the pictures.

The other candidate, [hyperbots-inc/synthetic-hindi-business-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-hindi-business-documents) (CC BY 4.0), was not used: 19 of its 130 pages are tax invoices, spread over clean pages and copies, and the item names are in Hindi throughout.

## Sample

28 pages, chosen by a rule and not by looking:

- **24 English pages** of the author's test part: four layouts (classic, minimal, handwritten style, thermal receipt), each as clean page, scan and phone photo, two of each. Within a cell the two with the lowest SHA-256 of a fixed word and the page's name.
- **4 pages with Hindi text** from the part `regional`, by the same rule. Reported apart. Its card says that the Hindi was not checked by a native speaker.

Names, fingerprints and labels: `results/external/gst_sample.json`. We looked at four pages of the author's training part to learn what the layouts print, and at none of the sample.

## Reading

Patram 1.5 at revision `02bef1fe7f87`, 8-bit weights on a processor, with the prompts and settings of the product, unchanged. Plain OCR is RapidOCR, as in the product. One reading of each page, in the fixed order. No page is replaced and no answer is asked for twice. Reading ends at 16:00 IST. Pages not read by then are named.

## Counting

For each printed item row, by the pairing and the rules of `evaluate.py`: item name (85% alike), quantity and taxable value (exact), and the whole row (all three). A row that was not found counts as wrong in each. Rows that are no item are counted as extra.

| Compared | What it is |
|---|---|
| Patram | the rows of its reply |
| Plain OCR, rows | the rows that the product's own program makes from OCR words. It was made for medicine bills with a batch column, so it is at a disadvantage here |
| Plain OCR, anywhere | an upper limit without any reader of rows: the name or the value stands somewhere in the OCR text |

Also reported: what Patram puts into the batch cell although no batch is printed, what the app answers, failures, and seconds for a page. Intervals: 95%, 4,000 drawings of whole pages. The sign test over pages is described, not registered as a claim. Nothing in the product changes because of the result.

## Added afterwards, on 28 December, after the replies had been read

The text above is as it was before the reading. The count that it fixes stands in the result file and is reported first. Two things were not foreseen.

1. **The amount.** The product asks for the last column of money, which is the line amount on medicine bills. On these invoices the last column is a tax (SGST). Our labels hold the taxable value.
2. **The pairing.** The rule of `evaluate.py` drops a row whose name is right when its amount is another one. So nearly every row counted as not found, for Patram and for plain OCR alike.

A second count, `added_afterwards_paired_by_name`, takes a row as found when the name is right, by the same rule for names. It says apart whether the amount is the taxable value, another amount of the same row (a tax at a GST rate, or the total), or neither. It is the same for both readers and all pages. It was made after seeing replies, so it is a description and no test.

What the pages showed about the product: they print no batch number, and both readers often put the tax code (HSN) there. The app then said NO MATCH without a question. The guard `no_column` was made because of it (`product/guard.py`). For that guard these pages are seen pages.
