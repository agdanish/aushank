"""Patram through Transformers, one request at a time. Slower than vLLM; needs no Docker.

NOT YET RUN against the released weights, which are gated. Before relying on it, compare the message
format here with examples/hf_examples.py inside the model repository and follow that file wherever
the two differ. scripts/day0_probe.py is the first thing to run.
"""
from __future__ import annotations

import os
import threading
import time

from ..schema import Completion, Request, Token

MODEL_ID = "bharatgenai/Patram1.5-7B"


class TransformersBackend:
    def __init__(self, model_id: str | None = None, revision: str | None = None, precision: str | None = None):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.torch, self.lock = torch, threading.Lock()
        self.model_id = model_id or os.environ.get("PATRAM_MODEL", MODEL_ID)
        self.revision = revision or os.environ.get("PATRAM_REVISION")
        self.precision = precision or os.environ.get("PATRAM_PRECISION", "bf16")
        kw = dict(trust_remote_code=True, revision=self.revision, token=os.environ.get("HF_TOKEN"))
        half = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.get_device_capability()[0] >= 8 else torch.float16          # a T4 has no bf16 of its own
        self.processor = AutoProcessor.from_pretrained(self.model_id, **kw)
        if self.precision in ("4bit", "8bit"):
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=self.precision == "4bit", load_in_8bit=self.precision == "8bit",
                                                           bnb_4bit_compute_dtype=half)
        self.model = AutoModelForImageTextToText.from_pretrained(self.model_id, dtype=half, device_map="auto", **kw).eval()

    @property
    def identity(self) -> str:
        return f"transformers:{self.model_id}@{self.revision or 'unpinned'}:{self.precision}"

    def _one(self, r: Request) -> Completion:
        torch, t, img, p = self.torch, time.perf_counter(), r.pixels().convert("RGB"), r.params
        msgs = [{"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": r.prompt}]}]
        text = self.processor.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        batch = self.processor(text=[text], images=[img], return_tensors="pt").to(self.model.device)
        with torch.inference_mode():
            out = self.model.generate(**batch, max_new_tokens=p.max_tokens, do_sample=False, repetition_penalty=1.0,
                                      return_dict_in_generate=True, output_scores=p.logprobs)
        n = batch["input_ids"].shape[1]
        new, tok, tokens = out.sequences[0, n:], self.processor.tokenizer, None
        if p.logprobs:
            tokens = []
            for step, i in zip(out.scores, new.tolist()):
                if i in tok.all_special_ids:
                    continue
                lp = torch.log_softmax(step[0].float(), -1)
                top = []
                if p.top > 1:
                    v, j = lp.topk(p.top)
                    top = [(tok.decode([a]), float(b)) for a, b in zip(j.tolist(), v.tolist())]
                tokens.append(Token(tok.decode([i]), float(lp[i]), top))
        return Completion(tok.decode(new, skip_special_tokens=True), tokens, n, int(new.numel()), time.perf_counter() - t,
                          truncated=int(new.numel()) >= p.max_tokens)

    def each(self, requests):
        """One after the other, each answer given out at once, so that a run that is stopped keeps what it has."""
        for i, r in enumerate(requests):
            with self.lock:                                      # one card, one request at a time, whoever asks
                try:
                    c = self._one(r)
                except Exception as e:                           # noqa: BLE001  one bad page must not end a long run
                    c = Completion("", error=f"{type(e).__name__}: {e}", final="out of memory" in str(e).lower())
            yield i, c

    def run(self, requests: list[Request]) -> list[Completion]:
        return [c for _, c in self.each(requests)]
