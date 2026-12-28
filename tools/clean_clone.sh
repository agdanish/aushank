#!/usr/bin/env bash
# What a judge does: no login, empty folder, no GPU.    clean_clone.sh https://github.com/<owner>/<repo>
set -euo pipefail
py=$(cd "$(dirname "$0")" && pwd)/py.sh
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT; export HOME=$d GIT_TERMINAL_PROMPT=0 PYTHONUTF8=1; unset GITHUB_TOKEN GH_TOKEN HF_TOKEN || true
git -c credential.helper= clone --depth 1 "$1" "$d/r" && cd "$d/r"
test -f LICENSE
sh "$py" -m venv "$d/v"
v="$d/v/bin/python"; [ -x "$v" ] || v="$d/v/Scripts/python.exe"          # Windows has the second one
"$v" -m pip install -q -r requirements.txt
"$v" tools/locks.py check || [ ! -f LOCKS.json ]
if [ ! -f results/summary.json ]; then      # an entry without a reply of Patram: the one table that comes from recordings in the copy
  "$v" scripts/real_readings.py --out "$d/again.json" > /dev/null
  cmp results/public_readings.json "$d/again.json" || { echo "REPLAY DIFFERS in results/public_readings.json"; exit 1; }
  "$v" tools/claims.py README.md docs/WRITEUP.md docs/VIDEO.md
  echo "CLEAN CLONE OK: no run with Patram in this copy; what it says about recordings of others comes out again"; exit 0
fi
"$v" reproduce.py | tee "$d/out.txt" | tail -n 3          # stops this script when a figure differs from the stored one
echo "CLEAN CLONE OK: a stranger gets the published numbers without a GPU"
