#!/usr/bin/env python3
"""Start Aushank with launch.py, ask it for every sample bill, stop it. For any system: python tests/launch_smoke.py
Exit 0: the app came up and answered each invented bill from its recorded replies."""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    win = os.name == "nt"
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".out") as out:
        p = subprocess.Popen([sys.executable, str(ROOT / "launch.py"), "--no-browser"], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"},
                             **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if win else {"start_new_session": True}))
    try:
        t, url = time.time(), None
        while not url and time.time() - t < 900 and p.poll() is None:
            time.sleep(0.5)
            url = (m := re.search(r"running:\s+(http://\S+)", Path(out.name).read_text(encoding="utf-8", errors="replace"))) and m[1]
        if not url:
            print(Path(out.name).read_text(encoding="utf-8", errors="replace"))
            return 1
        print(f"up after {time.time() - t:.0f} s at {url}")
        for s in json.loads((ROOT / "app/samples/samples.json").read_text(encoding="utf-8")):
            with opener.open(urllib.request.Request(f"{url}/api/sample/{s['id']}", data=b"", method="POST"), timeout=120) as r:
                pg = json.load(r)["pages"][0]
            count = {k: sum(x["status"] == k for x in pg["lines"]) for k in ("stop", "check", "no_match")}
            print(f"{s['title']:28s} {len(pg['lines']):3d} lines  STOP SALE {count['stop']}  CHECK BY EYE {count['check']}  NO MATCH {count['no_match']}  page: {pg['status']}")
            assert pg["replayed"] is True and pg["lines"]
        return 0
    finally:
        if win:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGTERM)
        p.wait(30)


if __name__ == "__main__":
    sys.exit(main())
