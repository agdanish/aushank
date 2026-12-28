#!/usr/bin/env python3
"""Patram 1.5 on an ordinary server processor, without a GPU, behind the same address as the other routes.

  python serve/cpu_server.py --model ~/models/Patram1.5-7B --name patram --port 8000
  PATRAM_BASE_URL=http://localhost:8000/v1 PATRAM_CONCURRENCY=1 PATRAM_TIMEOUT=3600 python scripts/day0_probe.py

The published weights take 15.5 GB in bf16. Here the large matrices of the language model are kept with 8 bits for each weight, one scale
for each output row, which halves the memory: about 9 GB. Nothing else is rounded: activations, vision encoder, embeddings and norms
stay bf16. So the weights are not exactly the published ones, and every recording says "8bit-cpu".

What makes it bearable on four cores:
  packed file   the first start writes the 8-bit weights to <model>/cpu8 and every start maps that file into memory. The full-size weights are never held
                in memory, a second start takes seconds, and if memory runs short the system drops pages of the file instead of ending the program
  serve/amx8.c  multiplication on the processor's matrix unit (Intel AMX). 16 tokens cost hardly more than one, because the time goes into reading the weights
  guessing      a table repeats itself, and the second look at a page repeats the first. The next tokens are guessed from earlier replies and checked by the
                model all at once. A guess is kept only where it is the model's own most likely token, so the reply is that of the plain way, faster
  one picture   several questions about one picture: it is taken in once and remembered (--no-reuse switches that off)
Without AMX or without a C compiler it falls back to PyTorch's own multiplication: the same replies, slower.

One request at a time, greedy only. It answers /v1/models and /v1/chat/completions with token probabilities, as vLLM does.
Needs torch, transformers 4.57.6, accelerate, einops and pillow; gcc 13 for the fast way. The model's own code is run, so give it a folder that you trust.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import gc
import hashlib
import io
import json
import os
import re
import select
import shutil
import socket
import subprocess
import threading
import time
import weakref
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("GOMP_SPINCOUNT", "3000")                                # a thread that is done waits busily for a moment only: on a shared machine the others get on

import torch                                                                   # noqa: E402
from PIL import Image                                                          # noqa: E402
from torch import nn                                                           # noqa: E402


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
    """A linear layer with 8 bits for each weight, for processors without the matrix unit."""

    def __init__(self, w: torch.Tensor, s: torch.Tensor):
        super().__init__()
        self.w, self.s, self.bias = w, s, None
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


FLAGS = "-O3 -shared -fPIC -fopenmp -mavx512f -mavx512bw -mavx512vl -mavx512vbmi -mavx512bf16 -mamx-tile -mamx-bf16".split()
AMX = None                                                                     # the compiled serve/amx8.c, if this processor can run it
FORM = 1                                                                       # version of the packed file


def matrix_unit(folder: Path):
    """Compile and load serve/amx8.c. None: not possible here, PyTorch does it."""
    try:
        flags = Path("/proc/cpuinfo").read_text()
        src = Path(__file__).with_name("amx8.c")
        if not all(f in flags for f in ("amx_bf16", "avx512_bf16", "avx512_vbmi")):
            return None
        lib = folder / f"amx8-{hashlib.sha256(src.read_bytes() + ' '.join(FLAGS).encode()).hexdigest()[:12]}.so"
        if not lib.exists():
            folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(["gcc", *FLAGS, str(src), "-o", f"{lib}.{os.getpid()}"], check=True, capture_output=True)
            os.replace(f"{lib}.{os.getpid()}", lib)
        c = ctypes.CDLL(str(lib))
        p, n = ctypes.c_void_p, ctypes.c_long
        c.amx8_pack.argtypes, c.amx8_mm.argtypes = [p, n, n, p], [p, n, p, p, n, n, p]
        c.amx8_keep.argtypes, c.amx8_attend.argtypes = [p, p, n, n, n, n, n, p, p], [p, n, n, n, p, p, n, n, n, p, ctypes.c_float, p]
        c.amx8_pack.restype = c.amx8_mm.restype = c.amx8_keep.restype = c.amx8_attend.restype = None
        return c if c.amx8_ready() else None
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"no matrix unit: {type(e).__name__}: {(getattr(e, 'stderr', b'') or str(e).encode())[-300:].decode(errors='replace')}", flush=True)
        return None


class Packed(nn.Module):
    """The same 8 bits, laid out for serve/amx8.c."""

    def __init__(self, w: torch.Tensor, s: torch.Tensor, out: int, inn: int):
        super().__init__()
        self.w, self.s, self.out_features, self.in_features, self.bias = w, s, out, inn, None

    @property
    def weight(self) -> torch.Tensor:
        return self.s.to(torch.bfloat16)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        flat = x.to(torch.bfloat16).reshape(-1, self.in_features).contiguous()
        y = torch.empty(flat.shape[0], self.out_features, dtype=torch.bfloat16)
        AMX.amx8_mm(flat.data_ptr(), flat.shape[0], self.w.data_ptr(), self.s.data_ptr(), self.out_features, self.in_features, y.data_ptr())
        y = y.reshape(*x.shape[:-1], self.out_features)
        return y + self.bias if self.bias is not None else y


class Slab:
    """Keys and values of one layer in one piece of memory that is written in place. The ordinary cache copies everything for every token."""

    is_compileable = is_sliding = False
    room = 3000

    def __init__(self):
        self.k = self.v = None
        self.n = 0

    @property
    def is_initialized(self) -> bool:
        return self.k is not None

    @property
    def keys(self):
        return self.k[..., :self.n, :]

    @property
    def values(self):
        return self.v[..., :self.n, :]

    def update(self, k, v, cache_kwargs=None):
        end = self.n + k.shape[-2]
        if self.k is None or end > self.k.shape[-2]:
            shape = (*k.shape[:-2], end + self.room, k.shape[-1])
            new = [torch.empty(shape, dtype=k.dtype) for _ in "kv"]                # memory is taken only where something is written
            for a, b in zip(new, (self.k, self.v)):
                if b is not None:
                    a[..., :self.n, :] = b[..., :self.n, :]
            self.k, self.v = new
        self.k[..., self.n:end, :], self.v[..., self.n:end, :] = k, v
        self.n = end
        return self.keys, self.values

    def get_seq_length(self) -> int:
        return self.n

    def get_max_cache_shape(self) -> int:
        return -1

    def get_mask_sizes(self, cache_position) -> tuple[int, int]:
        return self.n + cache_position.shape[0], 0

    def crop(self, n: int) -> None:
        self.n = min(self.n, n if n >= 0 else self.n + n)


def zeros(n: int) -> torch.Tensor:
    """n numbers of 16 bits, at a place in memory that the matrix unit likes. The system gives the memory only where something is written."""
    t = torch.zeros(n + 32, dtype=torch.bfloat16)
    at = (-t.data_ptr() % 64) // 2
    return t[at:at + n]


class PackedSlab(Slab):
    """The same, in the layout of serve/amx8.c. What ``update`` returns is only passed on to ``attend``."""

    def update(self, k, v, cache_kwargs=None):
        _, self.heads, t, self.dim = k.shape
        if self.k is None or self.n + t > self.places:
            places = (self.n + t + self.room) // 32 * 32
            old, had = (self.k, self.v), getattr(self, "places", 0)
            self.k, self.v = (zeros(self.heads * places * self.dim) for _ in "kv")
            if had:
                for a, b in zip((self.k, self.v), old):
                    a.view(self.heads, places, self.dim)[:, :had] = b.view(self.heads, had, self.dim)
            self.places = places
            self.k.slab = weakref.proxy(self)                                  # not self: a ring would keep the memory of a finished page until Python looks for rings, and the weights would be pushed out
        k, v = k.contiguous(), v.contiguous()
        AMX.amx8_keep(k.data_ptr(), v.data_ptr(), self.heads, t, self.dim, self.n, self.places, self.k.data_ptr(), self.v.data_ptr())
        self.n += t
        return self.k, self.v


def attend(module, query, key, value, attention_mask, scaling=None, dropout=0.0, **kw):
    """Attention on the matrix unit, in the place of PyTorch's (transformers' AttentionInterface)."""
    m, (_, heads, t, dim) = key.slab, query.shape
    if attention_mask is None and t > 1:
        attention_mask = torch.ones(t, m.n, dtype=torch.bool).tril_(m.n - t)
    if attention_mask is not None:
        attention_mask = attention_mask.reshape(t, -1)[:, :m.n].contiguous()
        if attention_mask.dtype != torch.bool or attention_mask.shape[1] != m.n:
            raise ValueError("this mask is not known here")
    query, y = query.contiguous(), torch.empty(t, heads * dim, dtype=torch.bfloat16)
    AMX.amx8_attend(query.data_ptr(), heads, t, dim, m.k.data_ptr(), m.v.data_ptr(), m.heads, m.places, m.n, None if attention_mask is None else attention_mask.data_ptr(),
                    dim ** -0.5 if scaling is None else scaling, y.data_ptr())
    return y.reshape(1, t, heads, dim), None


class Guess:
    """What may come next, from what was written before: this reply so far and the replies to earlier questions. The model checks every guess."""

    START, NS = -1, (3, 2, 1)

    def __init__(self, keep: int = 60000):
        self.keep, self.seen, self.at = keep, [], {}
        self.start()

    def _add(self, t: int) -> None:
        self.seen.append(t)
        for n in self.NS:
            self.at.setdefault(tuple(self.seen[-n:]), []).append(len(self.seen))

    def start(self) -> None:
        """A new reply begins."""
        if len(self.seen) > self.keep:
            old, self.seen, self.at = self.seen[-self.keep // 2:], [], {}
            for t in old:
                self._add(t)
        for _ in range(3):
            self._add(self.START)

    def add(self, t: int) -> None:
        self._add(t)

    def next(self, most: int) -> list[int]:
        now, best = len(self.seen), (0, 0)
        for n in self.NS:
            for p in reversed(self.at.get(tuple(self.seen[-n:]), [])[-200:]):
                if p == now:
                    continue
                m = n
                while m < 32 and p - m > 0 and self.seen[p - m - 1] == self.seen[now - m - 1]:
                    m += 1
                if m > best[0]:
                    best = (m, p)
                    if m == 32:
                        break
            if best[0]:
                break
        if not best[0]:
            return []
        out = self.seen[best[1]:best[1] + most]
        return out[:out.index(self.START)] if self.START in out else out


def _skeleton(folder: Path):
    from accelerate import init_empty_weights
    from transformers import AutoConfig, AutoModelForImageTextToText
    cfg = AutoConfig.from_pretrained(folder, trust_remote_code=True)
    with init_empty_weights(include_buffers=False):
        return AutoModelForImageTextToText.from_config(cfg, trust_remote_code=True, dtype=torch.bfloat16)


EIGHT = r"(^|\.)blocks\.|language_model|text_model|lm_head"


class Packer:
    """Full-size weights -> one file with 8-bit weights, tensor by tensor. Needs the memory of the largest tensor only, and can take one part of the weights at a
    time, so that a part may be deleted before the next one is fetched."""

    def __init__(self, folder: Path, out: Path, eight: str = EIGHT):
        self.model, self.out, self.rx = _skeleton(folder), out, re.compile(eight)
        out.mkdir(parents=True, exist_ok=True)
        self.list = out / "parts.json"
        had = json.loads(self.list.read_text()) if self.list.exists() else {}
        self.index = had if had.get("form") == FORM and had.get("eight") == eight and had.get("amx") == bool(AMX) else {"form": FORM, "eight": eight, "amx": bool(AMX), "size": 0, "parts": [], "tensors": {}}
        self.file = open(out / "weights.bin", "r+b" if self.index["parts"] else "wb")
        self.file.truncate(self.index["size"])
        self.file.seek(self.index["size"])

    def _write(self, t: torch.Tensor) -> int:
        self.file.write(b"\0" * (-self.file.tell() % 4096 if t.numel() > 4096 else -self.file.tell() % 64))
        at = self.file.tell()
        self.file.write(memoryview(t.contiguous().reshape(-1).view(torch.uint8).numpy()))
        return at

    def add(self, part: Path) -> None:
        from safetensors import safe_open
        if part.name in self.index["parts"]:
            return
        new = {}
        with safe_open(part, framework="pt") as st:
            for name in st.keys():
                t = st.get_tensor(name)
                path, _, leaf = name.rpartition(".")
                eight = leaf == "weight" and t.ndim == 2 and isinstance(self.model.get_submodule(path), nn.Linear) and self.rx.search(path) and min(t.shape) >= 256
                if eight:
                    w = t.float()
                    s = (w.abs().amax(1) / 127).clamp(min=1e-12)
                    q = (w / s[:, None]).round_().clamp_(-127, 127).to(torch.int8).contiguous()
                    del w
                    if AMX:
                        o, i = q.shape
                        p = torch.empty((o + 15) // 16 * 16 * ((i + 31) // 32 * 32), dtype=torch.uint8)
                        AMX.amx8_pack(q.data_ptr(), o, i, p.data_ptr())
                        q = p
                    new[name] = {"bits": 8, "shape": list(t.shape), "at": self._write(q), "scale": self._write(s)}
                else:
                    new[name] = {"bits": 16, "shape": list(t.shape), "at": self._write(t.to(torch.bfloat16))}
                del t
        self.file.flush()
        os.fsync(self.file.fileno())
        self.index["tensors"].update(new)
        self.index["parts"].append(part.name)
        self.index["size"] = self.file.tell()
        tmp = self.list.with_suffix(".new")
        tmp.write_text(json.dumps(self.index))
        os.replace(tmp, self.list)

    def done(self) -> None:
        self.file.close()
        os.replace(self.list, self.out / "index.json")


def pack(folder: Path, out: Path, eight: str = EIGHT) -> None:
    free, need = shutil.disk_usage(folder).free, 0.62 * sum(f.stat().st_size for f in folder.glob("*.safetensors")) + 5e8
    if free < need and not (out / "parts.json").exists():
        raise SystemExit(f"{free / 1e9:.0f} GB free, the packed file needs up to {need / 1e9:.0f}")
    p = Packer(folder, out, eight)
    for f in sorted(folder.glob("*.safetensors")):
        t = time.time()
        p.add(f)
        print(f"packed {f.name} in {time.time() - t:.0f} s", flush=True)
    p.done()


class _Wte(nn.Module):
    """The table of words with the added words behind it, joined once. The model's own code joins both for every single token."""

    def __init__(self, full: torch.Tensor):
        super().__init__()
        self.weight = nn.Parameter(full, requires_grad=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return nn.functional.embedding(x, self.weight)


def load(folder: Path, eight: str = EIGHT, bits: int = 8):
    """Build the model empty, then fill it from the packed file, or with 16 bits from the published files."""
    from transformers import AutoProcessor, GenerationConfig
    model, count = _skeleton(folder), {8: 0, 16: 0}

    def put(name: str, t: torch.Tensor) -> None:
        path, _, leaf = name.rpartition(".")
        m = model.get_submodule(path)
        if isinstance(m, (Packed, Linear8)) and leaf == "bias":
            m.bias = nn.Parameter(t, requires_grad=False)
        else:
            m._parameters[leaf] = nn.Parameter(t, requires_grad=False)
        count[16] += t.numel()
    if bits == 8:
        out = folder / "cpu8"
        f = out / "index.json"
        d = json.loads(f.read_text()) if f.exists() else {}
        if (d.get("form"), d.get("eight"), d.get("amx")) != (FORM, eight, bool(AMX)):
            pack(folder, out, eight)
            d = json.loads(f.read_text())
        size = (out / "weights.bin").stat().st_size
        raw = torch.from_file(str(out / "weights.bin"), shared=True, size=size, dtype=torch.uint8)          # mapped: read when needed, and dropped, not killed, when memory is short
        for name, x in sorted(d["tensors"].items(), key=lambda kv: not kv[0].endswith(".weight")):
            n, (path, _, leaf) = 1, name.rpartition(".")
            for k in x["shape"]:
                n *= k
            if x["bits"] == 16:
                put(name, raw[x["at"]:x["at"] + 2 * n].view(torch.bfloat16).reshape(x["shape"]))
                continue
            o, i = x["shape"]
            s = raw[x["scale"]:x["scale"] + 4 * o].view(torch.float32)
            if AMX:
                m = Packed(raw[x["at"]:x["at"] + (o + 15) // 16 * 16 * ((i + 31) // 32 * 32)], s, o, i)
            else:
                m = Linear8(raw[x["at"]:x["at"] + n].view(torch.int8).reshape(o, i), s)
            parent, _, last = path.rpartition(".")
            setattr(model.get_submodule(parent), last, m)
            count[8] += n
        if not count[8]:
            raise SystemExit("no matrix was found that could be kept in 8 bits: look at the names of the layers and give --eight")
    else:
        from safetensors import safe_open
        for f in sorted(folder.glob("*.safetensors")):
            with safe_open(f, framework="pt") as st:
                for n in st.keys():
                    put(n, st.get_tensor(n).to(torch.bfloat16).clone())
            gc.collect()
    model.tie_weights()
    missing = [n for n, p in model.named_parameters() if p.is_meta]
    if missing:
        raise SystemExit(f"{len(missing)} weights are not in the files, for example {missing[:5]}")
    wte = model.get_input_embeddings()
    if set(wte._parameters) == {"embedding", "new_embedding"}:
        model.set_input_embeddings(_Wte(torch.cat([wte.embedding, wte.new_embedding])))
    print(f"loaded: {count[8] / 1e9:.2f} billion weights in 8 bits, {count[16] / 1e9:.2f} billion in bf16, {'matrix unit' if AMX else 'PyTorch'}", flush=True)
    try:
        gen = GenerationConfig.from_pretrained(folder)
    except OSError:
        gen = model.generation_config
    return model.eval(), AutoProcessor.from_pretrained(folder, trust_remote_code=True), gen


class Reader:
    def __init__(self, folder: Path, bits: int = 8, template: Path | None = None, eight: str | None = None, reuse: bool = True, guess: int = 31):
        global AMX
        AMX = matrix_unit(folder / "cpu8") if bits == 8 and os.environ.get("PATRAM_AMX") != "0" else None
        self.reuse, self.last = reuse, None                                    # the page that was read last: (fingerprint of the picture, its tokens, what the model remembers of it)
        self.model, self.proc, gen = load(folder, bits=bits, **({"eight": eight} if eight else {}))
        self.tok = self.proc.tokenizer
        self.template = template.read_text(encoding="utf-8") if template else None
        eos = gen.eos_token_id if isinstance(gen.eos_token_id, list) else [gen.eos_token_id]
        end = self.tok.convert_tokens_to_ids("<|im_end|>")
        self.stop = {int(x) for x in [*eos, end, self.tok.eos_token_id] if x is not None}
        self.lock, self.guess, self.most = threading.Lock(), Guess(), guess

        self.slab = Slab
        if AMX:
            self._try_attention()

    @torch.inference_mode()
    def _try_attention(self) -> None:
        """The attention of serve/amx8.c is used only if this model works with it and expects the same next tokens as with PyTorch's."""
        from transformers import AttentionInterface
        from transformers.masking_utils import AttentionMaskInterface, sdpa_mask
        AttentionInterface.register("amx8", attend)
        AttentionMaskInterface.register("amx8", sdpa_mask)
        text, ids = self.model.config.get_text_config(), self.tok.encode("Read the table of medicines. Reply with JSON only: an object with the key lines, a list with one object per row.")[:20] * 3
        was, got = text._attn_implementation, []
        for how, slab in ((was, Slab), ("amx8", PackedSlab)):
            text._attn_implementation = how
            try:
                cache = self._empty(slab)
                a = self.model(input_ids=torch.tensor([ids]), past_key_values=cache, use_cache=True).logits[0]
                cache.crop(20)
                got.append(torch.cat([a, self._more(ids[20:40], cache), self._more(ids[40:41], cache)]).float())
            except Exception as e:                                             # noqa: BLE001  whatever it is, the slower way remains
                print(f"attention stays with PyTorch: {type(e).__name__}: {e}"[:300], flush=True)
                text._attn_implementation = was
                return
        p, q = (torch.log_softmax(x, -1) for x in got)
        far = float((p.exp() * (p - q)).sum(-1).max())                         # Kullback-Leibler divergence of the worst place
        if far < 0.05:
            self.slab = PackedSlab
        else:
            text._attn_implementation = was
        print(f"attention: {'matrix unit' if far < 0.05 else 'PyTorch'}, largest difference {far:.4f} nats", flush=True)

    def _empty(self, slab=None):
        from transformers.cache_utils import Cache
        return Cache(layers=[(slab or self.slab)() for _ in range(self.model.config.get_text_config().num_hidden_layers)])

    def inputs(self, image: Image.Image | None, prompt: str) -> dict:
        content = ([{"type": "image", "image": image}] if image is not None else []) + [{"type": "text", "text": prompt}]
        text = self.proc.apply_chat_template([{"role": "user", "content": content}], add_generation_prompt=True, tokenize=False, **({"chat_template": self.template} if self.template else {}))
        return dict(self.proc(text=[text], images=[image], return_tensors="pt") if image is not None else self.proc(text=[text], return_tensors="pt"))

    def _more(self, ids: list[int], cache) -> torch.Tensor:
        """The tokens after those that the model has taken in already -> what it expects after each of them."""
        have, k = cache.get_seq_length(), len(ids)
        mask = torch.ones(k, have + k, dtype=torch.bool).tril_(have)[None, None] if k > 1 else None
        return self.model(input_ids=torch.tensor([ids]), attention_mask=mask, past_key_values=cache, use_cache=True, cache_position=torch.arange(have, have + k)).logits[0]

    @torch.inference_mode()
    def read(self, image: Image.Image | None, prompt: str, most: int, top: int, gone=lambda: False) -> dict:
        t0 = time.perf_counter()
        batch = {k: v.to(torch.bfloat16) if v.is_floating_point() else v for k, v in self.inputs(image, prompt).items()}
        ids = batch["input_ids"][0].tolist()
        n, known, cache = len(ids), 0, None
        mark = hashlib.sha256(image.tobytes() + repr(image.size).encode()).digest() if image is not None else None
        if self.reuse and mark and self.last and self.last[0] == mark:         # another question about the same picture: the picture stands first, so its part need not be done again
            old = self.last[1]
            known = next((i for i, (a, b) in enumerate(zip(ids, old)) if a != b), min(len(ids), len(old)))
            known = min(known, len(ids) - 1)
            types = batch.get("token_type_ids")
            if types is not None and bool(types[0, known:].any()):
                known = 0                                                      # the shared part ends inside the picture: start afresh
            if known:
                cache = self.last[2]
                cache.crop(known)
        self.last = None
        t1 = time.perf_counter()
        if known:
            logits = self._more(ids[known:], cache)[-1:]
        else:
            cache = self._empty()
            logits = self.model(**batch, past_key_values=cache, use_cache=True, logits_to_keep=1).logits[0]
        first = time.perf_counter()
        new, steps, passes, draft = [], [], 0, []
        self.guess.start()
        while True:
            lp = torch.log_softmax(logits.float(), -1)
            v, j = lp.topk(max(1, top))
            v, j = v.tolist(), j.tolist()
            for i in range(len(v)):                                            # after every token: what else could it have been? Greedy: the most likely one is taken
                steps.append((v[i][0], v[i], j[i]))
                new.append(j[i][0])
                self.guess.add(j[i][0])
                if new[-1] in self.stop or len(new) >= most or i < len(draft) and draft[i] != new[-1]:
                    break
            if new[-1] in self.stop or len(new) >= most:
                break
            if gone():
                raise Gone
            cache.crop(n + len(new) - 1)                                       # forget the guesses that were wrong
            draft = [t for t in self.guess.next(min(self.most, most - len(new) - 1))] if self.most else []
            logits = self._more([new[-1], *draft], cache)
            passes += 1
        end = time.perf_counter()
        if mark:
            self.last = (mark, ids, cache)
        done = bool(new) and new[-1] in self.stop
        kept = new[:-1] if done else new
        return {"text": self.tok.decode(kept, skip_special_tokens=True), "in": n, "out": len(new), "cut": not done, "reused": known, "passes": passes,
                "tokens": [{"token": self.tok.decode([i]), "logprob": lp, "top_logprobs": [{"token": self.tok.decode([b]), "logprob": a} for a, b in zip(v, j)]} for i, (lp, v, j) in zip(kept, steps)],
                "seconds": {"picture": round(t1 - t0, 2), "first_token": round(first - t0, 2), "total": round(end - t0, 2)}}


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
            line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "in": r["in"], "out": r["out"], "reused": r["reused"], "passes": r.get("passes"), **r["seconds"]}
            print(json.dumps(line), flush=True)                                # sizes and times only, never what a page says
            if log:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(line) + "\n")
            self.answer(200, {"object": "chat.completion", "model": name, "usage": {"prompt_tokens": r["in"], "completion_tokens": r["out"]},
                              "choices": [{"index": 0, "finish_reason": "length" if r["cut"] else "stop", "message": {"role": "assistant", "content": r["text"]},
                                           "logprobs": {"content": r["tokens"]} if q.get("logprobs") else None}]})
    return H


def give_back() -> None:
    """Freed memory goes back to the system at once. Without this glibc kept 5 GB of it, the 8 GB of weights no longer fitted beside it in 16 GB, and they were read from the disk again and again."""
    try:
        c = ctypes.CDLL(None)
        for what, n in ((-8, 2), (-3, 2 << 20), (-1, 2 << 20)):                # M_ARENA_MAX, M_MMAP_THRESHOLD, M_TRIM_THRESHOLD
            c.mallopt(what, n)
    except (OSError, AttributeError, TypeError):                               # not glibc
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", type=Path, required=True, help="folder with the downloaded model")
    ap.add_argument("--name", default="patram")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--bits", type=int, choices=[8, 16], default=8, help="16 needs about 17 GB of memory")
    ap.add_argument("--template", type=Path, help="another chat template, such as vllm_patch/chat_template_trained.jinja")
    ap.add_argument("--eight", help="pattern of the layers that are kept in 8 bits")
    ap.add_argument("--no-reuse", action="store_true", help="take the picture in again for every question about it")
    ap.add_argument("--guess", type=int, default=31, help="tokens guessed ahead at most, 0 for none. The replies are the same")
    ap.add_argument("--pack-only", action="store_true", help="write the 8-bit file and end")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--log", type=Path, help="file for sizes and times, one line for each request")
    a = ap.parse_args()
    give_back()
    if a.threads:
        torch.set_num_threads(a.threads)
    t = time.time()
    reader = Reader(a.model.expanduser(), a.bits, a.template, a.eight, not a.no_reuse, a.guess)
    if a.pack_only:
        return
    print(f"READY after {time.time() - t:.0f} s: http://127.0.0.1:{a.port}/v1, model {a.name}, {a.bits} bits, {torch.get_num_threads()} threads, {'AMX' if AMX else 'no AMX'}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), handler(reader, a.name, a.log)).serve_forever()


if __name__ == "__main__":
    main()
