# Aushank: quickstart

Photograph a medicine purchase bill. See which lines could be a batch that failed a government quality test.

## You need

- **Internet once,** for the first start: about 200 MB of libraries. They take about 850 MB inside the Aushank folder.
- **Python 3.10 to 3.14, 64 bit,** if you have it. If not, the start file says so and fetches Python 3.12 (about 50 MB) into the Aushank folder. The program that brings it is pinned and compared with a fingerprint. No administrator is needed, and nothing else on the computer is changed.

No GPU, no key, no account and no model are needed for the recorded mode.

## Start

First unzip the file. On Windows: right click, "Extract all".

| System | With the mouse | One line in a terminal, in the folder that holds `Aushank-Source.zip` |
|---|---|---|
| Windows | double click `Aushank-Windows.cmd` | PowerShell, with Python on the computer: `Expand-Archive Aushank-Source.zip .; cd aushank; py launch.py` |
| macOS | double click `Aushank-macOS.command` | `unzip -q Aushank-Source.zip && sh aushank/aushank.sh` |
| Linux | `aushank.sh`, "Run as a program" | `unzip -q Aushank-Source.zip && sh aushank/aushank.sh` |
| A sandbox without a browser | | `unzip -q Aushank-Source.zip && sh aushank/aushank.sh --no-browser` |

With Python on the computer `python3 launch.py` in the folder does the same on every system.

The folder `programs` holds the same start as a native program: `Aushank-Windows.exe`, `Aushank-Windows-ARM.exe`, `Aushank-macOS`, `Aushank-Linux`, `Aushank-Linux-ARM`. They need the files of the package around them. You do not need these programs.

### If the system warns

The files are not signed, because we have no paid certificate.

