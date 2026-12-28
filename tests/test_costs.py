"""The affordability calculator: measured values come from result files, the page and the document do the same sums, and no input breaks it."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cost_facts  # noqa: E402

COSTS = json.loads((ROOT / "product/costs.json").read_text(encoding="utf-8"))
SRC = ROOT / "internal/ui_src/calc.js"                                              # the public copy has the joined page only


def script() -> str:
    text = SRC.read_text(encoding="utf-8") if SRC.exists() else (ROOT / "app/index.html").read_text(encoding="utf-8")
    if "const calcNumber" not in text:
        pytest.skip("the calculator is not in this copy")
    return text[text.index("const calcNumber"):text.index("function calcView")]


def by_page(inputs: list) -> list:
    if not shutil.which("node"):
        pytest.skip("node is not here")
    code = script() + f"\nconst c={json.dumps(COSTS)};console.log(JSON.stringify({json.dumps(inputs)}.map(x=>calcMath(x,c))))"
    return json.loads(subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def test_the_file_is_what_the_results_give():
    assert COSTS == json.loads(json.dumps(cost_facts.facts()))
    assert all((ROOT / x["source"]).exists() for x in COSTS["measured"]) and all("no" in x["why"].lower() for x in COSTS["assumptions"])


def test_page_and_script_do_the_same_sums():
    got = by_page([s["input"] for s in COSTS["scenarios"]])
    for s, g in zip(COSTS["scenarios"], got):
        for k, v in s["output"].items():
            assert g[k] == pytest.approx(v, abs=0.006), (s["id"], k)


def test_the_table_of_the_document_is_made_by_the_same_sums():
    assert cost_facts.table(COSTS) in (ROOT / "docs/DEPLOYMENT.md").read_text(encoding="utf-8")


def test_what_the_document_says_about_people_and_the_card():
    cards = [s["output"] for s in COSTS["scenarios"] if s["input"]["reader"] == "gpu"]
    assert len(cards) == 3 and all(o["people"] > o["reading"] + o["idle"] for o in cards)


def test_the_figures_already_in_the_document_follow_from_the_calculator():
    base = COSTS["scenarios"][0]["input"]
    day, evening, full = by_page([{**base, "reader": "gpu", "bills": 1000, "days": 1, "hours": 24, "start": 0, "minutes": 0}, {**base, "reader": "cpu", "bills": 30}, {**base, "reader": "cpu", "bills": 626, "hours": 24}])
    text = (ROOT / "docs/DEPLOYMENT.md").read_text(encoding="utf-8")
    assert round(day["total"]) == 933 and round(day["per_bill"], 2) == 0.93 and round(day["reading"]) == 72 and round(evening["need"] * 60) == 69 and full["fits"] and full["most"] == 626
    assert "933 rupees" in text and "| 0.93 |" in text and "69 minutes" in text


def test_a_number_that_cannot_be_read_is_named_and_never_guessed():
    base = COSTS["scenarios"][1]["input"]
    odd = by_page([{**base, "minutes": "1,5"}, {**base, "wage": "abc"}, {**base, "bills": "-5"}, {**base, "wage": "1,50,000", "minutes": "1.5", "hosting": ""}])
    assert [g["unread"] for g in odd] == [["minutes"], ["wage"], ["bills"], []]
    assert odd[3]["input"]["wage"] == 100000 and odd[3]["input"]["minutes"] == 1.5                       # lakhs are read, and held at the most that the page takes


@pytest.mark.parametrize("odd", ["", "abc", None, "-5", "1e400", "NaN", 1e300, "  ", "१०"])
def test_no_input_gives_a_broken_figure(odd):
    base = COSTS["scenarios"][1]["input"]
    for g in by_page([{**base, k: odd} for k in base] + [{k: odd for k in base}, {}]):
        assert all(v is not None and v >= 0 for k, v in g.items() if k not in ("per_bill", "input", "warn", "fits", "unread")), g        # JSON writes NaN and infinity as null
        assert g["per_bill"] is None or g["per_bill"] >= 0


def test_it_says_when_it_does_not_pay():
    base = COSTS["scenarios"][0]["input"]
    tiny, slow, idle, people, never, comma = by_page([{**base, "bills": 5}, {**base, "bills": 500, "hours": 8}, {**base, "reader": "gpu", "bills": 30, "hours": 8}, {**base, "reader": "gpu", "bills": 2000, "hours": 4}, {**base, "reader": "gpu", "bills": 20000, "hours": 1}, {**base, "bills": "1,000"}])
    said = lambda g, w: any(w in x for x in g["warn"])                                # noqa: E731
    assert said(tiny, "so few bills") and said(slow, "cannot keep up") and not slow["fits"] and said(idle, "waiting") and said(people, "every working day") and said(never, "more than one card") and comma["pages"] == 26000


def test_no_word_that_promises_something():
    text = (SRC.read_text(encoding="utf-8") if SRC.exists() else script()).lower()
    assert not any(w in text for w in ("safe", "roi", "return on", "payback", "—"))
