"""The annotators are members of the team (docs/rigour/ANNOTATORS.md). No public text may make more of them."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOO_MUCH = re.compile(r"\b(external|outside|third-party|expert)\s+(reviewers?|annotators?|labels?|raters?)|\bindependent\s+(human\s+)?(reviewers?|annotators?|raters?)", re.I)


@pytest.mark.parametrize("name", ["README.md", "docs/WRITEUP.md", "docs/VIDEO.md", "docs/DATA.md", "docs/LIMITATIONS.md", "docs/REPRODUCE.md", "docs/PRODUCT.md"])
def test_no_text_calls_them_external(name):
    f = ROOT / name
    if not f.exists():
        pytest.skip("not here")
    assert not [m[0] for m in TOO_MUCH.finditer(f.read_text(encoding="utf-8"))]


def test_the_rule_finds_what_it_should():
    assert TOO_MUCH.search("typed by two independent reviewers") and TOO_MUCH.search("External annotators")
    assert not TOO_MUCH.search("team-member annotators working independently of one another")
