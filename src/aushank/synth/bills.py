"""Invented purchase bills from medicine distributors, with exact truth for every line.

Everything printed here is fictional: distributors, buyers, licence numbers, GSTINs (built on the PAN
serial 0000, which is never issued) and batch numbers. Medicine names are generic names. Column sets
and column orders follow layouts seen on real Indian distributor bills; no real bill is copied.

Batch numbers follow the shapes of real failed batches (letters, digits, length) but are new codes.
``plant`` puts real failed batches on some lines, for demonstrations and for STOP tests.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from .fonts import font

ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MED = """PARACETAMOL 650 TAB|AMOXYCILLIN 500 CAP|AMOXY CLAV 625 TAB|AZITHROMYCIN 500 TAB|CEFIXIME 200 TAB|CETIRIZINE 10 TAB|METFORMIN 500 SR TAB
GLIMEPIRIDE 2 TAB|TELMISARTAN 40 TAB|TELMISARTAN AM TAB|AMLODIPINE 5 TAB|ATORVASTATIN 10 TAB|PANTOPRAZOLE 40 TAB|PANTOPRAZOLE DSR CAP|RABEPRAZOLE 20 TAB
ONDANSETRON 4 TAB|DICLOFENAC GEL 30GM|ORS POWDER 21GM|VITAMIN D3 60K CAP|CALCIUM D3 TAB|IRON FOLIC ACID TAB|DEXTROSE 5% INJ 500ML|RINGER LACTATE 500ML
SODIUM CHLORIDE 0.9% INJ|CEFTRIAXONE 1GM INJ|GENTAMICIN 80MG INJ|DEXAMETHASONE INJ 2ML|AMBROXOL SYRUP 100ML|LEVOCETIRIZINE 5 TAB|MONTELUKAST LC TAB
CLOPIDOGREL 75 TAB|ASPIRIN 75 TAB|LOSARTAN 50 TAB|METRONIDAZOLE 400 TAB|OFLOXACIN 200 TAB|NORFLOXACIN TZ TAB|ALBENDAZOLE 400 TAB|FLUCONAZOLE 150 TAB
CLOTRIMAZOLE CREAM 15GM|POVIDONE IODINE 5% 100ML|INSULIN REGULAR 40IU|SALBUTAMOL INHALER|PREDNISOLONE 10 TAB|HYDROCHLOROTHIAZIDE 12.5|GABAPENTIN 300 CAP
PREGABALIN 75 CAP|DOMPERIDONE 10 TAB|RANITIDINE 150 TAB|VITAMIN B COMPLEX CAP|ZINC SULPHATE 20 TAB""".replace("\n", "|").split("|")
MAKERS = ["ARVI", "NIRO", "SAHA", "KUVA", "OMEL", "TRIS", "VEDA", "ZENA", "MIRA", "PUNA"]
SELLER_A = ["Navrang", "Sahyog", "Udaan", "Param", "Trishul", "Aarogya", "Madhuban", "Vasant", "Kaveri", "Sneh", "Akshar", "Dhara"]
SELLER_B = ["Medical Agencies", "Pharma Distributors", "Drug House", "Medicines Pvt Ltd", "Surgicals and Pharma", "Healthcare LLP"]
BUYER = ["Sanjeevani Charitable Hospital Store", "Asha Mission Hospital Pharmacy", "Gramin Seva Hospital Store", "Navjeevan Nursing Home",
         "Lok Kalyan Hospital Store", "Matru Seva Trust Hospital", "Janseva Medical Store", "Shanti Medical Store"]
CITY = [("Nashik", "27", "Maharashtra"), ("Rajkot", "24", "Gujarat"), ("Salem", "33", "Tamil Nadu"), ("Kollam", "32", "Kerala"),
        ("Hubballi", "29", "Karnataka"), ("Gwalior", "23", "Madhya Pradesh"), ("Kota", "08", "Rajasthan"), ("Guntur", "37", "Andhra Pradesh")]

# column key -> (heading variants, relative width, right aligned)
COL = {"sno": (["Sr.", "SR.", "S.No", "Sl."], 3.2, True), "hsn": (["HSN", "HSN Code", "HSNCODE"], 7.5, False), "product": (["Product", "PRODUCT NAME", "Description of Goods", "Particulars"], 23, False),
       "pack": (["Pack", "PACK"], 5.2, False), "maker": (["Mfg", "Mfg.", "Co."], 5, False), "rack": (["Rack", "Loc", "LOCN"], 5, False), "qty": (["Qty", "Qty.", "QTY."], 4.5, True),
       "free": (["FQ", "Free", "FREE"], 4, True), "mrp": (["MRP", "MRP."], 6.8, True), "batch": (["Batch", "BatchNo.", "BATCH", "Batch No"], 11, False), "expiry": (["Exp.", "Exp", "EXP.", "Expiry"], 6, False),
       "rate": (["Rate", "RATE"], 6.8, True), "disc": (["Disc", "DIS%", "Dis.%"], 4.8, True), "taxable": (["Taxable", "Amount"], 8.2, True), "gst": (["GST%", "GST"], 5, True),
       "gstamt": (["GST Amt.", "GSTAmt."], 7.2, True), "amount": (["Amount", "Net Amt.", "NetAmt.", "AMOUNT"], 8.6, True)}
ORDERS = {
    "ruled": ["sno", "hsn", "product", "pack", "maker", "rack", "qty", "free", "mrp", "batch", "expiry", "rate", "disc", "taxable", "gst", "amount"],
    "boxed": ["sno", "hsn", "product", "batch", "expiry", "mrp", "qty", "rate", "disc", "taxable", "gst", "gstamt", "amount"],
    "open": ["qty", "free", "product", "rack", "mrp", "pack", "maker", "batch", "expiry", "hsn", "rate", "disc", "taxable", "gst", "gstamt", "amount"],
    "dotmatrix": ["sno", "product", "pack", "maker", "batch", "expiry", "qty", "free", "mrp", "rate", "gst", "amount"],
    "dense": ["sno", "rack", "hsn", "pack", "product", "qty", "free", "batch", "expiry", "mrp", "rate", "disc", "gst", "amount"],
    "reversed": ["sno", "product", "expiry", "batch", "maker", "pack", "hsn", "mrp", "rate", "qty", "free", "taxable", "gst", "amount"],
    "voucher": ["sno", "product", "maker", "batch", "expiry", "pack", "qty"],
    "handwritten": ["sno", "product", "batch", "expiry", "qty"],            # issue register filled in by pen (handwriting fonts, so only a stand-in)
    "memo": ["sno", "product", "qty", "rate", "amount"],                    # a cash memo without batch numbers: must be refused
}
SEEN = ("ruled", "boxed", "open", "dotmatrix", "dense")
HELD_OUT = ("reversed", "voucher", "handwritten")          # never used for tuning or calibration


@dataclass
class Bill:
    doc_id: str
    layout: str
    lines: list[dict]                       # sno, product, batch, expiry (YYYY-MM), qty, amount ... as printed values
    amount_total: float | None
    item_count: int | None                  # printed count, or None when the layout does not print one
    meta: dict = field(default_factory=dict)

    def truth(self) -> dict:
        keep = ("sno", "product", "batch", "expiry", "qty", "amount")
        return {"doc_id": self.doc_id, "layout": self.layout, "lines": [{k: ln.get(k) for k in keep} for ln in self.lines],
                "amount_total": self.amount_total, "item_count": self.item_count, **self.meta}


def _gstin(state: str, rng: random.Random) -> str:
    body = state + "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3)) + rng.choice("CFP") + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") + "0000" + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") + "1Z"
    t = sum((p := ALPHA.index(c) * (1 if i % 2 == 0 else 2)) // 36 + p % 36 for i, c in enumerate(body))
    return body + ALPHA[(36 - t % 36) % 36]


def _whole(batch: str) -> str:
    """Some official entries break a batch number over two lines of a cell. A bill prints it in one piece, and a line break cannot be drawn."""
    return "".join(x.strip() for x in batch.splitlines())


def new_code(shape: str, rng: random.Random) -> str:
    """A new batch number with the same pattern of letters, digits and separators as ``shape``."""
    out = []
    for i, c in enumerate(_whole(shape)):
        if c.isdigit():
            out.append(str(rng.randint(1 if i == 0 else 0, 9)))
        elif c.isalpha():
            out.append(rng.choice("ABCDEFGHJKLMNPRSTVWXYZ") if rng.random() < 0.7 else c.upper())
        else:
            out.append(c)
    return "".join(out)


def make(doc_id: str, seed: int, shapes: list[str], layout: str | None = None, n_lines: int | None = None, taken: set | None = None,
         plant: list | None = None, today: tuple[int, int] = (2026, 12), free_line: bool = False,
         tax_table: bool = False) -> Bill:
    """One bill. ``shapes`` are real batch numbers used only as patterns; ``taken`` are codes that must not appear by accident.
    ``free_line``: one line holds free goods billed at 0.00, so a sum of amounts cannot show that it was skipped.
    ``tax_table``: print one subtotal per tax rate below the table, as most Indian bills do."""
    rng = random.Random(seed)
    layout = layout or rng.choice(SEEN)
    lo, hi = {"dense": (14, 28), "voucher": (6, 18), "handwritten": (4, 10), "dotmatrix": (3, 14)}.get(layout, (1, 11))
    n = n_lines or rng.randint(lo, hi)
    lines, plant = [], list(plant or [])
    spots = set(rng.sample(range(n), min(len(plant), n)))
    same_maker_run = None
    for i in range(n):
        qty, free = rng.choice([1, 2, 3, 5, 6, 10, 10, 12, 15, 20, 30, 50, 100]), rng.choice([0, 0, 0, 0, 1, 2, 5])
        mrp = round(rng.choice([rng.uniform(8, 90), rng.uniform(60, 400), rng.uniform(300, 1900)]), 2)
        rate, disc, gst = round(mrp * rng.uniform(0.62, 0.76), 2), rng.choice([0, 0, 5, 5, 7, 10]), rng.choice([5, 5, 5, 0, 18])
        taxable = round(qty * rate * (1 - disc / 100), 2)
        gstamt = round(taxable * gst / 100, 2)
        shape = rng.choice(shapes)
        if same_maker_run and rng.random() < 0.22:            # neighbouring batches of one maker are common on real bills
            code = same_maker_run[:-1] + str((int(same_maker_run[-1]) + rng.randint(1, 8)) % 10) if same_maker_run[-1].isdigit() else new_code(shape, rng)
        else:
            code = new_code(shape, rng)
        while taken and "".join(c for c in code if c.isalnum()) in taken:
            code = new_code(shape, rng)
        same_maker_run = code
        months = today[0] * 12 + today[1] + rng.randint(4, 34)
        row = {"sno": i + 1, "hsn": rng.choice(["3004", "30049099", "30049079", "30045020", "3003"]), "product": rng.choice(MED), "pack": rng.choice(["1*10", "10'S", "1X15", "15'S", "1*1", "100ML"]),
               "maker": rng.choice(MAKERS), "rack": f"{rng.choice('ABCDN')}-{rng.randint(1, 60):02d}", "qty": qty, "free": free, "mrp": mrp, "batch": code,
               "expiry": f"{(months - 1) // 12}-{(months - 1) % 12 + 1:02d}", "rate": rate, "disc": disc, "taxable": taxable, "gst": gst, "gstamt": gstamt, "amount": round(taxable + gstamt, 2)}
        if layout == "memo":
            row["batch"] = None
        if i in spots:
            f = plant.pop(0)
            row.update(batch=_whole(f.batch), product=(f.product.upper()[:26] or row["product"]), expiry=f.expiry or row["expiry"], planted=True)
        lines.append(row)
    printed = layout not in ("dotmatrix",) and rng.random() < 0.7
    if free_line and n >= 3:
        lines[random.Random(seed + 1).randrange(n)].update(rate=0.0, disc=0, taxable=0.0, gstamt=0.0, amount=0.0)
    total = None if layout in ("voucher", "handwritten") else round(sum(x["amount"] for x in lines), 2)
    by_rate = {g: round(sum(x["amount"] for x in lines if x["gst"] == g), 2) for g in sorted({x["gst"] for x in lines})}
    rates = [[g, a] for g, a in by_rate.items()] if tax_table and total is not None else []
    return Bill(doc_id, layout, lines, total, n if printed else None, {"seed": seed, **({"tax_rows": rates} if rates else {}), "planted": [i for i, x in enumerate(lines) if x.get("planted")]})


# ---- drawing ----------------------------------------------------------------------------------
@dataclass
class Drawn:
    image: Image.Image
    boxes: dict[str, tuple[int, int, int, int]]          # 'row:3', 'batch:3', 'head', 'body'


def _fmt(key: str, row: dict, style: str) -> str:
    v = row[key]
    if key == "expiry":
        y, m = v.split("-")
        return {"slash": f"{m}/{y[2:]}", "dash": f"{m}-{y[2:]}", "long": f"{m}/{y}", "name": "JanFebMarAprMayJunJulAugSepOctNovDec"[(int(m) - 1) * 3:][:3] + "-" + y[2:]}[style]
    if key in ("mrp", "rate", "taxable", "gstamt", "amount"):
        return f"{v:.2f}"
    if key == "disc":
        return f"{v:.1f}"
    if key == "free":
        return str(v) if v else ""
    return str(v)


def draw(b: Bill, width: int = 2200, seed: int | None = None) -> Drawn:
    rng = random.Random((b.meta.get("seed", 0) if seed is None else seed) + 77)
    W, u = width, width / 100
    mono = b.layout == "dotmatrix"
    face, bold = ("mono", "mono_bold") if mono else rng.choice([("sans", "sans_bold"), ("sans", "sans_bold"), ("serif", "serif_bold")])
    cols = [c for c in ORDERS[b.layout] if not (c == "rack" and rng.random() < 0.3)]
    hand = b.layout == "handwritten"
    pen_ink = rng.choice([(28, 44, 140), (20, 20, 30), (40, 60, 150)])
    size = (1.62 if mono else 2.0 if hand else 1.42 if b.layout != "dense" else 1.22) * u * (1.12 if face == "serif" else 1) * (15 / max(15, len(cols) + 1)) ** 0.5
    f, fb, small, big = font(face, int(size)), font(bold, int(size)), font(face, int(0.92 * size)), font(bold, int(1.9 * size))
    pitch = size * (rng.uniform(1.75, 2.1) if hand else rng.uniform(1.28, 1.62))
    n = len(b.lines)
    blank = 0 if b.layout in ("dense", "voucher") else rng.randint(0, 5)
    H = int(13.5 * size + (n + 1 + blank) * pitch + 12.5 * size)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    ink = (24, 24, 28) if not mono else (40, 40, 62)
    city, code, state = rng.choice(CITY)
    seller = f"{rng.choice(SELLER_A)} {rng.choice(SELLER_B)}".upper()
    m = 2.2 * u
    d.text((m, 1.0 * size), seller, font=big, fill=ink)
    d.text((m, 3.4 * size), f"Plot {rng.randint(2, 90)}, Dawa Bazaar, {city}, {state}   Ph 00000 {rng.randint(10000, 99999)}", font=small, fill=ink)
    d.text((m, 4.7 * size), f"GSTIN {_gstin(code, rng)}   D.L.No. 20B-{city[:3].upper()}-{rng.randint(1000, 9999)}, 21B-{city[:3].upper()}-{rng.randint(1000, 9999)}", font=small, fill=ink)
    title = "ISSUE VOUCHER" if b.layout == "voucher" else "STOCK ISSUE REGISTER" if hand else rng.choice(["TAX INVOICE", "GST TAX INVOICE", "TAX INVOICE (CREDIT)"])
    d.text((W * 0.56, 1.2 * size), title, font=fb, fill=ink)
    d.text((W * 0.56, 2.7 * size), f"Inv. No. {rng.choice(['T', 'DB-T/', 'E-', 'GTI/', ''])}{rng.randint(300, 99999)}   Date {rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026", font=f, fill=ink)
    d.text((W * 0.56, 4.2 * size), "To, " + rng.choice(BUYER), font=fb, fill=ink)
    d.text((W * 0.56, 5.7 * size), f"{city}, {state}", font=small, fill=ink)
    # table geometry
    y = int(8.2 * size)
    wid = [COL[c][1] for c in cols]
    scale = (W - 2 * m) / sum(wid)
    x = [m]
    for w_ in wid:
        x.append(x[-1] + w_ * scale)
    pad = 0.35 * u
    boxes = {}
    caps = rng.random() < 0.5
    y_head = y
    for c, x0, x1 in zip(cols, x, x[1:]):
        h = rng.choice(COL[c][0])
        d.text(((x1 - pad) if COL[c][2] else (x0 + pad), y + 0.2 * size), h.upper() if caps else h, font=fb, fill=ink, anchor="ra" if COL[c][2] else "la")
    y += int(1.75 * size)
    boxes["head"] = (int(m), y_head, int(W - m), y)
    rule = lambda yy, wd=2: d.line([(m, yy), (W - m, yy)], fill=ink, width=max(1, int(wd * W / 1600)))   # noqa: E731
    dashes = lambda yy: d.text((m, yy), "-" * int((W - 2 * m) / f.getlength("-")), font=f, fill=ink)      # noqa: E731
    if mono:
        dashes(y_head - 1.0 * size)
        dashes(y - 0.55 * size)
    else:
        rule(y_head - 2)
        rule(y)
    exp_style = rng.choice(["slash", "slash", "slash", "dash", "long", "name"])
    body_top = y
    y += int(0.3 * size)
    for i, row in enumerate(b.lines):
        for c, x0, x1 in zip(cols, x, x[1:]):
            t = _fmt(c, row, exp_style)
            right = COL[c][2]
            while t and f.getlength(t) > (x1 - x0 - 0.8 * pad) and c in ("product",):
                t = t[:-1]
            px = (x1 - pad) if right else (x0 + pad)
            if hand:                                                       # each entry its own size, slant and height
                fh = font(rng.choice(["hand", "hand", "hand_bold"]), int(size * rng.uniform(1.0, 1.18)))
                w_, h_ = int(fh.getlength(t)) + 24, int(2.4 * size)
                cell = Image.new("RGBA", (max(w_, 8), h_), (0, 0, 0, 0))
                ImageDraw.Draw(cell).text((12, int(0.35 * size)), t, font=fh, fill=(*pen_ink, 235))
                cell = cell.rotate(rng.uniform(-2.2, 2.2), expand=False, resample=Image.BICUBIC)
                img.paste(cell, (int(px - (w_ if right else 12)), int(y - 0.45 * size + rng.uniform(-0.12, 0.12) * size)), cell)
                if c == "batch":
                    boxes[f"batch:{i}"] = (int(px), int(y), int(px + w_), int(y + 1.4 * size))
                continue
            room, fx = x1 - x0 - 1.1 * pad, f
            if c in ("batch", "expiry") and f.getlength(t) > room:            # printed smaller, so that no cell runs into the next one and hides it from everybody
                fx = font(face, max(8, int(size * room / f.getlength(t))))
            down = 0.8 * (int(size) - fx.size)
            d.text((px, y + down), t, font=fx, fill=ink, anchor="ra" if right else "la")
            if c == "batch":
                bb = d.textbbox((px, y + down), t, font=fx, anchor="ra" if right else "la")
                boxes[f"batch:{i}"] = tuple(int(v) for v in bb)
        boxes[f"row:{i}"] = (int(m), int(y - 0.15 * size), int(W - m), int(y + 1.2 * size))
        y += pitch
    y_body = y
    y += int(blank * pitch)
    boxes["body"] = (int(m), body_top, int(W - m), int(y_body))
    if b.layout in ("ruled", "boxed", "dense", "reversed", "handwritten"):
        for xx in x:
            d.line([(xx, y_head), (xx, y)], fill=ink, width=max(1, int(1.4 * W / 1600)))
    if b.layout == "boxed" and rng.random() < 0.5:
        for i in range(n):
            yy = boxes[f"row:{i}"][3] + 0.12 * size
            d.line([(m, yy), (W - m, yy)], fill=ink, width=1)
    if mono:
        dashes(y - 0.4 * size)
        y += int(0.7 * size)
    else:
        rule(y)
    # foot
    qty = sum(r["qty"] for r in b.lines)
    foot = [f"{rng.choice(['No. of Products', 'Total Item', 'Items'])} : {b.item_count}"] if b.item_count else []
    d.text((m, y + 0.4 * size), "     ".join(foot + [f"Total Qty : {qty}"]), font=f, fill=ink)
    if b.amount_total is not None:
        t = b.amount_total
        d.text((W - m - pad, y + 0.4 * size), f"{t:.2f}", font=f, fill=ink, anchor="ra")
        tx = round(sum(r["taxable"] for r in b.lines), 2)
        gs = round(sum(r["gstamt"] for r in b.lines), 2)
        rows = [("Gross", tx), ("GST Amt", gs), ("Round Off", round(round(t) - t, 2)), ("Grand Total", float(round(t)))]
        for k, (lab, v) in enumerate(rows):
            yy = y + (2.1 + 1.45 * k) * size
            d.text((W * 0.72, yy), lab, font=fb if lab == "Grand Total" else f, fill=ink)
            d.text((W - m - pad, yy), f"{v:.2f}", font=fb if lab == "Grand Total" else f, fill=ink, anchor="ra")
        for k, (g, a) in enumerate([("Class", "Total"), *[(f"GST {g}.00", f"{a:.2f}") for g, a in b.meta.get("tax_rows", [])]] if b.meta.get("tax_rows") else []):
            d.text((W * 0.40, y + (2.1 + 1.3 * k) * size), g, font=small, fill=ink)
            d.text((W * 0.58, y + (2.1 + 1.3 * k) * size), a, font=small, fill=ink, anchor="ra")
    d.text((m, y + 3.8 * size), "Goods once sold will not be taken back.  E. & O. E.", font=small, fill=ink)
    d.text((m, y + 7.2 * size), "Received by", font=small, fill=ink)
    d.text((W * 0.72, y + 8.6 * size), "Authorised Signatory", font=small, fill=ink)
    boxes["foot"] = (int(m), int(y), int(W - m), H)
    return Drawn(img, boxes)
