#!/usr/bin/env bash
# Run ON the GPU machine. Downloads the pinned Patram revision, starts the authors' own vLLM launcher, waits, and freezes the container facts.
#   HF_TOKEN must be in ~/.patram.env (chmod 600). Never print that file.
#   usage: bash serve/start_vm.sh            then: source ~/patram.server.env
set -euo pipefail
REV=${PATRAM_REVISION:-02bef1fe7f87ee19288aacca852a7314567e3d96}     # seen on 26 Nov 2026; check for a newer one on day 0, then never change it
DIR=${PATRAM_DIR:-$HOME/Patram1.5-7B}
PORT=${PATRAM_PORT:-8000}
export USER=${USER:-$(whoami)}                                         # the launcher names its container after it
set -a; [ -f ~/.patram.env ] && . ~/.patram.env; set +a               # the download reads the token from the environment, never from a command line
: "${HF_TOKEN:?put HF_TOKEN=... in ~/.patram.env}"
KIT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); [ -f "$KIT/requirements.txt" ] || KIT=$PWD
if [ ! -x ~/venv/bin/pip ]; then                                      # own environment: Ubuntu 24 refuses pip outside one, and some images lack the module
  python3 -m venv ~/venv 2>/dev/null || { sudo apt-get update -qq; sudo apt-get install -y -qq python3-venv; rm -rf ~/venv; python3 -m venv ~/venv; }
fi
~/venv/bin/pip install -q -U huggingface_hub
if [ -f "$KIT/requirements.txt" ]; then ~/venv/bin/pip install -q -r "$KIT/requirements.txt"; else echo "kit not found next to this script: install requirements.txt by hand"; fi
command -v docker >/dev/null || { curl -fsSL https://get.docker.com | sudo sh; sudo usermod -aG docker "$USER"; echo "Docker installed: log in again, then rerun"; exit 3; }
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi >/dev/null 2>&1 || echo "warning: docker cannot see the GPU yet; the launcher may still handle it"
# While 15.5 GB of weights come in, two things that would be waited for later: plain OCR of the tuning pages, and the image that the launcher names.
if [ -f "$KIT/evaluate.py" ]; then ( cd "$KIT" && nohup ~/venv/bin/python evaluate.py --prepare --sets bills,lists,synthetic > ~/prepare.log 2>&1 & ) || true; fi
if [ ! -f "$DIR/.complete-$REV" ] && ~/venv/bin/hf download bharatgenai/Patram1.5-7B --revision "$REV" --local-dir "$DIR" --include "vllm_patch/*" >/dev/null 2>&1; then
  IMG=$(grep -ohE 'vllm/vllm-openai:v?[0-9][A-Za-z0-9._-]*' "$DIR"/vllm_patch/*.sh 2>/dev/null | head -1 || true)
  [ -z "$IMG" ] || ( nohup docker pull -q "$IMG" > ~/pull.log 2>&1 & ) || true
fi
if [ ! -f "$DIR/.complete-$REV" ]; then ~/venv/bin/hf download bharatgenai/Patram1.5-7B --revision "$REV" --local-dir "$DIR"; touch "$DIR/.complete-$REV"; fi      # a failed download must stop here
grep -o '"max_crops"[^,]*' "$DIR/preprocessor_config.json" || true
up() { curl -fsS --max-time 5 "localhost:$PORT/v1/models" >/dev/null 2>&1; }
wait_up() { for _ in $(seq 60); do up && return 0; sleep "${PATRAM_WAIT:-10}"; [ -n "$(docker ps -q --filter "name=$1")" ] || return 1; done; return 1; }      # 10 minutes, or until the container named $1 has died
launcher() { docker rm -f patram15-direct >/dev/null 2>&1 || true; bash "$DIR/vllm_patch/launch_vllm.sh" 0 "$PORT" "$DIR" || HOST_NET=1 bash "$DIR/vllm_patch/launch_vllm.sh" 0 "$PORT" "$DIR"; }
direct() {     # the launcher's work by hand, in the public vLLM image that the patch file names. Another entrant published these steps and ran them
               # (github.com/GowthamRam2000/pakka, scripts/serve_patram.sh). vLLM's default batch budget is smaller than one Patram picture, hence 8192.
  V=$(ls "$DIR/vllm_patch" | sed -n 's/^patram15_vllm\([0-9.]*\)_patched\.py$/\1/p' | head -1); V=${V:-0.30.0}
  docker rm -f "patram15-vllm-gpu0-$USER" patram15-direct >/dev/null 2>&1 || true
  docker run -d --name patram15-direct --gpus all --ipc=host --network host -v "$(realpath "$DIR"):/model:ro" --entrypoint bash "vllm/vllm-openai:v$V" -c '
    set -e
    S=$(python3 -c "import importlib.util as u; print(list(u.find_spec(\"vllm\").submodule_search_locations)[0])")
    cp "/model/vllm_patch/patram15_vllm'"$V"'_patched.py" "$S/model_executor/models/patram15.py"
    python3 /model/vllm_patch/register_arch.py
    exec vllm serve /model --served-model-name patram --host 127.0.0.1 --port '"$PORT"' --dtype bfloat16 --max-model-len 32768 --gpu-memory-utilization 0.90 --max-num-batched-tokens 8192 \
      --limit-mm-per-prompt "{\"image\": 5, \"video\": 0}" --chat-template /model/vllm_patch/chat_template_trained.jinja --trust-remote-code'
}
if ! up; then
  { launcher && wait_up patram15-vllm; } || {
    echo "The authors' launcher did not bring the server up. Its last lines:"; docker logs --tail 40 "patram15-vllm-gpu0-$USER" 2>&1 || true
    echo "Trying the same steps without the launcher."
    { direct && wait_up patram15-direct; } || { echo "NOT READY"; docker logs --tail 60 patram15-direct 2>&1 || true; exit 4; }
  }
fi
C=$(docker ps --format '{{.Names}}' | grep patram | head -1 || true); [ -n "$C" ] || { echo "the server answers, but no container is called patram: fill ~/patram.server.env by hand"; exit 5; }
mkdir -p ~/frozen
docker inspect "$C" --format '{{.Config.Image}} {{json .Config.Entrypoint}} {{json .Config.Cmd}}' > ~/frozen/container.txt      # never save the full inspect: it can hold the token
docker image inspect "$(docker inspect -f '{{.Config.Image}}' "$C")" --format '{{json .RepoDigests}}' > ~/frozen/image_digest.txt
docker exec "$C" python3 -m pip freeze > ~/frozen/pip_freeze.txt || true
cat > ~/patram.server.env <<E
export PATRAM_BASE_URL=http://localhost:$PORT/v1
export PATRAM_REVISION=$REV
export PATRAM_PRECISION=bf16
export PATRAM_GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
export PATRAM_SERVER_ID=$(docker inspect -f '{{.State.StartedAt}}' "$C" | cut -c1-19)
E
echo "READY. Next: cd $KIT && . ~/venv/bin/activate && . ~/patram.server.env && python scripts/day0_probe.py --model-dir $DIR && python evaluate.py --live --tune-only --sets bills --out results/gate && python scripts/gate.py"
