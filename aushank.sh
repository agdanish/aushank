#!/bin/sh
# Linux and macOS, one step:   sh aushank.sh        the same words as launch.py: live, results, check, install
# Uses the Python that is here. If none fits, it fetches one of its own into the folder .aushank. No administrator, nothing outside this folder.
cd "$(dirname "$0")" || exit 1
[ -f launch.py ] || { echo "The files of Aushank are not here. Unzip the whole package and start from its folder."; exit 1; }

# Started with a click on Linux there may be no window to read in: open one.
if [ "$#" = 0 ] && [ -z "$AUSHANK_WINDOW" ] && [ ! -t 1 ] && [ ! -p /dev/stdout ] && [ ! -f /dev/stdout ] && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
  export AUSHANK_WINDOW=1
  stay='sh ./aushank.sh; printf "\nPress Enter to close this window. "; read -r _'
  for t in x-terminal-emulator konsole xfce4-terminal kitty alacritty xterm; do
    command -v "$t" >/dev/null 2>&1 || continue
    if [ "$t" = xfce4-terminal ]; then exec "$t" -x sh -c "$stay"; else exec "$t" -e sh -c "$stay"; fi
  done
  if command -v gnome-terminal >/dev/null 2>&1; then exec gnome-terminal -- sh -c "$stay"; fi
fi

BASE=${AUSHANK_HOME:-$PWD/.aushank}
case $BASE in /*) ;; *) BASE=$PWD/$BASE ;; esac
OS=$(uname -s)
fits() {   # the version, 64 bit, and the parts that make an environment, which Debian and Ubuntu keep in a package of its own
  "$1" -c "import os, sys
if not (3, 10) <= sys.version_info[:2] <= (3, 14) or sys.maxsize < 2 ** 32: sys.exit(1)
if not os.path.exists(os.path.join(sys.argv[1], 'ready.json')): import ensurepip, venv" "$BASE" >/dev/null 2>&1
}
go() { p=$1; shift; exec "$p" launch.py "$@"; }

for p in "$BASE"/python/cpython-3.12*/bin/python3.12; do [ -x "$p" ] && fits "$p" && go "$p" "$@"; done
for n in python3.13 python3.12 python3.14 python3.11 python3.10 python3 python; do
  p=$(command -v "$n" 2>/dev/null) || continue
  if [ "$OS" = Darwin ]; then case $p in /usr/bin/*) continue ;; esac; fi      # Apple's own is too old, or only a window that offers other tools
  fits "$p" && go "$p" "$@"
done

# ---- no Python fits: fetch one. uv (Astral, Apache-2.0 or MIT) is pinned with its SHA-256, and checks the Python that it brings
UV=0.14.0
arch=$(uname -m)
[ "$OS" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && arch=arm64
file='' sum=''
case $OS-$arch in
  Darwin-arm64)               file=uv-aarch64-apple-darwin       sum=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
  Darwin-x86_64)              file=uv-x86_64-apple-darwin        sum=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45 ;;
  Linux-x86_64)               file=uv-x86_64-unknown-linux-gnu   sum=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9 ;;
  Linux-aarch64|Linux-arm64)  file=uv-aarch64-unknown-linux-gnu  sum=8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef ;;
esac
fail() {
  echo; for x in "$@"; do echo "$x"; done
  echo "Or install Python 3.13 (64 bit) yourself, from https://www.python.org/downloads/ or with your package manager, and start again."
  exit 1
}
echo "No Python 3.10 to 3.14 that can be used was found here."
[ -n "$file" ] || fail "There is no ready-made one for this system ($OS, $arch)."
for x in /lib/ld-musl-*; do [ -e "$x" ] && fail "This Linux uses musl (Alpine and others). One of the libraries has no ready-made package for it. Use a Linux with glibc."; done
echo "Fetching Python 3.12 from github.com (about 50 MB, once) into $BASE. Nothing else on this computer is changed."
tmp=$BASE/fetch
mkdir -p "$tmp" 2>/dev/null || fail "This folder cannot be written to: $BASE. Copy the Aushank folder to a place that is yours."
url=https://github.com/astral-sh/uv/releases/download/$UV/$file.tar.gz
if command -v curl >/dev/null 2>&1; then curl -fsSL --connect-timeout 15 --retry 2 -o "$tmp/uv.tar.gz" "$url"
elif command -v wget >/dev/null 2>&1; then wget -q -T 15 -t 2 -O "$tmp/uv.tar.gz" "$url"
else fail "Neither curl nor wget is here, so nothing can be fetched."; fi || { rm -rf "$tmp"
  fail "The download did not work. Is the internet there? After the first start Aushank needs none." "Behind a company proxy: set HTTPS_PROXY first."; }
got=$( (sha256sum "$tmp/uv.tar.gz" || shasum -a 256 "$tmp/uv.tar.gz" || openssl dgst -sha256 -r "$tmp/uv.tar.gz") 2>/dev/null | cut -c1-64)
[ "$got" = "$sum" ] || { rm -rf "$tmp"
  fail "The file that came is not the one we checked (SHA-256 differs), so it was deleted and not run." "wanted $sum" "got    ${got:-nothing}"; }
tar -xzf "$tmp/uv.tar.gz" -C "$tmp" || { rm -rf "$tmp"; fail "The file could not be unpacked. Is the disk full?"; }
fetch() { UV_NO_CONFIG=1 UV_CACHE_DIR="$tmp/cache" UV_PYTHON_INSTALL_DIR="$BASE/python" UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download "$tmp/$file/uv" --quiet python install --no-bin 3.12; }
fetch || { UV_SYSTEM_CERTS=true; export UV_SYSTEM_CERTS; fetch; }; code=$?          # the second try takes the certificates of this computer
rm -rf "$tmp"
[ "$code" = 0 ] || fail "Python could not be fetched. Is the internet there? Start again: it begins anew."
for p in "$BASE"/python/cpython-3.12*/bin/python3.12; do [ -x "$p" ] && fits "$p" && go "$p" "$@"; done
fail "The Python that was fetched does not run on this computer."
