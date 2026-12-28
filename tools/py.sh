#!/bin/sh
# Runs a script with a Python 3.10 or newer that really works:   sh tools/py.sh tools/progress.py status
# Each candidate is tried first, because on Windows `python3` is often a Microsoft Store stub: it is found, and then it fails.
here=${0%[/\\]*}; [ "$here" = "$0" ] && here=.
root=$(CDPATH= cd -- "$here/.." && pwd) || exit 1
PYTHONUTF8=1; export PYTHONUTF8
works() { "$@" -c 'import sys; sys.exit(sys.version_info < (3, 10))' </dev/null >/dev/null 2>&1; }      # the hooks read their call from stdin: leave it alone
for p in "$root/.venv/bin/python" "$root/.venv/Scripts/python.exe" python3 python; do
  works "$p" && exec "$p" "$@"
done
works py -3 && exec py -3 "$@"
echo "No Python 3.10 or newer works here. Install one, then run: python start.py (Windows: py start.py)" >&2
exit 127
