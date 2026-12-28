"""The parts of launch.py that need no installation. The whole of it, from an empty folder to a running app, was tried by hand: QUICKSTART.md says on what."""
import importlib.util
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("launch", ROOT / "launch.py")
launch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launch)


def test_a_port_that_is_taken_is_passed_over():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        taken = s.getsockname()[1]
        assert launch.port_from(taken) not in (taken, 0)


@pytest.mark.parametrize("name", ["requirements.txt", "requirements-mac-arm64.txt", "requirements-mac-intel.txt"])
def test_every_list_of_libraries_names_exact_versions(name):
    lines = [x for x in (ROOT / "launch" / name).read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    assert lines and all(re.match(r"[A-Za-z0-9._-]+==[\w.+!]+", x) for x in lines)
    wanted = {re.split(r"[<>=!~;\[ ]", x)[0].lower() for x in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if x[:1].isalpha()}
    assert wanted <= {x.split("==")[0].lower() for x in lines}


@pytest.mark.parametrize("name", ["Aushank-macOS.command", "aushank.sh"])
def test_the_scripts_for_unix_can_be_run(name):
    f = ROOT / name
    assert f.read_bytes().startswith(b"#!") and b"\r" not in f.read_bytes()
    if sys.platform != "win32":
        assert f.stat().st_mode & 0o100 and subprocess.run(["sh", "-n", str(f)]).returncode == 0


def test_the_script_for_windows_has_the_line_ends_of_windows():
    b = (ROOT / "Aushank-Windows.cmd").read_bytes()
    assert b.count(b"\r\n") == b.count(b"\n") > 0


def test_an_address_that_is_none_is_refused_in_words():
    r = subprocess.run([sys.executable, str(ROOT / "launch.py"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "launch.py live" in r.stdout
    with pytest.raises(SystemExit):
        launch.by_url(Path(sys.executable), type("A", (), {"url": "not an address", "model": None})())


# ---- no Python on the computer: aushank.sh fetches one. Here the system and the download are played, nothing is fetched
PINNED = dict(re.findall(r"file=(uv-[\w.-]+) +sum=([0-9a-f]{64})", (ROOT / "aushank.sh").read_text(encoding="utf-8")))


def bare(tmp_path: Path, system: str, machine: str, chip: str, curl: str) -> tuple[str, int, Path]:
    """aushank.sh in a folder with a difficult name, on a computer without Python, whose download does what ``curl`` says."""
    tools, folder = tmp_path / "tools", tmp_path / "Meine Käufe 2"
    tools.mkdir()
    folder.mkdir()
    for t in ("sh", "dirname", "mkdir", "rm", "tar", "gzip", "cut", "sha256sum"):
        if not (at := shutil.which(t, path="/usr/bin:/bin")):
            pytest.skip(f"{t} is not here")
        (tools / t).symlink_to(at)
    for name, text in {"uname": f'[ "$1" = -m ] && echo {machine} || echo {system}', "sysctl": f"echo {chip}", "curl": f'for u in "$@"; do :; done; echo "asked $u"\nwhile [ "$1" != -o ]; do shift; done; {curl}'}.items():
        (tools / name).write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
        (tools / name).chmod(0o755)
    for f in ("aushank.sh", "launch.py"):
        shutil.copyfile(ROOT / f, folder / f)                                         # without the permission to run
    r = subprocess.run(["sh", str(folder / "aushank.sh")], capture_output=True, text=True, cwd=tmp_path, env={"PATH": str(tools)}, timeout=60)
    return r.stdout, r.returncode, folder / ".aushank"


@pytest.mark.skipif(sys.platform != "linux", reason="plays a system on Linux")
@pytest.mark.parametrize("system, machine, chip, file", [("Darwin", "arm64", 1, "uv-aarch64-apple-darwin"), ("Darwin", "x86_64", 0, "uv-x86_64-apple-darwin"), ("Darwin", "x86_64", 1, "uv-aarch64-apple-darwin"),
                                                         ("Linux", "x86_64", 0, "uv-x86_64-unknown-linux-gnu"), ("Linux", "aarch64", 0, "uv-aarch64-unknown-linux-gnu")])
def test_the_right_file_is_asked_for_and_a_wrong_one_is_never_run(tmp_path, system, machine, chip, file):
    said, code, base = bare(tmp_path, system, machine, chip, 'echo other > "$2"')
    assert f"/{file}.tar.gz" in said and f"wanted {PINNED[file]}" in said and "deleted and not run" in said
    assert code == 1 and not any(base.iterdir())


@pytest.mark.skipif(sys.platform != "linux", reason="plays a system on Linux")
def test_without_internet_and_without_python_it_says_so_and_stops(tmp_path):
    said, code, base = bare(tmp_path, "Linux", "x86_64", 0, "exit 6")
    assert code == 1 and "The download did not work" in said and "Is the internet there?" in said and not any(base.iterdir())


@pytest.mark.skipif(sys.platform != "linux", reason="plays a system on Linux")
def test_a_system_without_a_ready_made_python_is_told_so(tmp_path):
    said, code, _ = bare(tmp_path, "Linux", "riscv64", 0, "exit 6")
    assert code == 1 and "no ready-made one for this system (Linux, riscv64)" in said and "asked" not in said
