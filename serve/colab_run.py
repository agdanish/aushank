"""Runs inside Colab. Continues where the last session stopped, because replies are recorded one batch at a time."""
import os, subprocess, tarfile
os.makedirs("/content/kit", exist_ok=True)
tarfile.open("/content/kit.tgz").extractall("/content/kit", filter="data")                # every time, so that changed code arrives
try:
    from google.colab import userdata
    os.environ["HF_TOKEN"] = userdata.get("HF_TOKEN")
except Exception as e:
    print("HF_TOKEN not found in Colab secrets:", type(e).__name__)
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
env = {**os.environ, "PATRAM_GPU": gpu, "PATRAM_REVISION": os.environ.get("PATRAM_REVISION", "02bef1fe7f87ee19288aacca852a7314567e3d96")}
args = "--sets bills" if os.path.exists("/content/kit/LOCKS.json") else "--tune-only --sets bills,lists --out results/gate"      # before the freeze no test page may be read
subprocess.run(["python", "evaluate.py", "--live", "--backend", "transformers", *os.environ.get("KIT_ARGS", args).split()], cwd="/content/kit", env=env)
subprocess.run(["tar", "czf", "results/recordings.tgz", "results"], cwd="/content/kit")
