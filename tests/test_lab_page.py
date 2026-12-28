"""The Evidence Lab on the page: it is reachable, it names what is recorded and invented, and it can neither answer a question nor touch a stored bill."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "app/index.html").read_text(encoding="utf-8")
LABS = PAGE[PAGE.index("const LABS={"):PAGE.index("// ---- talking to the app")] if PAGE.index("const LABS={") < PAGE.index("// ---- talking to the app") else PAGE[PAGE.index("const LABS={"):PAGE.index("let poll,shown=")]


def test_the_lab_is_one_press_away_on_every_screen():
    nav, tabs = PAGE[PAGE.index("<nav"):PAGE.index("</nav>")], PAGE[PAGE.index('<div id="tabbar"'):PAGE.index('<dialog id="dlg"')]
    assert 'data-go="lab"' in nav and 'data-go="lab"' in tabs and 'id="v-lab"' in PAGE and "lab:'Evidence Lab'" in PAGE


def test_it_says_what_is_recorded_and_what_is_invented():
    assert "All bills and lists here are invented" in PAGE and "'recorded reading'" in LABS and "'fresh reading'" in LABS and "not from a reader" in LABS


def test_it_calls_only_its_own_routes():
    assert set(re.findall(r"/api/[a-z]+", LABS)) == {"/api/lab"}
    assert not re.search(r"\b(decide|answer|recheck|again)\(", LABS)


def test_an_outcome_is_never_written_into_the_page():
    """What was observed, and whether it is what was expected, comes from the run and from nowhere else."""
    assert "r.observed" in LABS and "r.holds" in LABS and "r.expected" in LABS


@pytest.mark.skipif(not shutil.which("node"), reason="node is not here")
def test_the_script_of_the_page_can_be_read(tmp_path):
    f = tmp_path / "page.js"
    f.write_text(re.search(r"<script>(.*)</script>", PAGE, re.S)[1], encoding="utf-8")
    subprocess.run(["node", "--check", str(f)], check=True)
