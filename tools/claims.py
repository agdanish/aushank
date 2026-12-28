"""Every number in public text must exist in a result file or in docs/sources.json.

python tools/claims.py README.md docs/WRITEUP.md docs/VIDEO.md                  before publishing: no gap may be left either
python tools/claims.py --numbers README.md docs/WRITEUP.md docs/VIDEO.md        while writing: PENDING is allowed

Filled blocks must equal what tools/fill_results.py writes today. Text typed by hand may only use figures from the main tables
and the named sources. It cannot catch a right number in the wrong sentence: a person reads for that."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = ["results/summary.json", "results/risk_coverage.json", "docs/sources.json", "data/registry/failed.meta.json", "results/ocr_baseline.json", "results/public_readings.json", "configs/policy.json", "product/guard_cost.json", "results/speed_*.json", "results/quant/*/summary.json", "results/rerun/*.json"]
LEFT_OUT = {"curves", "failures", "threshold", "app_threshold", "paired", "refused_calls", "useless_replies", "sha256", "all_sha256", "months"}      # long lists that would let almost any number pass


def leaves(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in LEFT_OUT:
                yield from leaves(v)
    elif isinstance(x, list):
        for v in x:
            yield from leaves(v)
    else:
        yield x


def written(v: float) -> set:
    """How a stored figure may be written: as it is, with one decimal, and a share between 0 and 1 as per cent. 3.47 is not "about 3"."""
    out = set()
    for s in [v] + ([100 * v] if isinstance(v, float) and 0 < v < 1 else []):
        t = f"{s:.4f}".rstrip("0").rstrip(".")
        out |= {t, f"{s:.1f}"} | ({f"{s:.2f}"} if "." in t else set())
    return out


def known() -> tuple[set, list]:
    numbers, names = set(), []
    for f in sorted(p for g in FILES for p in ROOT.glob(g)):
        d = json.loads(f.read_text(encoding="utf-8"))
        for v in leaves(d):
            if isinstance(v, str):
                numbers |= set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"https?://\S+", " ", v.replace(",", ""))))
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                numbers |= written(v)
        if "benchmarks" in d:                                       # GLM-5.2 is a name, not a claim
            names += [m for b in d["benchmarks"].get("pharmacy_invoices", {}).values() for m in b["leaderboard"]]
    return numbers, sorted(set(names), key=len, reverse=True)


def held() -> set:
    """How many failed batches the lists in this copy hold, as the app shows it. Counted now, so an older number in a text is found."""
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from aushank.registry import Registry
        return {str(len(Registry.held(ROOT)))}
    except Exception:                                                                       # noqa: BLE001: without the lists nothing may be said about them
        return set()


def blocks() -> dict | None:
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import fill_results
        return {k: v.strip() for k, v in fill_results.blocks().items()}
    except (ImportError, SystemExit):                               # the public copy has no filler: there the numbers inside a block are checked like any others
        return None


if __name__ == "__main__":
    (ok, names), fresh, bad, writing = known(), blocks(), [], "--numbers" in sys.argv
    ok |= held()
    for name in [a for a in sys.argv[1:] if a != "--numbers"]:
        p = ROOT / name
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")

        def block(m):
            if m[1] == "wrong" and (ROOT / "results/public_filter.json").exists():        # it counts the misses one by one, and those on held-back bills are not in the public copy
                return "\n" * m[0].count("\n")
            if fresh is not None and m[1] in fresh and m[2].strip() != sys.modules["fill_results"].placed(fresh[m[1]], name).strip():
                bad.append(f"{name}: the block {m[1]} was changed by hand or is out of date. Run tools/fill_results.py")
            return ("PENDING" if "PENDING" in m[2] else "") + "\n" * m[0].count("\n") if fresh is not None else m[2]
        text = re.sub(r"<!-- fill:([\w-]+) -->\n(.*?)<!-- /fill -->", block, text, flags=re.S)
        for m in names:
            text = text.replace(m, " ")
        text = re.sub(r"```.*?```|`[^`]*`|\(https?://[^)]*\)|https?://\S+|<!--.*?-->", lambda m: "\n" * m[0].count("\n") + " ", text, flags=re.S)
        for n, line in enumerate(text.splitlines(), 1):
            if "PENDING" in line and not writing:
                bad.append(f"{name}:{n}: still PENDING")
            for t in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", re.sub(r"^\s*(?:#+\s*)?\d+[.)]\s", "", line)):
                if t.replace(",", "") not in ok:
                    bad.append(f"{name}:{n}: {t}")
    sys.exit("NOT IN ANY RESULT OR SOURCE FILE, OR NOT FINISHED\n" + "\n".join(bad) if bad else 0)
