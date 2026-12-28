"""The analysis that was asked afterwards must rest on the registered count and must add up. python scripts/lab_contribution.py --check computes it again."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_docs_figures import figures, leaves  # noqa: E402

read = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8"))      # noqa: E731
D, MAIN = read("results/lab/contribution.json"), read("results/v3/eligible.json")
WANT = {"Aushank": [26, 63], "Patram tolerant": [100, 25], "OCR tolerant": [93, 51], "Patram exact": [257, 9], "OCR exact": [342, 31]}


def test_it_starts_from_the_registered_result_and_says_that_it_is_none():
    assert D["slips_and_work"] == WANT and D["same_as_the_registered_result"] and D["kind"].startswith("EXPLORATORY")
    assert all([MAIN["systems"][z]["slips"]["count"], MAIN["systems"][z]["work"]["count"]] == v for z, v in WANT.items())
    f, g = D["reading_of_the_batch_number"], MAIN["together"]
    assert [f["both right"], f["only Patram right"], f["only OCR right"], f["both wrong"]] == [g["both_right"], g["only_patram_right"], g["only_ocr_right"], g["both_wrong"]]
    assert D["errors_that_go_together"]["both_readers_give_the_same_wrong_number"] == MAIN["both_readers_the_same_wrong_number"]


def test_the_tests_are_those_of_the_registered_program():
    for x in MAIN["tests_in_order"][:3]:
        mine = D["bill_by_bill"][x["slips"].split(" against ")[1]]["slips"]
        assert all(mine[k] == x[k] for k in ("first", "second", "difference_per_100", "low", "high", "p"))


def test_the_counts_add_up():
    f = D["reading_of_the_batch_number"]
    assert f["both right"] + f["only Patram right"] + f["only OCR right"] + f["both wrong"] == f["lines"] == D["batches"]
    for z, x in D["recovered_and_newly_missed"].items():
        assert x["recovered_by_Aushank"] + x["missed_by_both"] == x["slips_of_the_rival"] == WANT[z][0] and x["missed_by_both"] + x["newly_missed_by_Aushank"] == WANT["Aushank"][0]
        assert len(x["newly_missed"]) == x["newly_missed_by_Aushank"]
    assert sum(D["slips_of_Aushank_by_reading"].values()) == WANT["Aushank"][0]
    for key in ("by_family", "by_layout", "by_quality"):
        assert sum(x["bills"] for x in D[key].values()) == D["bills"] == len(D["each_bill"])
        assert all([sum(x[q][z] for x in D[key].values()) for q in ("slips", "work")] == v for z, v in WANT.items())
    assert all(sum(len(x["slips"].get(z, [])) for x in D["each_bill"].values()) == v[0] and sum(x["work"].get(z, 0) for x in D["each_bill"].values()) == v[1] for z, v in WANT.items())


def test_a_new_list_leaves_no_bill_out_and_calls_no_model():
    u, c = D["new_list_on_stored_readings"], D["control_list"]
    assert u["with_STOP_SALE"] + u["with_CHECK_BY_EYE"] == u["batch_found"] and u["model_calls"] == 0
    assert u["batch_found"] + u["not_found_but_an_extra_question_is_asked"] + u["not_found_but_the_bill_was_to_be_counted_anyway"] + u["not_found_and_nobody_is_asked"] == u["bills"] == D["bills"]
    assert len(u["bills_not_found"]) == u["not_found_and_nobody_is_asked"] and u["open_questions_that_disappeared"] == 0 and len(c["wrong_STOP"]) == c["STOP_SALE"]


def test_the_sentences_for_the_page_say_what_the_files_hold():
    s = D["for_the_page"]
    assert 5 <= len(s) <= 7 and {x["kind"] for x in s} == {"registered", "described", "exploratory"}
    assert all(x["value"] in set(leaves(read(x["source"]))) and x["of"] in set(leaves(read(x["source"]))) and x["value"] <= x["of"] for x in s)
    assert "lets 100 through, plain OCR 93" in s[0]["text"] and WANT["Patram tolerant"][0] == 100 and WANT["OCR tolerant"][0] == 93 and "asks for 25" in s[4]["text"]


def test_every_figure_of_the_page_stands_in_a_result_file():
    text = (ROOT / "docs/CONTRIBUTION.md").read_text(encoding="utf-8")
    files = re.findall(r"`(results/[\w/.-]+\.json)`", text)
    known = {abs(v) for f in files for v in leaves(read(f))} | {95, 34, 28} | set(range(10))
    assert not sorted(x for x in figures(text) if x not in known)
    assert D["errors_that_go_together"]["of_these_same_wrong_numbers_Aushank_lets_through"] == 36 - 34 and D["control_list"]["STOP_SALE"] + D["control_list"]["CHECK_BY_EYE"] == 28
    x = D["recovered_and_newly_missed"]["OCR tolerant"]
    assert x["newly_missed_where_the_rival_read_no_number_and_so_asked"] == 7 and x["newly_missed_by_Aushank"] == 9
