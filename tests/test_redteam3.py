"""Red team, third round, 26 December 2026: false all-clears that the first two rounds left. All failed when they were written.

Replies are hand-made; batch numbers on the lists are the real, public ones; every other number is invented."""
import json

import pytest
from PIL import Image
from test_redteam import EXPIRY, LISTED, Fake, _app, _bill, _reply, _row, m                      # noqa: F401

from aushank import check, codes, complete
from aushank.methods import second_look
from aushank.reader import Config, Doc, Reader
from aushank.schema import BillReading, Cell, Completion, Line, ReadLine, Token


# ---- 3. a subtotal with a name is no whole bill ---------------------------------------------------------------------------
@pytest.mark.parametrize("label", ["Cipla Total", "Total Schedule H", "Page Total", "Total cold chain items", "Amount B/F"])
def test_a_part_total_is_no_whole_bill(m, label):                                                # noqa: F811
    tot = {"item_count": None, "amounts": [{"label": label, "amount": "300.00"}, {"label": "Grand Total", "amount": "700.00"}]}
    assert not _app(m, _reply(_bill("HK77120", "04/28")), totals=tot)[1].rows_proven


def test_a_total_beside_a_larger_figure_before_discount_still_proves_the_bill(m):                # noqa: F811
    tot = {"item_count": None, "amounts": [{"label": "Gross Amount", "amount": "360.00"}, {"label": "Net Amount", "amount": "300.00"}]}
    assert _app(m, _reply(_bill("HK77120", "04/28")), totals=tot)[1].rows_proven
