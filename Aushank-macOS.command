#!/bin/sh
# macOS: double click. If macOS refuses a file from the internet: System Settings, Privacy & Security, "Open Anyway". Or in Terminal: sh aushank.sh
cd "$(dirname "$0")" || exit 1
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
for v in 3.13 3.12 3.14 3.11 3.10; do PATH="$PATH:/Library/Frameworks/Python.framework/Versions/$v/bin"; done
export PATH
sh ./aushank.sh "$@"
echo
printf "Press Enter to close this window. "
read -r _
