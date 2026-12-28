# Where Aushank fits: the failed-batch lists and Delhi's register of controlled medicines

What the government sources say, what Aushank does today, and what nobody has shown. The government pages below were opened and read on 28 December 2026, except where it says otherwise.
**No shop, hospital or office uses Aushank. No authority has seen or approved it. We measured no benefit in the real world.**

## The problem, from the sources

**1. The warning exists, and it names batches.** "Samples found not of standard quality, spurious or adulterated are uploaded to the CDSCO website as monthly drug alerts. Manufacturers are directed to recall such drugs" ([Press Information Bureau, 15 December 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2349673)). States and Union Territories tested 1,41,322 samples in 2025-26 (same page).

**2. The recall goes to the maker, and the stock is with the shop.** "The respective manufacturing firms are asked for immediate recall and stop further distribution" ([Ministry of Health, 1 April 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2117207)). The licence condition quoted there tells the licensee to withdraw "the remainder of the batch from sale" once the authority has informed and directed them. Neither page says how a chemist finds out which of these batches came into the shop.

**3. The purchase bill knows.** It names medicine, batch, expiry and supplier line by line. But it is paper, and a list is a PDF with other people's batch numbers.

**4. Delhi now asks chemists to type these same fields.** The Drugs Control Department and NIC built the [Drugs Monitoring System](https://drugsmonitoring.delhi.gov.in/). Its circular directs retail and wholesale chemists in Delhi "to mandatorily use the above said portal for the entries of purchase and sale of all the drugs available on the said portal" ([circular DCD-17/1/2026](https://drugs.delhi.gov.in/sites/default/files/drugs/universal/dms_live_order.pdf), listed with the date 24 August 2026). The [procedure for chemists](https://drugsmonitoring.delhi.gov.in/Uploads/66582effed584effaafc542b89503bef.pdf), published 10 September 2026, covers **13 narcotic and psychotropic medicines**, among them alprazolam, codeine, pregabalin and tramadol.

Of the 3,005 failed batches that Aushank holds, **84 name one of these 13 medicines**, spread over 9 of them ([count](../results/external/dms_overlap.json), `python scripts/dms_overlap.py`). It is a lower bound: a product listed under its brand alone is not found. The lists cover the country, so this says nothing about how many reached Delhi.

## The portal and Aushank, field by field

The portal's stock entry form, page 5 of the procedure:

| Field that the chemist types | Does Aushank read it from the photo today? |
|---|---|
| Brand name | yes, the product as printed |
| Batch number | yes, by two readers, and compared with the failed lists |
| Expiry date | yes |
| Quantity | yes, shown and not checked |
| Drug name and category, from two drop-down lists | no |
| Bill date, bill number | no |
| Purchased from: name and address of the firm, licence number | no. The app does not ask Patram for them |

The procedure describes a list of current stock, a list of expired stock and a register of returns. It does not mention failed batches or the monthly alerts. **That is the gap that Aushank could fill: the same bill, compared with the lists on the day it is entered, and again with each new list without reading it a second time.**

What is not there: Aushank is not connected to the portal, sends nothing to it, and fills in no form. The portal needs a login that only a licensee has, so we saw the public page and the procedure and not the form itself. For the many medicines outside the 13 there is no entry in the portal at all.

## Who would do what

| Who | Today, from the sources | With Aushank |
|---|---|---|
| Retail chemist | keeps the bill. In Delhi, types batch, expiry and quantity for 13 medicines | photographs the bill, looks only at the lines that match or nearly match a failed batch, and counts the lines when a page is in doubt |
| Wholesale chemist | the same portal | the same, before stock goes on to shops |
| Hospital store | receives many bills | checks a pile. Stored bills are compared again when a list comes |
| Drugs inspector, state office | samples, publishes, directs the recall | nothing changes. The official entry is shown beside each match, for the person to compare. **Setting stock aside and reporting it stays with people** |

## Where it fits into the day

1. Goods arrive with a bill. Photograph it, one bill in one picture.
2. STOP SALE and CHECK BY EYE lines: compare the pack, the bill and the official entry. If it is the same batch, set it aside, tell the supplier and the Drugs Inspector.
3. CANNOT CHECK or a request to count: count the printed lines, or take a sharper picture.
4. For one of the 13 medicines in Delhi: type the entry into the portal as before. Batch and expiry stand on the screen, as two programs read them. Nobody has looked at them yet: compare them with the pack.
5. A new list comes out: press one button. Stored bills are compared again without a model.

## What it costs

From [`DEPLOYMENT.md`](DEPLOYMENT.md), measured by us:

- The software and Patram's weights cost nothing to download. Patram has [its own licence](../NOTICE.md).
- **One rented graphics card, 38.88 rupees an hour before tax, reads 540 bills in that hour,** if it is never idle. That fits a shared reader or a pile once a day. For a single shop a card by the day does not pay.
- **A server processor without a graphics card takes a median of 118 seconds for a bill.** That is slow at a counter and may do for a pile in the evening. We have not tried an ordinary shop computer.
- Comparing with a new list needs neither.
- The larger cost is the person: 185 lines to look at for 1,000 invented bills like those of the main test. We have not measured how long one takes.

## What limits it

- **The lists are late and incomplete.** A batch that nobody tested is on no list. Aushank says "no match", never that a medicine is good.
- The lists held here end with the month that the app names on every page. Somebody has to add the next one.
- Aushank still misses listed batches: [26 of 3,354 on invented bills](EVALUATION.md). On real bills no listed batch was there to be found.
- A shop whose billing software already holds batch numbers can search there and needs no photo.
- `cdsco.gov.in` refuses connections from the machine on which this page was written. The lists are cited here through the ministry's own press releases. Where our copy of them came from is in [`DATA.md`](DATA.md).
- We did not find a source that measures how often a failed batch sits in a private shop, or how chemists check today.

## What a pilot would have to show

How long the check takes at a counter; how often a real photo has to be taken again; how many listed batches are found that would otherwise have stayed; and whether the state office finds the reports useful. **None of this is known.**
