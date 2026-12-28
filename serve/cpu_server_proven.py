#!/usr/bin/env python3
"""Patram 1.5 on an ordinary server processor, without a GPU, behind the same address as the other routes.

  python serve/cpu_server.py --model ~/models/Patram1.5-7B --name patram --port 8000
  PATRAM_BASE_URL=http://localhost:8000/v1 PATRAM_CONCURRENCY=1 PATRAM_TIMEOUT=3600 python scripts/day0_probe.py

The published weights take 15.5 GB in bf16. Here the large matrices of the language model are kept with 8 bits for each weight, one scale
for each output row, which halves the memory: about 8 GB. Nothing else is rounded: activations, vision encoder, embeddings, norms and the
output layer stay bf16. So the weights are not exactly the published ones, and every recording says "8bit-cpu".

Two ways to multiply, because they are fast in different places:
  long input (reading the page)   unpack the matrix to bf16 and use the processor's own matrix unit (Intel AMX, AVX-512)
  one token (writing the reply)   PyTorch's kernel for packed 8-bit weights, limited by the speed of the memory

Several questions about one picture: the picture is taken in once and remembered (--no-reuse switches that off).
One request at a time, greedy only. It answers /v1/models and /v1/chat/completions with token probabilities, as vLLM does.
Needs torch, transformers 4.57.6, accelerate, einops and pillow. The model's own code is run, so give it a folder that you trust.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import gc
import hashlib
import io
import json
import re
import select
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import torch
from PIL import Image
from torch import nn


class Gone(Exception):
    """Nobody waits for this answer any more."""


def hung_up(line: socket.socket) -> bool:
    """Has the client closed the line? Without this check a run that was stopped would keep the processor busy for minutes, and the next one waiting."""
    try:
        ready, _, _ = select.select([line], [], [], 0)
        return bool(ready) and line.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


class Linear8(nn.Module):
    """A linear layer with 8 bits for each weight."""

    def __init__(self, w: torch.Tensor, bias: torch.Tensor | None):
        super().__init__()
        w = w.float()
        s = (w.abs().amax(1) / 127).clamp(min=1e-12)
        self.register_buffer("w", (w / s[:, None]).round().clamp(-127, 127).to(torch.int8))
        self.register_buffer("s", s)
        self.bias = nn.Parameter(bias.to(torch.bfloat16), requires_grad=False) if bias is not None else None
        self.out_features, self.in_features = w.shape

    @property
    def weight(self) -> torch.Tensor:                                      # some model code asks for the type of a weight
        return self.s.to(torch.bfloat16)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x.to(torch.bfloat16)
        flat = x.reshape(-1, x.shape[-1])
        if flat.shape[0] >= 16:
            y = nn.functional.linear(flat, self.w.to(torch.bfloat16).mul_(self.s.to(torch.bfloat16)[:, None]))
        else:
            y = torch._weight_int8pack_mm(flat.contiguous(), self.w, self.s.to(torch.bfloat16))
        y = y.reshape(*x.shape[:-1], -1)
        return y + self.bias if self.bias is not None else y


def trim() -> None:
    """Hands freed memory back to the system. Without it about 2 GB stay with this process after loading (seen on 26 December)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def few_views_at_once(model: nn.Module, at_once: int = 4) -> None:
    """The model's own vision path takes all tiles of a page together and keeps the output of every layer, 1 GB and more. Tiles do not see each other there,
    so a few at a time give the same features, and only the layers that are used are kept."""
    m = getattr(model, "model", None)
    if not all(hasattr(m, k) for k in ("vision_tower", "vision_layer_ids", "adapter", "get_visual_features")):
        return

    def features(patches: torch.Tensor, token_pooling: torch.Tensor) -> torch.Tensor:
        batch, views, n, _ = patches.shape
        flat = patches.to(m.vision_tower.patch_embedding.weight.dtype).view(batch * views, n, -1)
        parts = []
        for part in flat.split(at_once):
            hidden = m.vision_tower(part)
            parts.append(torch.cat([hidden[i] for i in m.vision_layer_ids], dim=-1))
            del hidden
        return m.adapter(torch.cat(parts).view(batch, views * n, -1), token_pooling)

    m.get_visual_features = features


