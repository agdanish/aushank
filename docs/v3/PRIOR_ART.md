# Prior art: is the evidence ledger new?

Searched 26 December 2026 (UTC). Marks: **[O]** page opened. **[S]** seen only as a web search summary, page not opened (arxiv.org is refused in this session). Read the [S] papers before quoting them. This is a short search, not a systematic review. No patent search returned patent documents.

**The idea.** Each row of ink inside the table must be claimed by one read line. Each read line must stand on ink. Arithmetic is a further witness. Patram is asked again about an unclaimed row only.

## Closest works

| Work | What it does | How ours differs |
|---|---|---|
| [socr issue 1050](https://github.com/r-uben/socr/issues/1050) [O], opened 9 October 2026, merged 15 October as its page says | Finds ink, subtracts the boxes of words in the PDF text layer, OCRs only the uncovered regions, marks the page as not fully read | **Very close.** Theirs needs a text layer. Ours takes a photo, claims by table row, also flags lines without ink, and re-asks a vision-language model |
| [newspaper-ocr issue 14](https://github.com/nealcaren/newspaper-ocr/issues/14) [S] | Masks detected boxes, finds leftover ink, runs OCR on it again | Same core move for layout detection. No structured fields, no arithmetic |
| [LMDX](https://arxiv.org/abs/2309.10952) [S] | Ties extracted entities, line items too, to places on the page and drops what it cannot tie | Checks only one direction: output to page. It does not ask what on the page was left out |
| [DOCR-Inspector](https://arxiv.org/pdf/2512.10619) [S] | A vision model judges parsing errors, missing rows among them | A learned judge. Ours is plain code on pixels, with a re-read |
| [PrismAlign](https://arxiv.org/pdf/2609.21351) [S] | Several vision models and table rules against invented and missing table content | No row by row account of the ink |
| [Consensus Entropy](https://arxiv.org/pdf/2504.11101) [S] | Agreement of several vision models decides to accept or to send to a stronger one | Readers that skip the same row still agree |
| [Neurosymbolic extraction](https://arxiv.org/pdf/2512.09666) [S] | Accepts a document only if its arithmetic constraints hold | We use arithmetic as one witness of four |
| [Receipt benchmark](https://arxiv.org/pdf/2605.22413) [S] | Reports models that change a price or invent a tax line so that sums match | Supports our rule: a re-read must come from a crop of the page, not from "make it add up" |
| [Conformal gate for financial documents](https://arxiv.org/pdf/2609.20110) [S] | Accepts fields above a calibrated threshold, sends the rest to a person | Works on fields that were extracted. A skipped row has no score |
| Rombach and Mehdiyev, IJDAR 2026 [S] | Conformal prediction sets for key fields on receipts | Same gap as above |
| [Khan and Fu, selective visual question answering](https://arxiv.org/pdf/2404.10193) [S] | Re-asks in other words and uses consistency to abstain | We re-ask about a region that nobody claimed, not about an answer we already have |
| [Pakka](https://github.com/GowthamRam2000/pakka), a rival in this contest (from our research of 24 December, not reopened) | Many differently worded Patram reads, hard checks, a conformal error budget | No check of the page's ink against the lines |

## Established, so claim none of it

- Re-reading ink that the first pass did not cover (first two rows above).
- Grounding outputs on page regions, and dropping ungrounded ones.
- Arithmetic checks on invoices.
- Agreement between readers or prompts, cropped re-reads, abstention, routing to a person.
- Calibrated or conformal thresholds.

## The one sentence a sceptical reviewer would accept

> Finding ink that a reader missed, grounding, arithmetic checks and re-reading crops are all known; what we offer is their combination as a two-way, row by row account of a photographed medicine bill read by Patram, and a measurement of whether it saves human work against simple rules, and we found no published measurement of that in a short search.

Two conditions. First, keep the last clause only with the V3 result, whatever it shows. Today nothing shows that the ledger helps: in V1 all 14 "a line may be missing" warnings on blind bills were false alarms ([`docs/ERRATA.md`](../ERRATA.md)). Second, do not write "first" or "new method".
