#!/usr/bin/env bash
# Patram's own vLLM route inside a rented container, without Docker (serve/start_vm.sh needs Docker).
#   bash serve/start_template.sh        again after a stop: what is there is not fetched again
# It asks for the Hugging Face token, hides what is typed, and keeps it nowhere. Run on an NVIDIA A30 on 26 December 2026.
set -euo pipefail
REV=02bef1fe7f87ee19288aacca852a7314567e3d96
W=${PATRAM_HOME:-$HOME/patram}; DIR=$W/Patram1.5-7B; PORT=${PATRAM_PORT:-8000}
mkdir -p "$W"; cd "$W"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
free=$(df -Pm "$W" | awk 'NR==2{print $4}'); [ "$free" -gt 45000 ] || { echo "only $free MB free, 45,000 are needed: choose 100 GB of storage"; exit 2; }
command -v uv >/dev/null || python3 -m pip install -q uv 2>/dev/null || python3 -m pip install -q --break-system-packages uv
[ -x venv/bin/python ] || uv venv -q --seed --python 3.12 venv
export VIRTUAL_ENV=$W/venv
[ -x venv/bin/hf ] || uv pip install -q huggingface_hub
# The programs and the weights come at the same time: every minute here is paid for. The version is the one of the patch in the weights, checked below.
have() { venv/bin/python -c "import importlib.metadata as m,sys; sys.exit(m.version('vllm').split('+')[0]!='$1')" 2>/dev/null; }
install=
# The ordinary build is for CUDA 13, which needs driver 580 or newer. For older ones vLLM publishes a build for CUDA 12.9 (docs.vllm.ai, installation, GPU).
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1 | cut -d. -f1); echo "driver $DRIVER"
get() {
  if [ "$DRIVER" -ge 580 ]; then uv pip install -q "vllm==$1"
  else uv pip install -q "vllm==$1" --extra-index-url "https://wheels.vllm.ai/$1/cu129" --extra-index-url https://download.pytorch.org/whl/cu129 --index-strategy unsafe-best-match; fi
}
if ! have "${VLLM_VERSION:-0.30.0}"; then get "${VLLM_VERSION:-0.30.0}" > install.log 2>&1 & install=$!; fi
if [ ! -f "$DIR/.complete-$REV" ]; then
  if [ -z "${HF_TOKEN:-}" ]; then read -rsp "Hugging Face read token (stays hidden), then Enter: " HF_TOKEN; echo; fi
  export HF_TOKEN
  code=$(printf 'header = "Authorization: Bearer %s"\n' "$HF_TOKEN" | curl -s -L -K - -o /dev/null -w '%{http_code}' "https://huggingface.co/bharatgenai/Patram1.5-7B/resolve/$REV/config.json")
  [ "$code" = 200 ] || { echo "Hugging Face answers $code. 401: wrong token. 403: this account has not accepted the conditions of the model"; exit 3; }
  venv/bin/hf download bharatgenai/Patram1.5-7B --revision "$REV" --local-dir "$DIR"
  touch "$DIR/.complete-$REV"
fi
unset HF_TOKEN
V=$(ls "$DIR/vllm_patch" | sed -n 's/^patram15_vllm\([0-9.]*\)_patched\.py$/\1/p' | head -1); V=${V:-0.30.0}
[ -z "$install" ] || wait "$install" || { tail -5 install.log; echo "vLLM could not be installed"; exit 5; }
have "$V" || get "$V"
venv/bin/python -c 'import sys,torch; ok=torch.cuda.is_available(); print("torch", torch.__version__, "sees the card" if ok else "DOES NOT SEE THE CARD: its driver is too old for this CUDA"); sys.exit(not ok)' || exit 6
S=$(venv/bin/python -c 'import importlib.util as u; print(list(u.find_spec("vllm").submodule_search_locations)[0])')
cp "$DIR/vllm_patch/patram15_vllm${V}_patched.py" "$S/model_executor/models/patram15.py"
VLLM_SITE=$S venv/bin/python "$DIR/vllm_patch/register_arch.py"                      # without it the script looks where the Docker image has vLLM, and stops
[ -s key ] || (umask 077; venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))' > key)
uv pip freeze > pip_freeze.txt
# Every token of a question being answered holds half a MiB, because this decoder shares no keys. On 24 GB that is about three long questions at a time, so nothing may be wasted there.
MIB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
# 26 December, A30: with 0.95 and 6,144 places in one step two large pictures were taken in together, 276 MiB were missing, and the server ended. With 4,096 only one large picture fits into a step.
# A scanned page is about 3,100 places and a reply at most 2,600, so 8,192 is enough, and 6,144 still is. PATRAM_CAREFUL=1 is the start after a crash.
if [ "$MIB" -lt 30000 ]; then SIZE="--gpu-memory-utilization 0.90 --max-model-len 8192 --max-num-seqs 4 --max-num-batched-tokens 4096"; ONE=1
  [ -z "${PATRAM_CAREFUL:-}" ] || SIZE="--gpu-memory-utilization 0.87 --max-model-len 6144 --max-num-seqs 2 --max-num-batched-tokens 4096"
else SIZE="--gpu-memory-utilization 0.90 --max-model-len 32768 --max-num-batched-tokens 8192"; ONE=5; fi
up() { curl -fsS --max-time 5 -o /dev/null "localhost:$PORT/health" 2>/dev/null; }
start() {
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True VLLM_API_KEY=$(cat key) nohup venv/bin/vllm serve "$DIR" --served-model-name patram --host "${PATRAM_HOST:-127.0.0.1}" --port "$PORT" --dtype bfloat16 $1 \
    --limit-mm-per-prompt "{\"image\": $ONE, \"video\": 0}" \
    --chat-template "$DIR/vllm_patch/chat_template_trained.jinja" --trust-remote-code > server.log 2>&1 &
  for _ in $(seq 90); do up && break; sleep 10; kill -0 $! 2>/dev/null || break; done
}
up || start "$SIZE"
if ! up && [ "$ONE" = 1 ] && grep -qiE 'max seq len|KV cache|out of memory' server.log; then
  cp server.log server.first.log; echo "8,192 places did not fit, once more with 6,144"
  start "--gpu-memory-utilization 0.92 --max-model-len 6144 --max-num-seqs 3 --max-num-batched-tokens 4096"
fi
up || { echo "NOT READY. The last lines of the log:"; tail -40 server.log; exit 4; }
echo "READY on port $PORT, for this machine only. The key is in $W/key. PATRAM_HOST=0.0.0.0 opens it to the web address of the machine."