def _put(model: nn.Module, name: str, t: torch.Tensor, eight: re.Pattern) -> str:
    path, _, leaf = name.rpartition(".")
    m = model.get_submodule(path)
    if leaf == "weight" and isinstance(m, nn.Linear) and eight.search(path) and min(t.shape) >= 256:
        parent, _, last = path.rpartition(".")
        setattr(model.get_submodule(parent), last, Linear8(t, None))
        return "8"
    if isinstance(m, Linear8) and leaf == "bias":
        m.bias = nn.Parameter(t.to(torch.bfloat16), requires_grad=False)
    else:
        m._parameters[leaf] = nn.Parameter(t.to(torch.bfloat16).clone(), requires_grad=False)
    return "16"


def load(folder: Path, eight: str = r"(^|\.)blocks\.|language_model|text_model", bits: int = 8):
    """Build the model empty, then fill it tensor by tensor, so that the memory never holds the full-size weights."""
    from accelerate import init_empty_weights
    from safetensors import safe_open
    from transformers import AutoConfig, AutoModelForImageTextToText, AutoProcessor, GenerationConfig
    cfg = AutoConfig.from_pretrained(folder, trust_remote_code=True)
    with init_empty_weights(include_buffers=False):
        model = AutoModelForImageTextToText.from_config(cfg, trust_remote_code=True, dtype=torch.bfloat16)
    rx, count = re.compile(eight if bits == 8 else r"$^"), {"8": 0, "16": 0}
    for f in sorted(folder.glob("*.safetensors")):
        with safe_open(f, framework="pt") as st:
            for n in st.keys():
                t = st.get_tensor(n)
                count[_put(model, n, t, rx)] += t.numel()
                del t
        gc.collect()
    model.tie_weights()
    missing = [n for n, p in model.named_parameters() if p.is_meta]
    if missing:
        raise SystemExit(f"{len(missing)} weights are not in the files, for example {missing[:5]}")
    if bits == 8 and not count["8"]:
        raise SystemExit("no matrix was found that could be kept in 8 bits: look at the names of the layers and give --eight")
    few_views_at_once(model)
    trim()
    print(f"loaded: {count['8'] / 1e9:.2f} billion weights in 8 bits, {count['16'] / 1e9:.2f} billion in bf16", flush=True)
    try:
        gen = GenerationConfig.from_pretrained(folder)
    except OSError:
        gen = model.generation_config
    return model.eval(), AutoProcessor.from_pretrained(folder, trust_remote_code=True), gen


def roomy_cache(config):
    """What the model remembers of the text so far, in a buffer with room to grow (room that is not used costs no memory). The usual one copies everything for every new token: 3 GB each time on a full page."""
    from transformers import DynamicCache
    from transformers.cache_utils import DynamicLayer

    class Roomy(DynamicLayer):
        def update(self, k, v, cache_kwargs=None):
            if not self.is_initialized:
                self.lazy_initialization(k)
                self.n, self.room = 0, None
            m = self.n + k.shape[2]
            if self.room is None or m > self.room[0].shape[2]:
                new = tuple(x.new_empty(*x.shape[:2], m + 4096, x.shape[3]) for x in (k, v))
                for a, b in zip(new, self.room or ()):
                    a[:, :, :self.n] = b[:, :, :self.n]
                self.room = new
            self.room[0][:, :, self.n:m], self.room[1][:, :, self.n:m] = k, v
            self.n = m
            self.keys, self.values = self.room[0][:, :, :m], self.room[1][:, :, :m]
            return self.keys, self.values

        def crop(self, most: int) -> None:
            self.n = min(self.n, most if most >= 0 else self.n + most)
            self.keys, self.values = self.room[0][:, :, :self.n], self.room[1][:, :, :self.n]

    cache = DynamicCache(config=config)
    if any(type(x) is not DynamicLayer for x in cache.layers):
        return cache                                                           # another kind of model: leave it alone
    cache.layers = [Roomy() for _ in cache.layers]
    return cache


def alike(a: list[int], b: list[int]) -> int:
    """Length of the longest common subsequence."""
    row = [0] * (len(b) + 1)
    for x in a:
        d = 0
        for j, y in enumerate(b, 1):
            up = row[j]
            row[j] = d + 1 if x == y else max(up, row[j - 1])
            d = up
    return row[-1]


def guess(ids: list[int], most: int, near: int = 12, back: int = 600) -> list[int]:
    """What may come next. A table in JSON repeats itself: take what followed the same token at the place whose neighbourhood before it is most like this one."""
    best, at = -1, None
    for i in range(len(ids) - 2, max(-1, len(ids) - back), -1):
        if ids[i] == ids[-1]:
            score = alike(ids[max(0, i - near):i], ids[-near - 1:-1]) + 2 * (i > 0 and ids[i - 1] == ids[-2])
            if score > best:
                best, at = score, i
    return ids[at + 1:at + 1 + most] if at is not None else []


