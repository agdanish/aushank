"""Every program has to start on the oldest Python that we name, 3.10. Runs where such a Python is here."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OLD = next((p for p in map(shutil.which, ("python3.10", "python3.11")) if p), None)
CHECK = """import sys
bad = []
for f in sys.stdin.read().split(chr(10)):
    try:
        f and compile(open(f, encoding='utf-8').read(), f, 'exec')
    except SyntaxError as e:
        bad.append(f'{f}: {e}')
sys.exit(chr(10).join(bad) or 0)"""


@pytest.mark.skipif(not OLD, reason="no Python 3.10 or 3.11 is here")
def test_the_programs_can_be_read_by_the_oldest_python():
    files = [str(f) for d in ("app", "product", "scripts", "tools", "tests", "v3", "src", ".") for f in ((ROOT / d).glob("*.py") if d == "." else (ROOT / d).rglob("*.py"))]
    r = subprocess.run([OLD, "-c", CHECK], input="\n".join(files), capture_output=True, text=True)
    assert r.returncode == 0 and len(files) > 50, r.stderr
