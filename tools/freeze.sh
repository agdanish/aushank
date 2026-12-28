#!/usr/bin/env bash
# The freeze. After this, code, settings, labels, the list and the test plan cannot change, and the test splits may be read once.
#   bash tools/freeze.sh                        needs labels of the blind bills that a person checked
#   ALLOW_UNCHECKED=1 bash tools/freeze.sh      without them: takes the second draft, and every report says that no person checked it
#   DRY=1 ...                                   everything except the commit and the tag, to see today whether it would work
# A freeze that stops leaves everything as it was. Run it again.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
py="sh tools/py.sh"; what=(src configs evaluate.py docs/TEST_PLAN.md data); done=
say() { echo; echo "== $1   (after $SECONDS s)"; }
stop() { echo "NOT FROZEN: $1"; exit 1; }
m=data/bills/manifest.jsonl; was=$(mktemp); [ ! -f $m ] || cp $m "$was"
trap '[ -n "$done" ] || { rm -f LOCKS.json; [ ! -s "$was" ] || cp "$was" $m; }; rm -f "$was"' EXIT
if git rev-parse -q --verify refs/tags/freeze-v1 >/dev/null; then done=1; stop "it is frozen already, tag freeze-v1 at $(git rev-parse --short freeze-v1)"; fi
[ ! -f LOCKS.json ] || { git ls-files --error-unmatch LOCKS.json >/dev/null 2>&1 && done=1 && stop "LOCKS.json is committed, but the tag freeze-v1 is missing"; rm -f LOCKS.json; }
[ -z "$(git status --porcelain -- "${what[@]}" | grep -v " $m\$" || true)" ] || { git status --short -- "${what[@]}"; stop "commit your changes first"; }

if [ -f $m ]; then
  say "labels of the test bills"
  if [ ! -f data/labels/checked/blind.csv ]; then
    echo "WARNING: blind labels were not checked by a person. The report will say so."
    [ "${ALLOW_UNCHECKED:-0}" = 1 ] || stop "to freeze anyway: ALLOW_UNCHECKED=1 bash tools/freeze.sh"
  fi
  # The labels are locked with the rest, so they have to be in the manifest before. What this prints is about test bills: it goes to a file that nobody reads before the test run.
  mkdir -p state/auto; $py scripts/label_page.py blind --apply > state/auto/blind-labels.log 2>&1 || stop "the labels of the test bills could not be put in: state/auto/blind-labels.log"
  $py - <<'P'
import json, sys
rows = [json.loads(x) for x in open("data/bills/manifest.jsonl", encoding="utf-8") if x.strip()]
rows = [r["truth"] for r in rows if r["split"] == "blind"]
got = [t for t in rows if any(x.get("batch") for x in t["lines"])]
print(f"{len(got)} of {len(rows)} test bills have labels, {sum(len(t['lines']) for t in got)} lines, {got[0].get('labels') if got else ''}")
sys.exit(0 if len(got) >= 0.5 * len(rows) else "NOT FROZEN: fewer than half of the test bills have labels, so there would be nothing to test")
P
fi

say "tests"; env -u ALLOW_UNCHECKED -u DRY $py -m pytest -q          # one of them tries this script without the word
say "lock"; $py tools/locks.py make
if [ "${DRY:-0}" = 1 ]; then echo "DRY RUN: it would work. Nothing was committed or tagged."; exit 0; fi
git add LOCKS.json; [ ! -f $m ] || git add $m
git commit -qm "Freeze: code, settings, labels, list and test plan" -- LOCKS.json $([ ! -f $m ] || echo $m)
done=1; git tag freeze-v1
$py tools/locks.py check
echo "Frozen at $(git rev-parse --short HEAD), after $SECONDS s. Send the fingerprint above to the person, then go on with the test run."
