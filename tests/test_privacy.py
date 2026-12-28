"""Every private-looking string here is invented and put together at run time."""
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from aushank import codes, page, privacy
from aushank.synth import bills
from aushank.synth.fonts import font

ROOT = Path(__file__).resolve().parents[1]
PAN = "ABC" + "PK" + "1234" + "L"
GSTIN = "27" + PAN + "1Z" + "5"


def test_patterns():
    assert privacy.find(f"PAN {PAN}") == ["PAN or GSTIN"] and privacy.find(GSTIN) == ["PAN or GSTIN"]
    assert "IFSC" in privacy.find("HDFC" + "0" + "001234") and "bank account" in privacy.find("A/c No: " + "123456789012")
    assert "mobile number" in privacy.find("Ph 98765" + "43210")
    for harmless in ("EE26A005", "27ABCPX0000K1ZG", "30049099", "12249.00", "330220069", "XQC3746B"):
        assert not privacy.find(harmless), harmless


@pytest.mark.parametrize("text,keep", [("Gross 607.10", True), ("No. of Products : 2", True), ("Grand Total", True), ("1,466.00", True), ("HDFC BANK", False), ("Cheque in favour of Someone", False), ("9825518586", False), ("98251 23456", False), ("0253-2591234", False), ("2591234", False), ("5020 0012 3456 78", False), ("Rs 12345", True), ("SGST PAYBLE", True), ("CR/DR NOTE 0.00", True), ("Net Amount Rs. 1,240.00", True), ("GST 5.00", True), ("Prop. R. Sharma", False), ("Auth. Signatory", False), ("UPI shop@okbank", False), ("12,34,567.00", True)])
def test_allow_list_below_the_table(text, keep):
    assert privacy._allowed(text) is keep


@pytest.mark.parametrize("tilted", [False, True])
def test_mask_removes_names_and_numbers_but_keeps_the_table(reg, angled, tilted):
    b = bills.make("mask", 88, [r.batch for r in reg.rows], "ruled", 5, set(reg.codes))
    d = bills.draw(b, 1650)
    img = d.image.copy()
    pen, f = ImageDraw.Draw(img), font("sans", 24)
    pen.text((900, 20), f"PAN {PAN}", font=f, fill=(0, 0, 0))
    y = d.boxes["foot"][1] + 190
    pen.text((60, y), "Bank HDFC A/c No 12345" + "6789012", font=f, fill=(0, 0, 0))
    if tilted:
        img, _ = angled(img)
    m = privacy.mask(img)
    assert m.image is not None and m.image.size == img.size
    from aushank import witness
    text = " ".join(w.text for w in witness.words(m.image))
    assert not privacy.find(text) and "HDFC" not in text and PAN not in text
    seller = " ".join(w.text for w in witness.words(d.image))[:12]
    assert seller not in text
    lines, _ = witness.read(page.straighten(m.image)[0])
    assert len(lines) == 5 and str(f"{b.amount_total:.2f}") in text


FIVE = "98251" + " " * 6 + "23456"


