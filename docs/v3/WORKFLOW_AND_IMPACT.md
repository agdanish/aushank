# Workflow and impact: what decision does the tool change?

Facts marked **[R]** come from a private note, read there on 24 December 2026 and not reopened now. **[S]** means a web search summary of 26 December 2026 (UTC), page not opened. cdsco.gov.in is refused in this session.

## How a shop or hospital store learns of a failed batch

- CDSCO publishes monthly lists of samples "not of standard quality", central and state labs apart, with batch numbers ([CDSCO alerts](https://cdsco.gov.in/opencms/opencms/en/Latest-Alerts) [S]). November 2026 had 305 failed samples ([report](https://ehealth.eletsonline.com/2026/12/cdsco-nsq-alert-november-2026/) [R]).
- The lists are late and incomplete. October's came out on 25 November ([report](https://healthandfamily.in/indias-drug-regulator-flags-324-medicine-batches-as-not-of-standard-quality-in-october-2026-surveillance/) [R]). In June 2025, 25 states and Union Territories sent nothing ([list](https://thehealthmaster.com/wp-content/uploads/2025/07/Drug-Alert-JUne-2025-States.pdf) [R]).
- State drug control also tells holders to act: [Kerala](https://www.uniindia.com/south-india/health-kerala-drugs-ban-03ms28/201775), [Maharashtra](https://cdnbbsr.s3waas.gov.in/s3e14d02262d6510598edccb6180462efd/uploads/2025/10/202510082110815692.pdf), [Karnataka, with a portal that locks batches for wholesalers](https://medicaldialogues.in/news/industry/pharma/karnataka-launches-real-time-portal-to-freeze-nsq-drugs-track-ndps-medicine-sales-170872) [R].
- Recall is the maker's duty. CDSCO's recall guideline asks retailers to report stock of a recalled product to the supplier and the Drugs Inspector, and sets 24 hours to stop sale in the most serious class ([guideline](https://cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/biologicals/Guidelinerapid24.pdf) [R]). A monthly "not of standard quality" entry is not the same thing as a classed recall.

## What the paper holds

Drugs Rules, rule 65(4)(4): the shop's purchase record shows the batch number; bills are numbered and kept in date order. Rule 65(5): the wholesaler's memo shows the batch number too. Records are kept at least 2 years ([rule text](https://indiankanoon.org/doc/147665881) [R]). So the purchase bill is a lawful record of which batches came in. It does not say what is still on the shelf.

## What a shop does today

**We do not know.** We found no source that describes or measures how a private chemist checks stock against a list, and no rule that says how to do it [R]. What exists:

- A person can search each batch number in a list by hand, or in a public search page ([blacklisted.co.in](https://blacklisted.co.in/data) [R]).
- Shops with billing software that holds batch numbers can search there. Marg imports bills from photos but not dot-matrix or handwritten ones ([help page](https://care.margcompusoft.com/margerp/purchase/185700/1/how-to-import-purchase-bill-photo-through-marg-genie-in-marg-erp-software) [R]).
- One Delhi government hospital sent a circular to wards to withdraw named batches and return them to the store ([Business Standard](https://www.business-standard.com/india-news/rml-hospital-recalls-10-drug-batches-quality-failures-defects-126100200404_1.html) [S]). It is one case, not a survey.
- Auditors found failed batches issued after stop orders in government stores: [530 instances in Kerala](https://www.niyamasabha.org/codes/15kla/session_13/English_PHIMHS_20.01.2025.pdf), [982 in Tamil Nadu](https://cag.gov.in/uploads/icisa_it_reports/f1f1036c615ef97612c6fd47ac03155d.pdf), where staff named late orders and batch mismatch [R]. These do not measure private shops or paper bills.

## The exact decision the tool changes

The user has a photo of a purchase bill and a list with a stated last month.

| Question | Without the tool | With the tool | What the person does next |
|---|---|---|---|
| Which lines must I look at? | Search every batch | Only lines that match or nearly match a listed batch | Compare bill, pack and official entry. If it is the same batch, set it aside, tell the supplier and the Drugs Inspector |
| Was the whole bill read? | Not asked, or count by hand | Count by hand only when the page is not accounted for | Count the printed lines |

The tool never says a medicine is safe. "No match" means: not found on the lists held, up to their last month, among the lines that were read.

## What we cannot claim

- No time saved. We have timed neither the tool's user nor a hand search.
- No rate of true hits per shop. None was found [R]. It is expected to be rare, so lines shown for nothing are the daily cost.
- No adoption, no harm prevented, no lives saved.
- Today the second question is weak. The app sends 14 of 68 blind bills to a person to count lines, each time for nothing (a private note; `docs/ERRATA.md`).
- A shop whose software already holds batch numbers does not need a photo.