- **Windows, "Windows protected your PC":** press "More info", then "Run anyway".
- **Windows 11, "Smart App Control blocked a file that may be unsafe":** there is no button to go on. Press "Okay". Leave Smart App Control on: it is not needed to switch it off. Do this instead:
  1. In the folder `aushank` click into the empty part of the address bar, type `cmd`, press Enter.
  2. Type `py launch.py`, press Enter. If `py` is not known: `python launch.py`.
  3. No Python: install Python 3.13, 64 bit, from [python.org](https://www.python.org/downloads/), then the same again.
- **macOS, "cannot be opened" or "Apple could not verify":** press "Done". Open System Settings, Privacy & Security, scroll down, press "Open Anyway". Quicker: open Terminal, type `sh` and a space, drag `aushank.sh` into the window, press Enter.

The first start installs the libraries, then opens the app in your browser. Later starts take a second and need no internet. If port 8080 is taken, the launcher takes the next free one and prints the address. No browser on that machine: add `--no-browser`. Stop with Ctrl+C. To remove everything, delete the folder.

## What you see: recorded mode

Seven invented bills. The app answers them from replies that the real Patram 1.5 gave earlier. The reading is recorded. The check against the list, the questions to you and the safety rules run now.

| Sample | Lines | What it shows |
|---|---|---|
| Carbon copy | 7 | one STOP SALE |
| Phone photo, stamped | 6 | one CHECK BY EYE |
| Long bill, 22 lines | 22 | no match on any line |
| Faded dot-matrix print | 9 | one STOP SALE |
| Hospital issue voucher | 11 | no match on any line |
| Cash memo without batch numbers | 5 | every line CHECK BY EYE |
| Folded, one line hidden | 7 | no match on the lines read, and the page asks you to count them |

**Then open the Evidence Lab,** the list with check marks in the bar on the left (on a phone: "Lab" at the bottom). It shows bills on which one reader failed, on which both failed, what a new list does to a stored bill, and a cost calculator.

"NO MATCH" means: not found in the lists held. It never means that a medicine is safe. Your own photo cannot be read in this mode, and the app says so.

## Compute the main result again

```bash
python3 launch.py results          # the main table, from recorded replies. About 90 seconds on 4 processors
python3 launch.py results --all    # every result, value by value. About 6 minutes on 4 processors
```

On Windows: `py launch.py results`. This shows that the counting is right. It does not show that the model gives these replies; only a live run does.

## Live mode: your own photo or PDF

Patram 1.5 is not inside this package. `python3 launch.py live` shows the three ways, what each needs, and what stands against it on your computer. `python3 launch.py check` shows the same without starting anything.

| Way | Command | Needs |
|---|---|---|
| A server that you may use | `python3 launch.py live --url https://ADDRESS/v1` | the address and key. Your bill is sent to that server |
| This computer, processor only | `python3 launch.py live --processor` | 64-bit Linux, AMX or AVX-512, 16 GB of memory, 26 GB of disk, 15.5 GB to download, a Hugging Face account that accepted the [model's conditions](https://huggingface.co/bharatgenai/Patram1.5-7B). A median of about 2 minutes a bill on 4 cores |
| This computer, NVIDIA card | `python3 launch.py live --card` | Linux, Docker, 24 GB on the card, 40 GB of disk, the same account |

In live mode every photo is read now. If the server fails, the app says that nothing was checked. It never shows a recorded reply instead.

## What we tried, and what we did not

Tried on 28 December 2026, on Ubuntu 24.04, x86-64, 4 processors, 16 GB, if the row names no other system:

| Tried | Result |
|---|---|
| First start from an empty folder, Python 3.10, 3.11, 3.12, 3.13, 3.14 | app up in 9 to 20 seconds, all seven samples answered |
| `sh aushank.sh` with no Python on the path, and in a bare Ubuntu 24.04 container whose Python cannot make an environment | fetches Python 3.12, installs, app up, a sample answered |
| The fetched file has another fingerprint; no internet and no Python | deleted and not run; says why and stops |
| `programs/Aushank-Linux`, with Python and without any | started from the ZIP: with Python the check of the computer answers; without, Python 3.12 is fetched and the app comes up. Ctrl+C stops both |
| One Windows 11 computer (10.0.26300) with Smart App Control on and Python installed, started by a member of the team | double click on `Aushank-Windows.cmd` was blocked. `py launch.py` installed the libraries in 99 seconds and the app came up. The samples, the results and live mode were not checked there one by one |
| GitHub's own machines on 28 December 2026, [run `launch`](https://github.com/agdanish/aushank/actions/workflows/launch.yml): Windows, macOS on Apple silicon, Linux on x86-64 and ARM, with Python 3.13 | the app comes up from the start program (on Windows after 31 seconds) and all seven samples answer as they do on our machine. Automated, in a terminal: nobody double clicked, and no browser was opened |
| The same machines, with macOS on Apple silicon and Intel, and no Python on the path | `aushank.sh` fetches Python 3.12 and installs; the check of the computer answers |
| `Aushank-Windows.exe` and `Aushank-Windows.cmd` under Wine 9, which is not Windows | Python is fetched and the check of the computer answers. The app does not start there, because Wine lacks a function that NumPy needs. For the `.cmd`, three programs of Windows 10 were stand-ins |
| Second start | under 1 second, nothing installed |
| No network after the first start | app and samples work |
| No network at the first start | stops and says why |
| Port 8080 taken, two copies at once | each takes a free port |
| Killed while installing, then started again | finishes the installation |
| A library deleted afterwards | noticed and installed again |
| Live mode against a stand-in server that answers, fails and disappears | reads, then says that nothing was checked. The stand-in is not Patram |

The ZIP itself was also extracted into a new folder whose name has spaces and a letter outside English. From there: the start, all seven samples, no network, a taken port, the stand-in server, every result computed again (all values the same, about 6 minutes), and the whole test suite (no failure).

**Not tried:**

- **A double click on macOS, Windows 10, and a Windows without Python.** On Windows the double click has not started the app yet, neither the script nor the native program: the one computer that we had blocks the script. The macOS starts were automated, in a terminal; a member of the team reports a start on a Mac, and we hold no record of it. If a start fails, the message says what to do, and the three commands in the README work without the launcher.
- **`--processor` and `--card` through this launcher.** The processor server itself made the recorded readings of the main test. The launcher's steps that download and start it were not run from start to end. The card script was never run with a card.
- **Linux with musl (Alpine).** It cannot run Aushank: one library has no ready-made package for it, and the start file says so.
- **The `Dockerfile`.** Building it needs a Debian server that our machine could not reach.

## If something goes wrong

| It says | Do |
|---|---|
| the libraries could not be installed | read the last lines it prints. Start again: what is there is kept |
| this folder cannot be written to | copy the folder to your Documents |
| this Python cannot make an environment | start with `sh aushank.sh`, which fetches one that can |
| the app did not start | `python3 launch.py --reinstall` |

More: [README](README.md), [how to reproduce](docs/REPRODUCE.md), [limitations](docs/LIMITATIONS.md).