@pytest.mark.parametrize("where", ["below the table", "on the table"])
def test_mask_leaves_nothing_private_wherever_it_stands(reg, where):
    import cv2
    import numpy as np

    from aushank import witness
    b = bills.make("mask", 88, [r.batch for r in reg.rows], "ruled", 6, set(reg.codes))
    d = bills.draw(b, 1500)
    img = Image.new("RGB", (d.image.width, d.image.height + 320), "white")
    img.paste(d.image, (0, 0))
    f, x, last = font("sans", 22), d.boxes["batch:0"][0] - 60, d.boxes["row:5"][3]
    pen, foot = ImageDraw.Draw(img), d.boxes["foot"][1] + 175
    dy = 40 if where == "below the table" else 80                                                                       # close under the last batch number, where OCR takes it for one more line
    pen.rectangle((0, last + 2, img.width, last + dy + 34), fill="white")
    pen.text((x, last + dy), f"PAN {PAN}", font=f, fill=(0, 0, 0))
    if where == "below the table":
        pen.text((60, foot), "0253-" + "2591234", font=f, fill=(0, 0, 0))
        pen.text((760, foot), FIVE, font=f, fill=(0, 0, 0))
        q = cv2.resize(cv2.QRCodeEncoder.create().encode(f"upi://pay?pa=shop@okbank&gstin={GSTIN}"), None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST)
        img.paste(Image.fromarray(q).convert("RGB"), (60, foot + 60))
        assert cv2.QRCodeDetector().detectAndDecode(np.asarray(img)[..., ::-1].copy())[0]
    else:
        pen.text((400, d.boxes["row:3"][1] + 2), "GANESH MEDICAL Ph " + FIVE, font=font("sans_bold", 22), fill=(70, 50, 160))
        pen.rectangle((d.boxes["row:4"][0] + 70, d.boxes["row:4"][1] + 2, d.boxes["batch:4"][0] - 200, d.boxes["row:4"][3] - 2), fill="white")
        pen.text((d.boxes["row:4"][0] + 90, d.boxes["row:4"][1] + 4), GSTIN, font=f, fill=(0, 0, 0))
    m = privacy.mask(img)
    assert m.image is not None, m.dropped
    lines, _ = witness.table(ws := witness.words(page.straighten(m.image)[0]))
    text = " ".join(w.text for w in ws)
    assert not [t for t in (PAN, "2591234", "98251", "23456") if t in text], text
    assert not cv2.QRCodeDetector().detectAndDecode(np.asarray(m.image)[..., ::-1].copy())[0]
    got = {codes.batch(ln.get("batch")) for ln in lines}
    assert sum(codes.batch(ln["batch"]) in got for ln in b.lines) >= (6 if where == "below the table" else 5)             # the table itself is still there


def test_mask_keeps_rows_that_ocr_lost_when_the_set_names_them(reg):
    """OCR ends the table at the word 'Total' inside a product name. The rows after it are on the bill and must not be painted over."""
    from aushank import witness
    b = bills.make("mask", 89, [r.batch for r in reg.rows], "ruled", 6, set(reg.codes))
    b.lines[3]["product"] = "SUB TOTAL CARE SYP"
    img = bills.draw(b, 1650).image
    after = [x["product"] for x in b.lines[4:]]
    seen = [" ".join(w.text for w in witness.words(privacy.mask(img, known).image)) for known in ((), tuple(after))]
    assert all(privacy.names(seen[1], n) for n in after) and not all(privacy.names(seen[0], n) for n in after)


def test_page_without_a_table_is_dropped():
    img = Image.new("RGB", (800, 600), "white")
    ImageDraw.Draw(img).text((40, 40), "A letter with no table at all", font=font("sans", 28), fill=(0, 0, 0))
    assert privacy.mask(img).image is None


