"""python tools/locks.py make    once, at the freeze (tools/freeze.sh calls it)
python tools/locks.py check   stops on any change to code, settings, labels, splits or the failed-batch list"""
import datetime as dt
import hashlib
import json
import pathlib
import sys

ROOT, FILE = pathlib.Path(__file__).resolve().parents[1], "LOCKS.json"
PATTERNS = ["src/aushank/**/*.py", "evaluate.py", "configs/*.json", "data/registry/failed.csv", "data/registry/failed_all.csv", "data/registry/late_2026.csv", "data/channel.json", "data/labels/checked/*.csv", "data/*/manifest.jsonl", "docs/TEST_PLAN.md"]


def now() -> dict:
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for g in PATTERNS for p in sorted(ROOT.glob(g)) if p.is_file()}


if __name__ == "__main__":
    mode, cur = sys.argv[1] if len(sys.argv) > 1 else "check", now()
    if mode == "make":
        if (ROOT / FILE).exists():
            sys.exit("LOCKS.json exists. It is made once.")
        cur["_made_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        (ROOT / FILE).write_text(json.dumps(cur, indent=1), encoding="utf-8", newline="\n")
        print("locked", len(cur) - 1, "files. Fingerprint:", hashlib.sha256((ROOT / FILE).read_bytes()).hexdigest())
    else:
        if not (ROOT / FILE).exists():
            sys.exit("no LOCKS.json yet")
        was = json.loads((ROOT / FILE).read_text(encoding="utf-8"))
        was.pop("_made_at", None)
        # Labels of real bills and full manifests may be absent from the public copy. A missing file is reported, a changed one stops everything.
        # In the public copy some files were filtered: real bills that did not pass the privacy check are taken out. results/public_filter.json holds both fingerprints of each.
        f = ROOT / "results/public_filter.json"
        known = json.loads(f.read_text(encoding="utf-8"))["files"] if f.exists() else {}
        fits = {k for k, v in known.items() if k in was and v["original_sha256"] == was[k] and v["copy_sha256"] == cur.get(k)}
        if fits:
            print("filtered for the public copy, both fingerprints fit:", ", ".join(sorted(fits)))
        bad = sorted(k for k in was if k in cur and was[k] != cur[k] and k not in fits) + sorted(k for k in cur if k not in was and k.startswith("src/"))
        gone = sorted(k for k in was if k not in cur)
        if gone:
            print("not in this copy:", ", ".join(gone))
        sys.exit("CHANGED AFTER THE LOCK: " + ", ".join(bad) if bad else 0)
