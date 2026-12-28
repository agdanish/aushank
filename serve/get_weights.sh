#!/usr/bin/env bash
# Patram's weights at the pinned revision, for serve/cpu_server.py. Goes on where it stopped; each big file is checked against the sha256 that Hugging Face publishes.
#   bash serve/get_weights.sh [folder]          the token comes from HF_TOKEN, or from a proxy that adds it
set -euo pipefail
REV=02bef1fe7f87ee19288aacca852a7314567e3d96; REPO=bharatgenai/Patram1.5-7B; DIR=${1:-$HOME/models/Patram1.5-7B}; BASE=https://huggingface.co
mkdir -p "$DIR"; cd "$DIR"
hf() { { [ -z "${HF_TOKEN:-}" ] || printf 'header = "Authorization: Bearer %s"\n' "$HF_TOKEN"; } | curl -K - "$@"; }        # on stdin: a command line can be seen by every process
code=$(hf -s -o /dev/null -L -w '%{http_code}' "$BASE/$REPO/resolve/$REV/config.json")
[ "$code" = 200 ] || { echo "NO ACCESS (HTTP $code): accept the conditions on $BASE/$REPO and give a token that can read." >&2; exit 3; }
hf -fsS "$BASE/api/models/$REPO/tree/$REV?recursive=1" | python3 -I -c '
import json, sys
for f in json.load(sys.stdin):
    if f["type"] == "file" and not f["path"].endswith((".png", ".mp4")):
        s = (f.get("lfs") or {}).get("oid", "-")
        if "*" in s:
            sys.exit("Hugging Face hides the checksums from this token")
        print(f["path"], f["size"], s)' > .files
get() {
  mkdir -p "$(dirname "$1")"
  for n in 1 2 3 4 5 6; do
    [ -f "$1" ] && [ "$(stat -c %s "$1" 2>/dev/null || stat -f %z "$1")" = "$2" ] && { [ "$3" = - ] || echo "$3  $1" | sha256sum -c --quiet; } && return 0
    [ -f "$1" ] && [ "$(stat -c %s "$1" 2>/dev/null || stat -f %z "$1")" -ge "$2" ] && rm -f "$1"
    hf -fsSL -C - -o "$1" "$BASE/$REPO/resolve/$REV/$1" || sleep $((n * 5))
  done
  echo "NOT COMPLETE: $1." >&2; return 1
}
while read -r path size sum; do get "$path" "$size" "$sum" & while [ "$(jobs -rp | wc -l)" -ge 3 ]; do wait -n || exit 4; done; done < .files
while [ -n "$(jobs -rp)" ]; do wait -n || exit 4; done
while read -r path size _; do [ "$(stat -c %s "$path" 2>/dev/null || stat -f %z "$path")" = "$size" ] || { echo "missing: $path" >&2; exit 4; }; done < .files
echo "$REV" > .revision; echo "COMPLETE $DIR at $REV"