def test_commit_scan_stops_private_data(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import private_scan
    f = ROOT / "results" / "scan_test_tmp.json"
    f.parent.mkdir(exist_ok=True)
    try:
        f.write_text('{"text": "GSTIN ' + GSTIN + '"}', encoding="utf-8")
        assert private_scan.check(["results/scan_test_tmp.json"])
        f.write_text('{"text": "batch EE26A005 expiry 12/27 amount 607.10"}', encoding="utf-8")
        assert not private_scan.check(["results/scan_test_tmp.json"])
    finally:
        f.unlink(missing_ok=True)
    assert subprocess.run([sys.executable, str(ROOT / "tools/private_scan.py"), "README.md", "docs/DATA.md", "src/aushank/reader.py"], capture_output=True).returncode == 0


def test_a_signature_and_sideways_print_do_not_survive_as_an_amount(reg):
    """On a real bill OCR read a digit into the phone number that ran up the margin, and the whole box was copied. The same with signatures."""
    from aushank.witness import Word
    h = 20.0
    assert privacy._printed(Word("607.10", 0, 0, 70, 20, 1), h) and privacy._printed(Word("1", 0, 0, 9, 21, 1), h) and privacy._printed(Word("3706.00", 0, 0, 130, 42, 1), h)
    for text, box in (("30/4/22", (0, 0, 260, 220)), ("1", (0, 0, 18, 90)), ("10", (0, 0, 22, 120))):
        assert not privacy._printed(Word(text, *box, 1), h), (text, box)
    b = bills.make("mask", 88, [r.batch for r in reg.rows], "ruled", 5, set(reg.codes))
    d = bills.draw(b, 1500)
    img = Image.new("RGB", (d.image.width + 120, d.image.height), "white")
    img.paste(d.image, (120, 0))
    label = Image.new("RGB", (260, 30), "white")
    ImageDraw.Draw(label).text((4, 2), "Ph 98251" + "23456", font=font("sans", 22), fill=(0, 0, 0))
    up, y = label.rotate(90, expand=True), int(d.boxes["row:1"][1])
    img.paste(up, (10, y))
    m = privacy.mask(img)
    assert m.image is not None, m.dropped
    margin = m.image.crop((0, 0, 60, img.height)).convert("L")
    assert margin.getextrema()[0] > 200, "something in the margin beside the table is still there"
    lines, _ = __import__("aushank.witness", fromlist=["read"]).read(page.straighten(m.image)[0])
    assert len(lines) == 5


def test_a_line_just_above_bent_headings_and_a_signature_with_a_date_do_not_survive(reg):
    b = bills.make("mask", 88, [r.batch for r in reg.rows], "ruled", 5, set(reg.codes))
    d = bills.draw(b, 1500)
    img, last = d.image.copy(), d.boxes["row:4"][3]
    pen = ImageDraw.Draw(img)
    from aushank import witness
    _, at = witness.read(img)
    y = at[0] - 26
    pen.rectangle((0, y - 6, img.width, y + 22), fill="white")
    pen.text((60, y), "Ph 98251" + "23456  D.L.No", font=font("sans", 22), fill=(0, 0, 0))
    before = img.crop((60, int(y), 400, int(at[0] - 0.2 * 22)))
    assert before.convert("L").getextrema()[0] < 100
    pen.rectangle((0, last + 4, img.width, last + 130), fill="white")
    pen.text((500, last + 60), "Someone 8/4/22", font=font("sans", 40), fill=(20, 20, 120))
    m = privacy.mask(img)
    assert m.image is not None, m.dropped
    text = " ".join(w.text for w in witness.words(m.image))
    assert "8/4/22" not in text and "Someone" not in text and "98251" not in text
    assert m.image.crop((60, int(y), 400, int(at[0] - 0.2 * 22))).convert("L").getextrema()[0] > 200
    assert len(witness.read(page.straighten(m.image)[0])[0]) == 5


def test_a_heading_that_cannot_be_named_does_not_open_the_edge():
    """A tuning bill: the last two headings were misspelled and the paper rose there, so half of a phone line stayed."""
    import numpy as np
    from types import SimpleNamespace as W
    words = [("Qty", 100, 200), ("Batch No.", 300, 200), ("Exp.", 450, 200), ("Rate", 600, 198), ("Gr. Amout", 800, 190), ("Net Amout", 1000, 180)]
    ws = [W(text=t, cx=x, cy=y, x0=x - 40, x1=x + 40, y0=y - 11, y1=y + 11) for t, x, y in words] + [W(text="98251" + "23456", cx=900, cy=y0, x0=800, x1=1000, y0=y0 - 11, y1=y0 + 11) for y0 in (160,)]
    edge = privacy._above(ws, (185, 212), 22.0, np.array([100.0, 450.0, 800.0, 1000.0], np.float32))
    assert abs(edge[1] - 189) < 1.5 and abs(edge[2] - 179) < 1.5 and abs(edge[3] - 169) < 1.5


def test_a_serial_number_joined_to_its_tax_code_is_no_account_number():
    import re
    from aushank import privacy
    assert not any(re.search(privacy._LONG, x) for x in ("230049079LINID 600", "1030049099", "133049990", "30049079"))
    assert all(re.search(privacy._LONG, x) for x in ("123456789", "50100234567890", "A/c 918020012345678"))


def test_extra_boxes_only_take_away():
    """configs/more_masks.json: what was found left over on a page is covered, and nothing else changes."""
    import numpy as np
    fetch_bills = pytest.importorskip("fetch_bills", reason="the program that masks real bills is not in the public copy")
    img = Image.new("RGB", (200, 100), "black")
    px = np.asarray(fetch_bills.cover(img, [[0.5, 0.0, 1.0, 0.25]]))
    assert (px[:25, 100:] == 255).all() and (px[25:] == 0).all() and (px[:, :100] == 0).all() and np.asarray(img).max() == 0
    with pytest.raises(ValueError):
        fetch_bills.cover(img, [[10, 20, 30, 40]])
    assert all(len(b) == 4 and 0 <= min(b) and max(b) <= 1 for boxes in fetch_bills.covers().values() for b in boxes)
