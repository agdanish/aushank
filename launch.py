#!/usr/bin/env python3
"""Start Aushank with one command. Nothing has to be installed before, except Python 3.10 or newer.

  python launch.py                 the app with recorded replies of Patram 1.5. No GPU, no key, no model
  python launch.py live            the app with a Patram server that reads your own photo or PDF. Asks how, and shows what it needs
  python launch.py results         computes the main result again from the recorded replies (add --all for every result)
  python launch.py check           says what this computer has and which ways are open on it. Changes nothing
  python launch.py install         only installs. After that the app starts without the internet

Double click: Aushank-Windows.cmd, Aushank-macOS.command, aushank.sh. They only find Python and call this file.

What it does on your computer: it makes the folder .aushank beside this file, with the libraries in it (about 850 MB). No administrator, nothing outside this folder. Delete the folder and it is gone.
Only this file and the standard library are needed until the libraries are there.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLDEST, NEWEST = (3, 10), (3, 14)
WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
WEIGHTS_GB, DISK_GB, MEMORY_GB = 15.5, 26, 14.5                                       # a machine sold with 16 GB shows a little less
MODEL_PAGE = "https://huggingface.co/bharatgenai/Patram1.5-7B"
REVISION = "02bef1fe7f87ee19288aacca852a7314567e3d96"


def say(*lines: str) -> None:
    for x in lines:
        print(x, flush=True)


def stop(*lines: str) -> None:
    say("", *lines)
    sys.exit(1)


# ---- the folder with the libraries ------------------------------------------------------------------------------------------------
def home() -> Path:
    return Path(os.environ.get("AUSHANK_HOME") or ROOT / ".aushank")


def in_env(env: Path) -> Path:
    return env / ("Scripts/python.exe" if WINDOWS else "bin/python")


def wanted_file() -> Path:
    """Which list of exact versions fits this computer."""
    if MAC:
        if platform.machine() != "arm64":
            return ROOT / "launch/requirements-mac-intel.txt"
        if int((platform.mac_ver()[0] or "15").split(".")[0]) < 15:
            return ROOT / "launch/requirements-mac-arm64.txt"
    return ROOT / "launch/requirements.txt"


def fingerprint() -> str:
    return hashlib.sha256(wanted_file().read_bytes() + f"{sys.version_info[:2]}{platform.machine()}".encode()).hexdigest()[:16]


def works(python: Path) -> bool:
    """Not only there: the libraries really load. A copied or half-made folder fails here."""
    try:
        return subprocess.run([str(python), "-c", "import numpy, scipy, PIL, cv2, onnxruntime, rapidocr, pypdfium2"], capture_output=True, timeout=180).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def there(python: Path) -> bool:
    """A quick look at every start: each library is still in the folder. A fifth of a second."""
    try:
        return subprocess.run([str(python), "-c", "import sys, importlib.util as u; sys.exit(not all(u.find_spec(m) for m in 'numpy scipy PIL cv2 onnxruntime rapidocr pypdfium2'.split()))"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def online() -> bool:
    try:
        urllib.request.urlopen("https://pypi.org/simple/pip/", timeout=8).close()
        return True
    except Exception:                                                                 # noqa: BLE001  any reason: no way to the packages
        return False


def watch(cmd: list, log: Path, what: str) -> int:
    """Runs a long command with its output in a file and one moving line on the screen."""
    t, dots = time.time(), sys.stdout.isatty()
    with open(log, "ab") as f:
        p = subprocess.Popen([str(x) for x in cmd], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=ROOT)
        try:
            shown = 0.0
            while p.poll() is None:
                time.sleep(0.3)
                if dots:
                    print(f"\r  {what} ... {time.time() - t:3.0f} s ", end="", flush=True)
                elif time.time() - shown > 20:
                    shown = time.time()
                    say(f"  {what} ... {time.time() - t:.0f} s")
        except KeyboardInterrupt:
            p.terminate()
            p.wait()
            stop("Stopped. Start again at any time: it goes on where it was.")
    if dots:
        print()
    return p.returncode


def install(again: bool = False) -> Path:
    """The Python with the libraries. Made once; a second start takes a second and needs no internet."""
    base = home()
    env, stamp, python = base / "env", base / "ready.json", in_env(base / "env")
    damaged = False
    if not again:
        try:
            if json.loads(stamp.read_text(encoding="utf-8"))["fingerprint"] == fingerprint() and python.exists():
                if there(python):
                    return python
                damaged = True
                say("A library is missing from the folder .aushank. It is made new.")
        except (OSError, ValueError, KeyError):
            pass
    try:
        base.mkdir(parents=True, exist_ok=True)
        (base / "written").write_text("x")
    except OSError as e:
        stop(f"This folder cannot be written to: {base.parent} ({e.strerror}).", "Copy the whole Aushank folder to a place that is yours, such as your Documents, and start it there.",
             "Or name another place for the libraries: set AUSHANK_HOME to a folder of your own.")
    if (free := shutil.disk_usage(base).free / 1e9) < 1.5:
        stop(f"Only {free:.1f} GB are free on this disk. The libraries need about 1.5 GB while they are installed.")
    log = base / "install.log"
    stamp.unlink(missing_ok=True)
    if env.exists() and (again or damaged or not python.exists() or subprocess.run([str(python), "-c", "import pip"], capture_output=True).returncode):
        shutil.rmtree(env, ignore_errors=True)                                        # our own folder: an interrupted start left it unfinished
    say("First start: the libraries are installed into this folder (about 200 MB to download, 850 MB on the disk, one to five minutes). The next start does not need this.")
    if not online() and not os.environ.get("PIP_NO_INDEX"):
        stop("The internet cannot be reached (pypi.org), and the libraries are not here yet.",
             "Connect once and start again. After that Aushank runs without the internet.", "Behind a company proxy: set HTTPS_PROXY first.")
    if not python.exists():
        r = subprocess.run([sys.executable, "-m", "venv", str(env)], capture_output=True, text=True)
        if r.returncode or not python.exists():
            shutil.rmtree(env, ignore_errors=True)
            if uv := shutil.which("uv"):                                              # makes one without the system's own parts
                r = subprocess.run([uv, "venv", "--seed", "--python", sys.executable, str(env)], capture_output=True, text=True)
            if not python.exists():
                v = f"{sys.version_info[0]}.{sys.version_info[1]}"
                stop("This Python cannot make an environment of its own.", *(["On Debian and Ubuntu the part is a package of its own:", f"  sudo apt install python{v}-venv"] if sys.platform == "linux" else
                     ["Install Python from https://www.python.org/downloads/ and start again."]), f"What it said: {(r.stdout + r.stderr).strip()[-300:]}")
    code = watch([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--only-binary", ":all:", "-r", wanted_file()], log, "installing")
    if code or not works(python):
        tail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
        no_wheel = any("No matching distribution" in x or "Could not find a version" in x for x in tail)
        stop("The libraries could not be installed.", *(f"  {x[:200]}" for x in tail), "",
             f"There is no ready-made package for Python {sys.version_info[0]}.{sys.version_info[1]} on this computer. Python 3.13 (64 bit) from https://www.python.org/downloads/ has them all." if no_wheel else "Start again: what is there already is kept.",
             f"Everything pip said: {log}")
    stamp.write_text(json.dumps({"fingerprint": fingerprint(), "python": platform.python_version(), "at": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
    say("  installed.")
    return python


# ---- the app ----------------------------------------------------------------------------------------------------------------------
def port_from(first: int) -> int:
    """The first free port from here on. Another program, or a second Aushank, may hold the usual one."""
    for p in [*range(first, first + 30), 0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    return 0


def asks(url: str, wait: float = 3) -> dict | None:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=wait) as r:      # this computer itself: never through a proxy
            return json.loads(r.read())
    except (OSError, ValueError, urllib.error.URLError):
        return None


def run_app(python: Path, live: bool, a, extra: dict | None = None) -> int:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", **(extra or {})}
    log, first = home() / "app.log", a.port
    for _ in range(5):
        port = port_from(first)
        if port != a.port:
            say(f"Port {a.port} is taken by another program. Taking {port}.")
        with open(log, "wb") as f:
            p = subprocess.Popen([str(python), "app/server.py", "--port", str(port), *([] if live else ["--recorded"])], cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        url, t, up = f"http://127.0.0.1:{port}", time.time(), None
        try:
            while p.poll() is None and time.time() - t < 120 and not (up := asks(f"{url}/api/status")):
                time.sleep(0.3)
            if up:
                break
            text = log.read_text(encoding="utf-8", errors="replace")
            if p.poll() is not None and re.search(r"Address already in use|WinError 10048|Errno (48|98)", text):
                first = port + 1                                                      # somebody was faster
                continue
            p.kill()
            stop("The app did not start. Its last words:", *(f"  {x[:200]}" for x in text.strip().splitlines()[-8:]), f"All of it: {log}", "If libraries are broken: python launch.py --reinstall")
        except KeyboardInterrupt:
            p.terminate()
            stop("Stopped.")
    else:
        stop("No free port was found. Name one: python launch.py --port 9000")
    say("", f"  Aushank is running:  {url}", "")
    if live:
        say("  LIVE. Every photo or PDF that you give is read by Patram now. If the server fails, the app says so. It never shows a recorded reply instead.")
    else:
        say("  RECORDED. Seven invented bills, answered from replies that the real Patram 1.5 gave earlier. The check against the list, the questions to you and the safety rules run now.",
            "  Your own photo needs a model:  python launch.py live")
    say("  Stop it with Ctrl+C, or by closing this window.", "")
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:                                                             # noqa: BLE001  no browser here: the address stands above
            pass
    try:
        code = p.wait()
        say(f"The app ended by itself (code {code}). Its words: {log}")
        return code or 1
    except KeyboardInterrupt:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
        say("Stopped.")
        return 0


# ---- what this computer has -------------------------------------------------------------------------------------------------------
def memory_gb() -> float:
    try:
        if WINDOWS:
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong), *((x, ctypes.c_ulonglong) for x in ("total", "a", "b", "c", "d", "e", "f"))]
            m = M(n=ctypes.sizeof(M))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / 1024 ** 3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (ValueError, OSError, AttributeError):
        return 0.0


def computer() -> dict:
    flags = ""
    try:
        flags = Path("/proc/cpuinfo").read_text()
    except OSError:
        pass
    cards = []
    if smi := shutil.which("nvidia-smi"):
        try:
            r = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
            cards = [(n.strip(), int(m) / 1024) for n, m in (x.rsplit(",", 1) for x in r.stdout.strip().splitlines())] if r.returncode == 0 else []
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return {"system": f"{platform.system()} {platform.release()}", "arch": platform.machine(), "python": platform.python_version(), "cores": os.cpu_count() or 0, "memory": memory_gb(),
            "free": shutil.disk_usage(ROOT).free / 1e9, "avx512": "avx512f" in flags, "amx": "amx_int8" in flags, "cards": cards, "docker": bool(shutil.which("docker"))}


def why_not_cpu(c: dict) -> list[str]:
    """What stands against running Patram on the processor of this computer. Empty: nothing that we know."""
    out = []
    if not sys.platform.startswith("linux") or c["arch"] not in ("x86_64", "AMD64"):
        out.append("our server for a processor was made and run on 64-bit Intel or AMD Linux only")
    elif not (c["avx512"] or c["amx"]):
        out.append("the processor has neither AMX nor AVX-512")
    if c["memory"] < MEMORY_GB:
        out.append(f"16 GB of memory are needed, here are {c['memory']:.0f}")
    if c["free"] < DISK_GB:
        out.append(f"{DISK_GB} GB of free disk are needed, here are {c['free']:.0f}")
    return out


def why_not_gpu(c: dict) -> list[str]:
    out = []
    if not c["cards"]:
        out.append("no NVIDIA card was found")
    elif max(m for _, m in c["cards"]) < 22:
        out.append(f"24 GB on the card are needed, here are {max(m for _, m in c['cards']):.0f}")
    if not c["docker"]:
        out.append("Docker is not installed")
    if not sys.platform.startswith("linux"):
        out.append("the launcher of BharatGen is made for Linux")
    if c["free"] < 40:
        out.append(f"about 40 GB of free disk are needed, here are {c['free']:.0f}")
    return out


def check() -> int:
    c = computer()
    card = ", ".join(f"{n} ({m:.0f} GB)" for n, m in c["cards"]) or "none"
    say("This computer", f"  system     {c['system']}, {c['arch']}", f"  Python     {c['python']}", f"  processor  {c['cores']} cores, AMX {'yes' if c['amx'] else 'no'}, AVX-512 {'yes' if c['avx512'] else 'no'}",
        f"  memory     {c['memory']:.0f} GB", f"  free disk  {c['free']:.0f} GB", f"  NVIDIA     {card}", f"  libraries  {'installed' if (home() / 'ready.json').exists() else 'not installed yet'}", "", "What can run here")
    say("  python launch.py                 yes: recorded replies")
    say("  python launch.py live --url ...  yes: any Patram server that you may use")
    for name, no in (("--processor", why_not_cpu(c)), ("--card", why_not_gpu(c))):
        say(f"  python launch.py live {name:12s}{'yes' if not no else 'no: ' + '; '.join(no)}")
    return 0


# ---- live: a real Patram ----------------------------------------------------------------------------------------------------------
def tell_needs(c: dict) -> None:
    say("", "Patram 1.5 is not part of this package. There are three ways to it:", "",
        "  1  A server that you may use, such as BharatGen's API for hackathon teams",
        "       needs: its address and key. Your bill is sent to that server.",
        "       python launch.py live --url https://ADDRESS/v1",
        "  2  This computer, processor only",
        f"       needs: Linux, a processor with AMX or AVX-512, 16 GB of memory, {DISK_GB} GB of disk, {WEIGHTS_GB} GB to download,",
        f"       a Hugging Face account that has accepted the conditions on {MODEL_PAGE}",
        "       time: a median of about 2 minutes for a bill on 4 cores. Nothing leaves this computer.",
        "       python launch.py live --processor", *(f"       here: {x}" for x in why_not_cpu(c)),
        "  3  This computer, NVIDIA card",
        f"       needs: Linux, Docker, 24 GB on the card (40 for several bills at once), 40 GB of disk, {WEIGHTS_GB} GB to download, the same account",
        "       time: a median of 21 seconds for a bill on an A30.",
        "       python launch.py live --card", *(f"       here: {x}" for x in why_not_gpu(c)), "")


def yes(question: str, a) -> bool:
    if a.yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        stop(question, "Nobody is here to answer. Add --yes to say yes.")
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def models(base: str, key: str) -> list[str] | None:
    """The names of the models there. None: no answer. The key goes only to this address."""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{base}/models", headers={"Authorization": f"Bearer {key}"} if key else {}), timeout=15) as r:
            return [m.get("id", "") for m in json.loads(r.read()).get("data", [])]
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            stop(f"The server at {base} does not accept the key (HTTP {e.code}).", "Set PATRAM_API_KEY, or start again and type it.")
        return [] if e.code in (404, 405) else None                                   # it is there, but does not list its models
    except (OSError, ValueError):
        return None


def by_url(python: Path, a) -> int:
    base = a.url.rstrip("/")
    if not re.match(r"https?://[^/\s]+", base):
        stop(f"That is no address: {base}", "It looks like https://ADDRESS/v1")
    here = re.match(r"https?://(localhost|127\.|\[::1\])", base)
    if base.startswith("http://") and not here:
        say("Careful: this address has no encryption (http). Bill and key could be read on the way.")
    key = os.environ.get("PATRAM_API_KEY", "")
    if not key and not here and sys.stdin and sys.stdin.isatty():
        key = getpass.getpass("Key for this server (not shown, not saved; Enter for none): ").strip()
    names = models(base, key)
    if names is None:
        stop(f"No answer from {base}.", "Is the server running, and does the address end in /v1? Nothing was started, and no recorded reply was put in its place.")
    name = a.model or os.environ.get("PATRAM_MODEL_NAME") or next((n for n in names if "patram" in n.lower()), names[0] if len(names) == 1 else "")
    if not name:
        stop("The server does not say which of its models is Patram" + (f": {', '.join(names[:10])}" if names else "") + ".", "Name it: python launch.py live --url ... --model NAME")
    if names and "patram" not in name.lower():
        say(f"Note: the model there is called {name}. Whether it is Patram 1.5 cannot be seen from here.")
    say(f"Server found: {base}, model {name}")
    return run_app(python, True, a, {"PATRAM_BASE_URL": base, "PATRAM_API_KEY": key or "none", "PATRAM_MODEL_NAME": name})


def token(a) -> str:
    t = os.environ.get("HF_TOKEN", "")
    if not t and sys.stdin and sys.stdin.isatty():
        say(f"A read token of Hugging Face is needed. First accept the conditions on {MODEL_PAGE}, then make one on https://huggingface.co/settings/tokens")
        t = getpass.getpass("Token (not shown, not saved): ").strip()
    return t


def by_processor(python: Path, a) -> int:
    """serve/cpu_server.py, set up as docs/REPRODUCE.md says, step by step. Every step that is done is kept."""
    c = computer()
    base, folder = home(), Path(a.weights).expanduser() if a.weights else home() / "Patram1.5-7B"
    here = (folder / ".revision").exists() and (folder / ".revision").read_text().strip() == REVISION
    no = [x for x in why_not_cpu(c) if not (here and "disk" in x)]
    if no and not a.anyway:
        stop("Patram cannot run on the processor of this computer:", *(f"  - {x}" for x in no), "", "Another way: python launch.py live. To try it all the same: add --anyway.")
    lib = base / "cpu-env"
    if not here:
        say(f"This downloads {WEIGHTS_GB} GB of weights from Hugging Face to {folder}, and about 1 GB of libraries. {DISK_GB} GB of disk are needed in the end; {c['free']:.0f} GB are free.")
        if not yes("Go on?", a):
            return 1
        env = {**os.environ, "HF_TOKEN": token(a)}
        if subprocess.run(["bash", str(ROOT / "serve/get_weights.sh"), str(folder)], env=env).returncode:
            stop("The weights are not complete. Start the same command again: it goes on where it stopped.")
    if not (lib / "ready").exists():
        if not in_env(lib).exists():
            subprocess.run([sys.executable, "-m", "venv", str(lib)], check=True)
        if watch([in_env(lib), "-m", "pip", "install", "--no-input", "--extra-index-url", "https://download.pytorch.org/whl/cpu", "torch", "torchvision", "transformers==4.57.6", "accelerate", "einops", "pillow"], base / "cpu-install.log", "installing PyTorch"):
            stop(f"PyTorch could not be installed. What pip said: {base / 'cpu-install.log'}")
        (lib / "ready").write_text("x")
    port, log = port_from(8011), base / "cpu-server.log"
    clean = {k: v for k, v in os.environ.items() if k not in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")}
    with open(log, "wb") as f:
        p = subprocess.Popen([str(in_env(lib)), "serve/cpu_server.py", "--model", str(folder), "--port", str(port)], cwd=ROOT, env=clean, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        t = time.time()
        say("Loading Patram 1.5. The first time takes several minutes, because the weights are packed to 8 bits.")
        while "READY" not in (text := log.read_text(encoding="utf-8", errors="replace")):
            if p.poll() is not None or time.time() - t > 3600:
                stop("Patram did not start. Its last words:", *(f"  {x[:200]}" for x in text.strip().splitlines()[-8:]), f"All of it: {log}", "No recorded reply was put in its place.")
            time.sleep(2)
        say(f"  {next(x for x in text.splitlines() if 'READY' in x)}")
        return run_app(python, True, a, {"PATRAM_BASE_URL": f"http://127.0.0.1:{port}/v1", "PATRAM_API_KEY": "none", "PATRAM_MODEL_NAME": "patram", "PATRAM_CONCURRENCY": "1", "PATRAM_TIMEOUT": "3600",
                                         "PATRAM_PRECISION": "8bit-cpu", "PATRAM_GPU": f"none, {c['cores']} processor cores", "PATRAM_REVISION": REVISION})
    except KeyboardInterrupt:
        stop("Stopped.")
    finally:
        p.terminate()


def by_card(python: Path, a) -> int:
    c = computer()
    if (no := why_not_gpu(c)) and not a.anyway:
        stop("Patram cannot run on a card of this computer:", *(f"  - {x}" for x in no), "", "Another way: python launch.py live. To try it all the same: add --anyway.")
    say(f"This runs serve/start_vm.sh: it downloads {WEIGHTS_GB} GB of weights and the vLLM image, and starts BharatGen's own launcher in Docker. We wrote this script but have not run it with a card.")
    if not yes("Go on?", a):
        return 1
    if subprocess.run(["bash", str(ROOT / "serve/start_vm.sh")], env={**os.environ, "HF_TOKEN": token(a)}).returncode:
        stop("The server did not start. What it said stands above. No recorded reply was put in its place.")
    a.url = "http://localhost:8000/v1"
    small = max(m for _, m in c["cards"]) < 36 if c["cards"] else True
    os.environ.setdefault("PATRAM_CONCURRENCY", "1" if small else "4")
    return by_url(python, a)


def live(python: Path, a) -> int:
    if a.url:
        return by_url(python, a)
    if a.processor:
        return by_processor(python, a)
    if a.card:
        return by_card(python, a)
    if os.environ.get("PATRAM_BASE_URL"):
        a.url = os.environ["PATRAM_BASE_URL"]
        return by_url(python, a)
    if (Path.home() / ".patram.env").exists():                                        # the app reads it itself; its content is never shown
        say("Using the address and key in your own settings file.")
        return run_app(python, True, a)
    tell_needs(computer())
    if sys.stdin and sys.stdin.isatty():
        n = input("Which one? 1, 2, 3, or Enter to leave: ").strip()
        if n == "1":
            a.url = input("Address, ending in /v1: ").strip()
            return by_url(python, a)
        if n in ("2", "3"):
            return (by_processor if n == "2" else by_card)(python, a)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", default="demo", choices=["demo", "live", "results", "check", "install"])
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--reinstall", action="store_true", help="make the libraries new")
    ap.add_argument("--all", action="store_true", help="with results: every result, not only the main one")
    ap.add_argument("--url", help="with live: address of a Patram server, ending in /v1")
    ap.add_argument("--model", help="with live: the name of the model there")
    ap.add_argument("--processor", action="store_true", help="with live: run Patram on this computer without a graphics card")
    ap.add_argument("--card", action="store_true", help="with live: run Patram on the NVIDIA card of this computer")
    ap.add_argument("--weights", help="with --processor: folder of the weights, when they are here already")
    ap.add_argument("--yes", action="store_true", help="say yes to downloads")
    ap.add_argument("--anyway", action="store_true", help="try although the computer seems too small")
    a = ap.parse_args()

    def ended(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, ended)                                              # asked to stop, at any point: what was started is stopped too
    if a.what == "check":
        return check()
    if not (ROOT / "app/server.py").exists():
        stop("The files of Aushank are not beside launch.py.", "On Windows: right click the ZIP, 'Extract all', and start from the new folder, not from inside the ZIP.")
    if not OLDEST <= sys.version_info[:2] <= NEWEST:
        stop(f"Python {platform.python_version()} is running. Aushank needs {OLDEST[0]}.{OLDEST[1]} to {NEWEST[0]}.{NEWEST[1]}.", "https://www.python.org/downloads/ has 3.13. It can be installed beside the one you have.")
    if sys.maxsize < 2 ** 32:
        stop("This Python has 32 bits. The libraries exist for 64 bits only.", "https://www.python.org/downloads/ : choose the 64-bit installer.")
    python = install(a.reinstall)
    if a.what == "install":
        say("Ready. python launch.py starts the app, also without the internet.")
        return 0
    if a.what == "results":
        return subprocess.run([str(python), "reproduce.py", *([] if a.all else ["eligible"])], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}).returncode
    return live(python, a) if a.what == "live" else run_app(python, False, a)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