class Reader:
    ahead = 5                                                                  # tokens that are guessed and checked in one step. More rows in one step cost more time; on a recorded reply 5 came out best

    def __init__(self, folder: Path, bits: int = 8, template: Path | None = None, eight: str | None = None, reuse: bool = True):
        self.habit: list[int] = []                                             # how the last long reply began: only a source of guesses
        self.reuse, self.last = reuse, None                                    # the page that was read last: (fingerprint of the picture, its tokens, what the model remembers of it)
        self.model, self.proc, gen = load(folder, bits=bits, **({"eight": eight} if eight else {}))
        self.tok = self.proc.tokenizer
        self.template = template.read_text(encoding="utf-8") if template else None
        eos = gen.eos_token_id if isinstance(gen.eos_token_id, list) else [gen.eos_token_id]
        end = self.tok.convert_tokens_to_ids("<|im_end|>")
        self.stop = {int(x) for x in [*eos, end, self.tok.eos_token_id] if x is not None}
        self.lock = threading.Lock()

    def inputs(self, image: Image.Image | None, prompt: str) -> dict:
        content = ([{"type": "image", "image": image}] if image is not None else []) + [{"type": "text", "text": prompt}]
        text = self.proc.apply_chat_template([{"role": "user", "content": content}], add_generation_prompt=True, tokenize=False, **({"chat_template": self.template} if self.template else {}))
        return dict(self.proc(text=[text], images=[image], return_tensors="pt") if image is not None else self.proc(text=[text], return_tensors="pt"))

    @torch.inference_mode()
    def read(self, image: Image.Image | None, prompt: str, most: int, top: int, gone=lambda: False) -> dict:
        t0 = time.perf_counter()
        batch = {k: v.to(torch.bfloat16) if v.is_floating_point() else v for k, v in self.inputs(image, prompt).items()}
        n = batch["input_ids"].shape[1]
        if gone():
            raise Gone

        known, cache = 0, None
        ids = batch["input_ids"][0].tolist()
        mark = hashlib.sha256(image.tobytes() + repr(image.size).encode()).digest() if image is not None else None
        if self.reuse and mark:
            if self.last and self.last[0] == mark:                             # another question about the same picture: the picture stands first, so its part need not be done again
                old = self.last[1]
                known = next((i for i, (a, b) in enumerate(zip(ids, old)) if a != b), min(len(ids), len(old)))
                known = min(known, len(ids) - 1)
                types = batch.get("token_type_ids")
                if types is not None and bool(types[0, known:].any()):
                    known = 0                                                  # the shared part ends inside the picture: start afresh
                if known:
                    cache = self.last[2]
                    cache.crop(known)
                    batch = {"input_ids": batch["input_ids"][:, known:]}
            self.last = None
        cache = cache if cache is not None else roomy_cache(self.model.config.get_text_config())
        # Greedy, token by token, as generate() does it. Guessed tokens go along and count only where the model's own first choice is the same token,
        # so a guess saves time and never changes who decides.
        new, steps, first, sweeps = [], [], 0.0, 0
        logits = self.model(**batch, past_key_values=cache, use_cache=True, logits_to_keep=1).logits[0]
        guessed: list[int] = []
        while True:
            if gone():
                raise Gone
            first, sweeps = first or time.perf_counter(), sweeps + 1
            v, j = torch.log_softmax(logits.float(), -1).topk(max(1, top))
            for k in range(len(logits)):                                       # what else could each token have been?
                steps.append((float(v[k][0]), v[k].tolist(), j[k].tolist()))
                new.append(int(j[k][0]))
                if new[-1] in self.stop or len(new) >= most or k >= len(guessed) or guessed[k] != new[-1]:
                    break
            cache.crop(n + len(new) - 1)                                       # the newest token has not been taken in yet
            if new[-1] in self.stop or len(new) >= most:
                break
            guessed = guess(self.habit + new, min(self.ahead, most - len(new)))
            logits = self.model(input_ids=torch.tensor([[new[-1], *guessed]]), past_key_values=cache, use_cache=True).logits[0]
        end = time.perf_counter()
        if len(new) >= 100:
            self.habit = new[:200]
        if self.reuse and mark:
            self.last = (mark, ids, cache)
        done = bool(new) and new[-1] in self.stop
        kept = new[:-1] if done else new
        return {"text": self.tok.decode(kept, skip_special_tokens=True), "in": n, "out": len(new), "cut": not done, "reused": known,
                "tokens": [{"token": self.tok.decode([i]), "logprob": lp, "top_logprobs": [{"token": self.tok.decode([b]), "logprob": a} for a, b in zip(v, j)]} for i, (lp, v, j) in zip(kept, steps)],
                "sweeps": sweeps,
                "seconds": {"first_token": round(first - t0, 2), "total": round(end - t0, 2)}}


