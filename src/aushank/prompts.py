"""Every prompt sent to Patram, in one place and versioned.

The wording follows patterns that BharatGen has published with recorded output: name what the page
is, "Read the table of ...", "Reply with JSON only: an object with the key lines, a list with one
object per row, each with the keys ...", "Use null for anything that is not on the page". Asking
for the serial number gives plain code a way to notice a missing line.

VERSION is part of the recording key. Change it whenever a string changes.

``layout="markdown"`` is a switch that is off (reader.Config.layout): the same requests with a markdown table in place of JSON. The prompt is
part of the recording key too, so these replies never mix with the others, and VERSION stays.
"""
from __future__ import annotations

VERSION = "b3"

_COLS = ("sno (the serial number printed at the start of the row), product (the medicine name as printed), "
         "batch (the batch number: copy every letter and digit exactly, one by one), "
         "expiry (the expiry month and year as printed), "
         "qty (the billed quantity as printed, without the free quantity), "
         "amount (the last amount printed on the row, at the right-hand edge)")

_ITEMS = ("product (the item name as printed), qty (the number of pieces as printed), "
          "amount (the price for the whole row at the right-hand edge, copied exactly as printed, as a string)")

_TAIL = ("One object per printed row, in order from top to bottom. Never skip a row and never repeat one. "
         "Do not read total rows. Reply with JSON only. Use null for anything that is not on the page.")

_DOUBT = (' Also give a second key, unclear: a list of the serial numbers of rows where the batch number is on the page '
          'but cannot be read with confidence. Mark anything you cannot read clearly.')


WHAT = {"bill": "This is a purchase bill from a medicine distributor to a medicine shop.",
        "list": "This is a page of a government list of medicine batches that failed a quality test.",
        "receipt": "This is a receipt from a shop or a restaurant."}


HEADINGS = "sno | product | batch | expiry | qty | amount"            # parse.py knows these names

_GRID = (f" Reply with a markdown table only, with exactly these column headings: {HEADINGS}. Here {_COLS}. "
         "One table row per printed row, in order from top to bottom. Never skip a row and never repeat one. "
         "Do not read total rows. Leave a cell empty for anything that is not on the page.")


def table(kind: str = "bill", layout: str = "json") -> str:
    """The plain request, and the baseline: one look at the whole page."""
    if layout == "markdown" and kind != "receipt":
        return f"{WHAT[kind]} Read the table of medicines.{_GRID}"
    if kind == "receipt":                                             # the public benchmark, which has no batch numbers
        return (f"{WHAT[kind]} Read the list of items bought. "
                f"Reply with JSON only: an object with the key lines, a list with one object per row, each with the keys {_ITEMS}. {_TAIL}")
    return (f"{WHAT[kind]} Read the table of medicines. "
            f"Reply with JSON only: an object with the key lines, a list with one object per row, each with the keys {_COLS}. {_TAIL}")


def table_with_doubt(kind: str = "bill") -> str:
    """The same request with Patram's own abstention switched on. This is the second baseline."""
    return table(kind) + _DOUBT


def strip(kind: str = "bill", layout: str = "json") -> str:
    """One strip of the table, enlarged, with the column headings on top."""
    if kind == "receipt":
        return (f"This picture is one strip cut from the list of items on a receipt. Read its rows. Reply with JSON only: an object with the key lines, "
                f"a list with one object per row, each with the keys {_ITEMS}. A row cut off at the edge of the picture still counts. {_TAIL}")
    where_from = "on a distributor's bill" if kind == "bill" else "in a government list"
    if layout == "markdown":
        return (f"This picture is one strip cut from the table of medicines {where_from}. The first line is the column headings. "
                f"Read the rows under it. A row cut off at the edge of the picture still counts.{_GRID}")
    return (f"This picture is one strip cut from the table of medicines {where_from}. The first line is the column headings. "
            f"Read the rows under it. Reply with JSON only: an object with the key lines, a list with one object per row, "
            f"each with the keys {_COLS}. A row cut off at the edge of the picture still counts. {_TAIL}")


def where(kind: str = "bill") -> str:
    """Element request: where the table is. Only the vertical position is used."""
    if kind == "receipt":
        return ("Find the list of items bought on this receipt. Reply with JSON only, with the key rows (all item rows together, without the shop's name "
                'and address above them and without the totals below them, as {"bbox": [x0, y0, x1, y1]}).')
    return ("Find the table of medicines on this page. Reply with JSON only, with the keys document (one of: medicine purchase bill, "
            "stock issue voucher, medicine cash memo, medicine pack or strip, other), "
            'headings (the row of column headings, as {"bbox": [x0, y0, x1, y1]}), '
            'rows (all medicine rows together, without the headings and without the totals, as {"bbox": [x0, y0, x1, y1]}) '
            "and has_batch_column (true if the table has a column for batch numbers).")


def totals(kind: str = "bill") -> str:
    """The part under the table. Its totals let plain arithmetic warn when a line may be missing.

    Amounts come with the words beside them, because many bills also print one subtotal per tax rate. A sum that agrees
    with such a subtotal would only show that the lines of that one rate were read.
    """
    if kind == "receipt":
        return ("This is a receipt from a shop or a restaurant. Read only the part below the list of items. Reply with JSON only, with the key amounts "
                "(a list with one object for every amount of money printed there, each with the keys label, the words printed beside it, and amount, "
                "copied exactly as printed, as a string). Use null for anything that is not on the page.")
    return ("This is a purchase bill from a medicine distributor. Read only the part below the table of medicines, and the total row of "
            "the table if there is one. Reply with JSON only, with the keys item_count (the number printed beside words such as "
            "No. of Products, Total Items or Items; null if no such count is printed), amounts (a list with one object for every amount of money "
            "printed there that stands for the whole bill, such as sub total, gross, discount, tax, net and grand total, each with the keys label, "
            "the words printed beside it, and amount, a plain number without commas) and tax_rows (if there is a small table with one row per tax rate, "
            "such as GST 5% and GST 12%: a list with one object per row, each with the keys label and amount, the first amount of that row; otherwise []). "
            "Use null for anything that is not on the page.")


def spell(row_hint: str) -> str:
    """One row, one code, character by character. Every character then carries its own probability."""
    return (f"Look only at the row for {row_hint}. What is printed in its batch number column? "
            "Copy the characters one at a time, in order, with a space between them, and reply with nothing else. "
            "If the batch number is not printed or cannot be read, reply: null")


def count_rows() -> str:
    return ("How many medicine rows does the table on this bill have? Count each printed row once. Do not count the headings or the totals. "
            "Reply with the number only.")


ALL = {"table": table(), "table_with_doubt": table_with_doubt(), "strip": strip(), "where": where(), "totals": totals(), "count": count_rows(),
       "spell": spell("PRODUCT")}
