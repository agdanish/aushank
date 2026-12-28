# Codes that the real Patram 1.5 has read, right and wrong

`codes.jsonl.gz` holds 9,367 readings of letter-and-digit codes from 9 public repositories of other entrants, collected on 25 December 2026 before we had run the model ourselves.
We took every code whose true value was published, right and wrong alike. `python scripts/real_readings.py` makes the tables from it.

**Not our runs, not medicine bills, not batch numbers.** The pages are invented invoices, transport papers and hospital bills. The file shows how Patram slips on printed codes. It does not show how well Aushank works.

| Source | Licence | Pages | What to know |
|---|---|---|---|
| [tradersirin-hash/jaanch](https://github.com/tradersirin-hash/jaanch) | MIT | invented GST invoices; also pages of the public generated set FATURA | every token's probability |
| [Vishy-MK/gst-bill-trust](https://github.com/Vishy-MK/gst-bill-trust) | MIT | invented GST bills, nine conditions | every token's probability. Its tax numbers start with ZZ, so Z read as 2 is more frequent than in life |
| [GowthamRam2000/pakka](https://github.com/GowthamRam2000/pakka) | Apache 2.0 | invented hospital bills | probabilities. Answers that the model gave from its own transcript are left out |
| [priyansh-narang2308/satyapan](https://github.com/priyansh-narang2308/satyapan) | Apache 2.0 | invented GST invoices | mostly only the lowest probability. 104 readings come from BharatGen's hosted Playground, run by its authors |
| [Adda2003/patram-shield](https://github.com/Adda2003/patram-shield) | Apache 2.0 | invented invoices, electricity bills, lab reports | lowest probability |
| [Avi36005/Pramaan](https://github.com/Avi36005/Pramaan) | Apache 2.0 | invented invoices, seven conditions | no probabilities. Its second question sees an enlarged crop |
| [Prasannaverse13/uraikal](https://github.com/Prasannaverse13/uraikal) | Apache 2.0 | invented invoice, e-way bill and transport receipt | ran a 4-bit version of the model |
| [Vaaibhavarora25/pramaan-patram](https://github.com/Vaaibhavarora25/pramaan-patram) | MIT | invented bills | far more errors than elsewhere, also on clean pages |
| [yablokolabs/pramaan](https://github.com/yablokolabs/pramaan) | Apache 2.0 by its README | invented tax forms | on badly blurred pages the model invents a whole form |

Three more repositories publish such readings without a licence. We measured nothing with them here and do not copy them.

**One line per reading:** `s` source, `d` page, `f` field, `k` kind of code, `q` which question, `clean` page without damage, `n` length of the true code, `ops` the steps from the true code to the reading
(`["=", 5]` five equal characters, `["s", "O", "0"]` O read as 0, `["d", "C", ""]` C lost, `["i", "", "8"]` 8 added; null: no answer), `p` 1 minus the probability of the token that each character came from,
`lp` lowest log probability in the code. `t` and `g`, the true code and the reading, are given for invoice, order, bill and patient numbers only. Tax, bank and vehicle numbers appear as steps, so that nobody's number stands here. One exception: 53 readings of `lr_no` hold the invented vehicle number of the same receipt, because that is what was given as the receipt number.
Left out: 722 readings that were asked only because an earlier answer was in doubt, or whose code was covered or cut off.

## What we checked in these recordings on 26 December 2026

- **True values.** 1,260 invoice, order, bill and patient numbers have a text and a probability; 47 were read wrong. For 42 of the 47 the picture is public. An AI agent, not a person, looked at each beside its picture. 40 are errors of the reader, a few on photocopies that nobody could read. On 2 (`gst_055_skew`, `gst_057_skew`) the edge of the picture cuts through the number, so no reader could be right. They still count as wrong in the main tables. `rivals.fewer_codes` gives the count without them.
- **Several pictures of one invoice.** jaanch rendered each of its invoices several times. All pictures of one invoice are one document in every interval and test.
- **One team weighs most.** 28 of the 47 come from gst-bill-trust. Intervals resample teams first, then documents.
- **A wrong field is not a misread code.** 53 of the 54 wrong transport receipt numbers of uraikal have the form of a vehicle number. They are among the answers called another text.
- **An invented number that comes back.** `INV2024001` was given for four different printed numbers, on pages of three teams.
- **A mistake that we found and put right.** For 81 pages of satyapan (`calib-*`, `certify-*`) the stored `lp` was the lowest probability of the whole reply, so every code of a page had the same one. The team publishes its raw replies with every token. `scripts/real_repair.py` takes the tokens of each code alone and writes `satyapan_probabilities.jsonl.gz`: 237 codes on 80 pages. The probabilities of the last page are left out. It matters: one wrong code, 5462526 read as 5482526, had 0.91 and not 0.46. `codes.jsonl.gz` itself is unchanged.
- **How the other probabilities were taken.** jaanch and gst-bill-trust use the lowest token probability inside the value, by their published code. For patram-shield all 242 values equal the lowest token probability of the field in its raw file. For pakka we did not check.

`scripts/real_match.py` compares the matching rules, `scripts/real_silent.py` counts what warns of a wrong reading. `scripts/real_readings.py` runs both.
