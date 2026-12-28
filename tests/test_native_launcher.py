"""The start programs: the files are the ones named in SHA256SUMS, all ways to start pin the same uv, and the Linux program runs launch.py."""
import hashlib
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "programs"
LINUX = pytest.mark.skipif(not sys.platform.startswith("linux") or platform.machine() != "x86_64", reason="the program for x86-64 Linux")
SOURCE = (ROOT / "launcher/main.go").read_text(encoding="utf-8")
CMD = (ROOT / "Aushank-Windows.cmd").read_bytes().decode("ascii")


def test_the_programs_are_the_ones_that_are_named():
    held = dict(reversed(x.split("  ")) for x in (P / "SHA256SUMS").read_text().splitlines())
    assert held == {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in P.iterdir() if f.name != "SHA256SUMS"} and len(held) == 5


def test_each_is_for_the_system_in_its_name():
    first = {f.name: f.read_bytes()[:4] for f in P.iterdir()}
    assert first["Aushank-Linux"] == first["Aushank-Linux-ARM"] == b"\x7fELF" and first["Aushank-macOS"] == b"\xca\xfe\xba\xbe"
    assert first["Aushank-Windows.exe"][:2] == first["Aushank-Windows-ARM.exe"][:2] == b"MZ"


def test_every_way_to_start_pins_the_same_uv():
    sums = set(re.findall(r"\b[0-9a-f]{64}\b", SOURCE))
    assert len(sums) == 6 and set(re.findall(r"\b[0-9a-f]{64}\b", CMD)) <= sums
    assert 'uvVersion = "0.14.0"' in SOURCE and 'set "UV=0.14.0"' in CMD and "UV=0.14.0" in (ROOT / "aushank.sh").read_text(encoding="utf-8")


def test_the_windows_script_checks_before_it_unpacks():
    assert CMD.index("certutil -hashfile") < CMD.index("tar.exe -xf") < CMD.index("uv.exe\" --quiet python install") and "runas" not in CMD.lower()


def program(folder: Path) -> Path:
    shutil.copy(P / "Aushank-Linux", folder / "Aushank-Linux")
    (folder / "Aushank-Linux").chmod(stat.S_IRWXU)
    return folder / "Aushank-Linux"


@LINUX
def test_it_passes_the_words_on_and_gives_the_exit_code_back(tmp_path):
    (tmp_path / "launch.py").write_text("import sys, os\nprint(sys.argv[1:], os.getcwd())\nsys.exit(7)")
    r = subprocess.run([program(tmp_path), "live", "two words"], capture_output=True, text=True, cwd="/", timeout=60)
    assert r.returncode == 7 and r.stdout.strip() == f"['live', 'two words'] {tmp_path}"


@LINUX
def test_without_the_files_of_aushank_it_says_so(tmp_path):
    (tmp_path / "a/b").mkdir(parents=True)
    r = subprocess.run([program(tmp_path / "a/b")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "Extract the whole ZIP" in r.stderr


@LINUX
@pytest.mark.parametrize("answer, said", [("printf other", "not the one we expect"), ("exit 6", "Is this computer online?")])
def test_a_wrong_file_is_not_run_and_no_network_is_said(tmp_path, answer, said):
    """No Python in the path, and a curl that brings something else, or nothing."""
    (tmp_path / "launch.py").write_text("print('must not run')")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/curl").write_text(f"#!/bin/sh\n{answer}\n")
    (tmp_path / "bin/curl").chmod(0o755)
    r = subprocess.run([program(tmp_path)], capture_output=True, text=True, timeout=60, env={"PATH": str(tmp_path / "bin"), "HOME": str(tmp_path)})
    assert r.returncode == 1 and said in r.stderr and "must not run" not in r.stdout and not list((tmp_path / ".aushank").iterdir())


@pytest.mark.skipif(not shutil.which("go") or "AUSHANK_BUILD" not in os.environ, reason="only where the same Go is at hand: AUSHANK_BUILD=1")
def test_the_source_gives_these_bytes():
    assert subprocess.run([sys.executable, ROOT / "launcher/build.py", "--check"]).returncode == 0