def handler(reader: Reader, name: str, log: Path | None):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a) -> None:
            pass

        def answer(self, code: int, d: dict) -> None:
            b = json.dumps(d, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/v1/models":
                return self.answer(200, {"object": "list", "data": [{"id": name, "object": "model"}]})
            self.answer(404, {"error": {"message": "not here"}})

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path.rstrip("/") != "/v1/chat/completions":
                return self.answer(404, {"error": {"message": "not here"}})
            try:
                q = json.loads(body)
                if q.get("temperature"):
                    return self.answer(400, {"error": {"message": "this server is greedy only: temperature 0"}})
                pictures, words = [], []
                for part in ([{"type": "text", "text": m["content"]}] if isinstance(m["content"], str) else m["content"] for m in q["messages"][-1:]):
                    for c in part:
                        if c["type"] == "image_url":
                            pictures.append(Image.open(io.BytesIO(base64.b64decode(c["image_url"]["url"].split(",", 1)[1]))).convert("RGB"))
                        else:
                            words.append(c["text"])
                if len(pictures) > 1 or len(q["messages"]) != 1:
                    return self.answer(400, {"error": {"message": "one message with at most one picture"}})
            except (KeyError, ValueError, IndexError, OSError, TypeError) as e:
                return self.answer(400, {"error": {"message": f"{type(e).__name__}: {e}"}})
            gone = lambda: hung_up(self.connection)                             # noqa: E731
            with reader.lock:
                try:
                    if gone():                                                  # it gave up while it stood in the queue
                        raise Gone
                    r = reader.read(pictures[0] if pictures else None, "\n".join(words), int(q.get("max_tokens") or 1024), int(q.get("top_logprobs") or 1), gone)
                except Gone:
                    print("stopped: the client has gone", flush=True)
                    self.close_connection = True
                    return None
                except Exception as e:                                      # noqa: BLE001  one bad request must not end the server
                    print(f"failed: {type(e).__name__}: {e}", flush=True)
                    return self.answer(500, {"error": {"message": f"{type(e).__name__}: {e}"[:300]}})
            trim()
            line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "in": r["in"], "out": r["out"], "reused": r["reused"], "sweeps": r["sweeps"], **r["seconds"]}
            print(json.dumps(line), flush=True)                                # sizes and times only, never what a page says
            if log:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(line) + "\n")
            self.answer(200, {"object": "chat.completion", "model": name, "usage": {"prompt_tokens": r["in"], "completion_tokens": r["out"]},
                              "choices": [{"index": 0, "finish_reason": "length" if r["cut"] else "stop", "message": {"role": "assistant", "content": r["text"]},
                                           "logprobs": {"content": r["tokens"]} if q.get("logprobs") else None}]})
    return H


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", type=Path, required=True, help="folder with the downloaded model")
    ap.add_argument("--name", default="patram")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--bits", type=int, choices=[8, 16], default=8, help="16 needs about 17 GB of memory")
    ap.add_argument("--template", type=Path, help="another chat template, such as vllm_patch/chat_template_trained.jinja")
    ap.add_argument("--eight", help="pattern of the layers that are kept in 8 bits")
    ap.add_argument("--no-reuse", action="store_true", help="take the picture in again for every question about it")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--log", type=Path, help="file for sizes and times, one line for each request")
    a = ap.parse_args()
    if a.threads:
        torch.set_num_threads(a.threads)
    t = time.time()
    reader = Reader(a.model.expanduser(), a.bits, a.template, a.eight, not a.no_reuse)
    print(f"READY after {time.time() - t:.0f} s: http://127.0.0.1:{a.port}/v1, model {a.name}, {a.bits} bits, {torch.get_num_threads()} threads", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), handler(reader, a.name, a.log)).serve_forever()


if __name__ == "__main__":
    main()
