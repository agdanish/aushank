import os
import shutil
import sys
from pathlib import Path

import pytest

os.environ["PATRAM_ENV_FILE"] = os.devnull                     # tests never use the keys of the person who runs them

ROOT = Path(__file__).resolve().parents[1]
for p in ("src", "tools", "scripts", ""):
    sys.path.insert(0, str(ROOT / p))

import cv2                                                                         # noqa: E402
import numpy as np                                                                 # noqa: E402
from PIL import Image                                                              # noqa: E402

from aushank.reader import Doc                                                  # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.synth import bills, damage                                         # noqa: E402


@pytest.fixture(scope="session")
def bash():
    """For the shell scripts. On Windows never the `bash` from the PATH: that can be the door to WSL."""
    if os.name != "nt":
        return "bash"
    git = shutil.which("git")
    for p in Path(git).resolve().parents if git else []:
        if (p / "bin/bash.exe").is_file():
            return str(p / "bin/bash.exe")
    pytest.skip("needs Git Bash")


@pytest.fixture(scope="session")
def reg():
    return Registry.load(ROOT / "data/registry/nsq_sample.csv")


@pytest.fixture(scope="session")
def make_doc(reg):
    def make(k, layout="ruled", recipe="clean_scan", n=None, plant=None):
        b = bills.make(f"t{k}", 4000 + k, [r.batch for r in reg.rows], layout, n, set(reg.codes), plant)
        d = damage.apply(bills.draw(b, 2200), recipe, k)
        t = {**b.truth(), "recipe": recipe, "group": layout, "boxes": {n_: list(v) for n_, v in d.boxes.items()}}
        return Doc(b.doc_id, d.image, "test", "bill", t), b, d
    return make


@pytest.fixture(scope="session")
def angled():
    """A picture as a phone held at an angle sees it, and the map from the picture to the photo."""
    def go(img, spread=0.05):
        w, h = img.size
        lift = spread * w
        dst = np.float32([[70, 60 + lift], [w + 30, 60], [w + 90, h + 70], [40, h + 70 + 0.2 * lift]])
        m = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), dst)
        return Image.fromarray(cv2.warpPerspective(np.asarray(img), m, (w + 140, h + 160), borderValue=(120, 95, 80))), m
    return go
