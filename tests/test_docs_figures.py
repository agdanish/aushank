"""The two pages about the use of Patram and about running it for shops are typed by hand. Every figure in their text has to stand in a result file, or follow from one by the sum given here."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cost_facts  # noqa: E402


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def leaves(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from leaves(v)
    elif isinstance(x, list):
        for v in x:
            yield from leaves(v)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield round(float(x), 4)


def figures(text):
    """Numbers of three signs or more and all with a decimal point. Links, names of files, dates and names of things are taken out."""
    text = re.sub(r"\]\([^)]*\)|`[^`]*`|\d+ (?:December|November) \d{4}|Patram 1\.5|OCR 3\.0|AVX-512|A30", " ", text)
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.\d+|\d[\d,]*\d{2}", text)}


def sums():
    card, slow = read("results/v3/cost_invented.json"), read("results/v3/cost_processor.json")
    day, hour = 24 * card["inr_per_hour"], 60 * card["pages_per_minute"]
    main, bad = read("results/v3/eligible.json"), [x for k, x in read("results/v3/robust.json")["by_block"].items() if k != "clean" and x["pictures"] == 24]      # a kind of damage counts when all 24 bills were read
    return {round(day), hour, 24 * hour, *(round(day / n, 2) for n in (100, 1000, 5000, 24 * hour)), 100, 1000, 5000, 1113, 15.5,
            round(1000 * main["systems"]["Aushank"]["work"]["count"] / main["pages"]), slow["bills_per_day_never_idle"], round(30 * slow["both_questions"]["mean_s"] / 60), round(1000 * sum(x["simple"]["rows_to_look_at"] for x in bad) / sum(x["pictures"] for x in bad))}


@pytest.mark.parametrize("page, files", [
    ("docs/PATRAM_USE.md", ["results/v3/eligible.json", "results/v3/cord_baseline.json", "results/v3/patram_abilities.json", "results/v3/contribution_invented.json"]),
    ("docs/DEPLOYMENT.md", ["results/v3/eligible.json", "results/v3/cost_invented.json", "results/v3/cost_processor.json", "results/v3/quant_invented.json", "results/audit/main_trace.json", "product/costs.json"])])
def test_every_figure_stands_in_a_result_file(page, files):
    known = {v for f in files for v in leaves(read(f))} | sums()
    text = (ROOT / page).read_text(encoding="utf-8")
    text = "\n".join(x for x in text.splitlines() if x not in cost_facts.table(read("product/costs.json")).splitlines())      # rounded sums: tests/test_costs.py compares that table word for word
    missing = sorted(x for x in figures(text) if x not in known)
    assert not missing, f"{page}: {missing}"


# from the pages that docs/IMPACT.md links: samples tested by States and Union Territories in 2025-26, and the number of the circular
CITED = {141322, 2025, 2026}


def test_every_figure_of_the_impact_page_has_a_source():
    known = {v for f in ("results/external/dms_overlap.json", "results/v3/eligible.json", "results/v3/cost_invented.json", "results/v3/cost_processor.json") for v in leaves(read(f))} | sums() | CITED
    known |= {round(v) for v in leaves(read("results/v3/cost_processor.json"))}
    missing = sorted(x for x in figures((ROOT / "docs/IMPACT.md").read_text(encoding="utf-8")) if x not in known)
    assert not missing, missing


def test_what_is_said_about_two_bills_in_one_picture():
    d = read("product/two_tables.json")
    new = {k: v for k, v in d.items() if k.endswith("other pairs")}
    seen, n = sum(v["asked"] for v in new.values()), sum(v["pictures"] for v in new.values())
    text = (ROOT / "docs/LIMITATIONS.md").read_text(encoding="utf-8")
    assert f"On {n} pictures that we put together from invented bills after the rule was fixed it saw {seen}, and on {d['one bill in the picture']['pictures']} pictures of one bill it asked for nothing" in text
    assert f"Of {n} new pairs in one picture it saw {seen}" in (ROOT / "docs/PRODUCT.md").read_text(encoding="utf-8") and d["one bill in the picture"]["asked"] == 0


def test_every_figure_of_the_outside_check_stands_in_its_result_file():
    text = (ROOT / "docs/EVALUATION.md").read_text(encoding="utf-8")
    part = text[text.index("### A small outside check"):text.index("## 5. Bad pictures")]
    d = read("results/external/gst_invoices.json")
    wide = [q for q in d["each_page"] if q["part"] == "english" and q["layout"] != "thermal"]
    known = {str(int(v)) for v in leaves(d) if v == int(v)} | {str(v) for v in leaves(d)} | {str(len(wide)), str(sum(q["rows"] for q in wide))}
    known |= {str(sum(q["by_name"][w][k] for q in wide)) for w in ("patram", "ocr") for k in ("name", "qty")} | {"4", "8", "2"}
    part = re.sub(r"\]\([^)]*\)|`[^`]*`|Patram 1\.5|CC BY 4\.0|8-bit", " ", part)
    missing = sorted({x for x in re.findall(r"\d+(?:\.\d+)?", part) if x not in known})
    assert not missing, missing
    b = d["english"]["added_afterwards_paired_by_name"]
    assert f"| All English pages, 24 | 88 | {b['patram']['name']} | {b['ocr']['name']} | {b['patram']['qty']} | {b['ocr']['qty']} |" in text
    assert [sum(q["by_name"][w][k] for q in wide) for w in ("patram", "ocr") for k in ("name", "qty")] == [61, 48, 59, 48]
    empty = [q for q in d["each_page"] if q["layout"] == "thermal" and not q["patram"]["extra"] and not q["by_name"]["patram"]["name"]]
    assert len(empty) == 3 and sum(q["rows"] for q in empty) == 16 and all(q["app"]["asks_for_a_count"] for q in d["each_page"] if q["layout"] == "thermal")
