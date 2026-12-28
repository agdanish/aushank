# The start programs in `programs/`

They do one thing: find a Python 3.10 to 3.14 and run `launch.py` with your words (`live`, `results`, `check`, `install`). Without a Python they fetch [uv](https://github.com/astral-sh/uv) 0.14.0 (Apache-2.0 or MIT), compare its SHA-256, and let it put Python 3.12 into the folder `.aushank`. No administrator, nothing outside that folder, nothing is sent. On Linux and macOS `curl` or `wget` fetches the file.

`python launcher/build.py` builds them, `--check` compares. Same bytes with Go 1.27.5; sums in `programs/SHA256SUMS`. Only the standard library of Go is used.

**Run:** `Aushank-Linux` on Ubuntu 24.04, x86-64: with Python the check of the computer, without Python up to the open app. `Aushank-Windows.exe` and `Aushank-Windows.cmd` under Wine 9 only, without Python: Python was fetched and `launch.py` answered. The app itself could not start there, because Wine 9 lacks a function that NumPy needs. For the `.cmd`, three small programs of Windows 10 (`curl`, `tar`, `certutil`) were stand-ins of ours. On one real Windows 11 computer Smart App Control blocked `Aushank-Windows.cmd`; there `py launch.py` started the app. **The programs in this folder were never run on real Windows, on a Mac or on ARM.**

They are not signed, so the system warns once. Windows: "More info", then "Run anyway"; Smart App Control of Windows 11 has no such button, then use `py launch.py`. macOS: open it once and close the message, then System Settings, Privacy & Security, "Open Anyway"; or in a terminal in this folder `xattr -d com.apple.quarantine programs/Aushank-macOS` and `./programs/Aushank-macOS`. The scripts `Aushank-Windows.cmd`, `Aushank-macOS.command` and `aushank.sh` do the same and can be read first.
