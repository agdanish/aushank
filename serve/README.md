# Running Patram

The code only needs an address, so nothing else changes between the ways. The short version with times: [docs/REPRODUCE.md](../docs/REPRODUCE.md), part 2.

| Way | Needs | Command | Did we run it with the real weights? |
|---|---|---|---|
| A. A Patram API that you have been given, such as BharatGen's for hackathon teams | an address and a key | the three lines below, then `python scripts/day0_probe.py` | no |
| B. Your own GPU with Docker, the authors' launcher | 40 GB of GPU memory, or 24 GB for one request at a time | `bash serve/start_vm.sh`, then `source ~/patram.server.env` | not this script. The figures on the A30 come from `serve/start_template.sh`, inside a rented container |
| C. A processor, 8-bit weights | 16 GB of memory, 26 GB of disk, AMX or AVX-512 | below | yes, the main test was read this way |
| D. Transformers on a GPU with 20 GB, no Docker | `pip install torch==2.10.0 torchvision transformers==4.57.6 accelerate einops bitsandbytes` | `python evaluate.py --live --backend transformers --sets synthetic --out results/mine` | no |
| E. The app in a Colab notebook, 4 bits | a free T4 card | open `serve/colab.ipynb` in Colab | no |

You need a Hugging Face account that has accepted the conditions of the [model page](https://huggingface.co/bharatgenai/Patram1.5-7B), and a read token. Access is immediate. We do not redistribute the weights.

## A. An address and a key

In `~/.patram.env`, or as variables of the shell:

```
PATRAM_BASE_URL=https://.../v1
PATRAM_API_KEY=...
PATRAM_MODEL_NAME=patram1.5-7B
```

- The file stays in your home folder. Address and key never reach a recording, a log or an error text.
- The code sends at most 90 requests a minute (`PATRAM_RPM`) and waits when the server says so.
- Nobody outside can check which weights answer there. Recordings from it are named `api:...@weights-not-checkable`.

## C. A processor

```bash
bash serve/get_weights.sh ~/models/Patram1.5-7B                    # 15.5 GB, checked against the published sha256
python3 -m venv ~/.venv-cpu && ~/.venv-cpu/bin/pip install -q torch torchvision transformers==4.57.6 accelerate einops pillow
env -u HF_TOKEN ~/.venv-cpu/bin/python serve/cpu_server.py --model ~/models/Patram1.5-7B --port 8011 --log cpu_requests.jsonl
```

The first start packs the weights to 8 bits in `~/models/Patram1.5-7B/cpu8` (minutes). Wait for the line that begins with `READY`. Then, in another window:

```bash
export PATRAM_BASE_URL=http://localhost:8011/v1 PATRAM_CONCURRENCY=1 PATRAM_TIMEOUT=3600 PATRAM_PRECISION=8bit-cpu PATRAM_GPU="none, 4 processor cores" PATRAM_REVISION=02bef1fe7f87ee19288aacca852a7314567e3d96
```

READY should end in `AMX`. If it says `no AMX`, gcc or the processor's matrix unit is missing: the replies are the same, but slower. `--guess 0` switches the guessing of tokens off, `PATRAM_AMX=0` the matrix unit.

The large matrices of the language model have 8 bits for each weight, everything else stays bf16. So these are not exactly the published weights, and every recording says `8bit-cpu`. One request at a time.

## The app on a phone

The app listens on this computer only, unless it is told otherwise. With the server on a GPU machine, in two terminals:

```bash
ssh -N -L 8000:localhost:8000 <GPU machine>      # brings Patram to this computer
python app/server.py --host 0.0.0.0              # the phone, in the same Wi-Fi, opens http://<address of this computer>:8080
```

Only in a Wi-Fi you trust: whoever is in it can open the page too.

## Where you rent a container and not a machine (RunPod, Hugging Face Jobs)

The launcher needs Docker, so it cannot run there. Start the public image and do its three steps by hand. The file names are those of the official repository (checked on 25 December 2026); the command
follows the one that another entrant published and used (github.com/GowthamRam2000/pakka, `scripts/serve_patram.sh`, Apache 2.0). We have not run it.

```bash
# Hugging Face Jobs: only with credit on the account. Their billing page says that cards issued in India are not supported yet. An A100 with 80 GB costs USD 2.50 an hour, almost three times the 40 GB card at JarvisLabs
hf jobs run --detach --name patram15 --flavor a100-large --timeout 2h --expose 8000 --secrets HF_TOKEN vllm/vllm-openai:v0.30.0 bash -c '
  set -e; S=/usr/local/lib/python3.12/dist-packages/vllm
  hf download bharatgenai/Patram1.5-7B --revision 02bef1fe7f87ee19288aacca852a7314567e3d96 --local-dir /tmp/model
  cp /tmp/model/vllm_patch/patram15_vllm0.30.0_patched.py $S/model_executor/models/patram15.py
  python3 /tmp/model/vllm_patch/register_arch.py
  exec vllm serve /tmp/model --served-model-name patram --port 8000 --dtype bfloat16 --max-model-len 32768 --gpu-memory-utilization 0.90 --max-num-batched-tokens 8192 \
    --limit-mm-per-prompt "{\"image\": 5, \"video\": 0}" --chat-template /tmp/model/vllm_patch/chat_template_trained.jinja --trust-remote-code'
export PATRAM_BASE_URL=https://<job id>--8000.hf.jobs/v1 PATRAM_API_KEY=$HF_TOKEN PATRAM_MODEL_NAME=patram      # the address is private: every request needs the token
export PATRAM_REVISION=02bef1fe7f87ee19288aacca852a7314567e3d96 PATRAM_GPU="A100 80 GB"                         # says that this is our own server with known weights
hf jobs cancel <job id>                                                                  # stops the billing; the timeout is the spending cap
```

Settings read from the environment: `PATRAM_BASE_URL`, `PATRAM_API_KEY`, `PATRAM_MODEL_NAME` (these three also from `~/.patram.env`), `PATRAM_REVISION` (set it only for a server of your own), `PATRAM_PRECISION` (`bf16`, `8bit`, `4bit`), `PATRAM_GPU`,
`PATRAM_SERVER_ID`, `PATRAM_CONCURRENCY` (default 12; for a foreign API it starts at 8 and goes up to 24 as long as the server does not ask for less; a 40 GB card holds roughly 10 to 13 page requests at once), `PATRAM_RPM`, `PATRAM_CREDITS_MAX`.

Facts that matter:

- The served name is `patram`. The context is 32,768 tokens. A full page costs about 2,900 image tokens by our count.
- vLLM's default batch budget (2,048 tokens) is smaller than one Patram picture. If you start vLLM yourself, set `--max-num-batched-tokens 8192`.
- A 24 GB card holds the weights but leaves about 2 GB for the requests themselves. Take 40 GB or more, or keep `PATRAM_CONCURRENCY` low: on the A30 we used 4.
- Do not use the latest vLLM. The launcher pins its own image. `start_vm.sh` writes that image's digest to `~/frozen`.
- Greedy decoding in vLLM is not identical across batch sizes or restarts. That is why every reply is recorded.
- Run the client on the GPU machine. From elsewhere the uploads would dominate the timing.
