"""Forced scoring: how likely is the failed batch number, given the picture, next to the number that was read?

OFF unless AUSHANK_FORCED=1, and not proven on Patram. Nothing in the app or in evaluate.py calls it yet.

The ordinary look asks "what do you read?" and keeps the doubt of each token. Here a complete answer is put into the model's mouth, once with the number
as read and once with the failed number, and the model says how probable each text is. The difference of the two log probabilities is the likelihood
ratio that the matcher otherwise has to estimate from a table of look-alikes. It may settle EE26A005 against EE26A008 without a person.

Three rules keep it honest:
  * The reading is made and stored before, without any list. This step never changes it. It only decides whether a person must look.
  * It can take a line off the list for a person. It can never say STOP, and it leaves alone every line that ``Decision.always`` sends to a person.
  * No answer, an odd answer or a server that cannot do it means: the line stays with the person.

TOKENS. EE26A005 and EE26A008 may split into different tokens, and a token may reach across the opening or the closing quote. So nothing is compared token by token.
The whole reply {"batch": "EE26A005"} is scored, from its first character to its last. The opening part is the same text for every candidate and cancels out; if a token
crosses its edge, the sum is still the probability of the same text. The closing quote counts: without it EE26A00 would always beat EE26A005.
One limit remains: a text can be cut into tokens in several ways, and only the tokenizer's own way is counted.

vLLM: POST /v1/chat/completions with ``continue_final_message: true``, ``add_generation_prompt: false`` and ``prompt_logprobs: 0`` (0 = only the tokens that
are there). Checked against the source of vLLM 0.30.0, the version that Patram's launcher pins: entrypoints/openai/chat_completion/protocol.py and sampling_params.py. The answer
holds ``prompt_logprobs``, one entry for each token of the prompt, the first one null, each a table from token number to logprob, rank and decoded_token. NOT YET RUN on
a vLLM server. These fields are vLLM's own; a hosted API may refuse or ignore them, and then ``available`` becomes False and no further call is made.
"""
from __future__ import annotations

import http.client
import json
import os
import urllib.error
from dataclasses import dataclass, replace

from . import codes
from .channel import align
from .match import CHECK, NO_MATCH, Decision

MARGIN = 5.0          # log odds by which the number as read must beat every failed number before a line is taken from the person. A guess: to be set on calibration pages


class Unsupported(RuntimeError):
    """This server or model cannot score a given text."""


def enabled() -> bool:
    return os.environ.get("AUSHANK_FORCED") == "1"


def question(row_hint: str) -> str:
    """No candidate stands in the question, so the question cannot suggest one."""
    return (f"Look only at the row for {row_hint}. What is printed in its batch number column? "
            'Copy it exactly as printed. Reply with JSON only, with the key batch.')


def reply(number: str) -> str:
    return json.dumps({"batch": number}, ensure_ascii=False)


def as_printed(raw: str, listed: str) -> str:
    """The failed number in the form of the number that was read. The list says EE26A008, the page shows EE-26/A005: then EE-26/A008 is compared with EE-26/A005,
    because a hyphen that is on the page must not count against the failed number."""
    raw = raw.strip()
    plain = "".join(ch for ch in raw if ch.isalnum())
    if len(plain.upper()) != len(plain):                          # a letter outside the alphabet of batch numbers
        return listed
    out, ops = [], [(o, x) for o, x, _ in align(listed, plain.upper())]
    for ch in raw:
        if not ch.isalnum():
            out.append(ch)
            continue
        while ops and ops[0][0] == "d":                           # characters that the reading lacks
            out.append(ops.pop(0)[1])
        o, x = ops.pop(0)
        out.append(ch if o == "=" else "" if o == "i" else x)
    return "".join(out + [x for _, x in ops])


# ---- the sum --------------------------------------------------------------------------------------
def tail_sum(tokens: list[tuple[str, float]], text: str) -> float:
    """Log probability of ``text`` at the very end of ``tokens``. The token that holds its first character counts whole."""
    got, total = "", 0.0
    for piece, lp in reversed(tokens):
        got, total = piece + got, total + lp
        if len(got) >= len(text):
            break
    if not got.endswith(text):
        raise Unsupported("the prompt does not end with the given answer")
    return total


def from_vllm(d: dict, text: str) -> float:
    """The sum over the given answer, from a reply of vLLM."""
    rows, ids = d.get("prompt_logprobs"), d.get("prompt_token_ids")
    if not rows:
        raise Unsupported("the server returned no prompt_logprobs")
    if ids and len(ids) != len(rows):
        raise Unsupported("token numbers and probabilities do not match")
    tokens: list[tuple[str, float]] = []
    for i in range(len(rows) - 1, 0, -1):                         # from the end, and no further than the answer: the picture alone has thousands of tokens
        row = rows[i]
        if row and len(row) > 1:                                  # alternatives came as well: only the token that is really there counts
            row = {k: v for k, v in row.items() if ids and str(k) == str(ids[i])}
        if not row or len(row) != 1:
            raise Unsupported("the token at one position is not known")
        x = next(iter(row.values()))
        if x.get("decoded_token") is None or x.get("logprob") is None:
            raise Unsupported("a token without text or probability")
        tokens.insert(0, (x["decoded_token"], float(x["logprob"])))
        if sum(len(t) for t, _ in tokens) >= len(text):
            break
    return tail_sum(tokens, text)


# ---- two routes -----------------------------------------------------------------------------------
class VLLM:
    """Through the OpenAI-compatible address that ``OpenAIBackend`` already knows."""

    def __init__(self, backend):
        self.b, self.available, self.why = backend, True, ""

    def body(self, image, prompt: str, answer: str) -> dict:
        return {"model": self.b.model, "temperature": 0.0, "max_tokens": 1, "seed": 0,       # one token must be asked for; it is thrown away
                "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": self.b.picture(image)}}, {"type": "text", "text": prompt}]},
                             {"role": "assistant", "content": answer}],
                "add_generation_prompt": False, "continue_final_message": True, "prompt_logprobs": 0, "return_token_ids": True, **self.b.extra}

    def score(self, image, prompt: str, answers: list[str]) -> list[float] | None:
        """One log probability for each answer. None: not available, all stays as it was."""
        out: list[float] = []
        for a in answers:
            if not self.available or getattr(self.b, "stop", ""):
                return None
            try:
                turn = getattr(self.b, "_turn", None)
                if turn:
                    turn()
                out.append(from_vllm(self.b._call("/chat/completions", self.body(image, prompt, a)), a))
            except Unsupported as e:
                self.available, self.why = False, str(e)
            except urllib.error.HTTPError as e:
                e.close()
                if e.code in (400, 404, 405, 415, 422, 501):      # refused for good. Any other error may pass, so only this line stays with the person
                    self.available, self.why = False, f"the server refused the request ({e.code})"
                return None
            except (OSError, ValueError, http.client.HTTPException):
                return None
        return out if self.available else None


class Local:
    """Through a Transformers model in this process: the page is taken in once, then only the tokens that differ are run for each answer."""

    def __init__(self, model, processor, template: str | None = None):
        self.model, self.proc, self.template, self.available, self.why = model, processor, template, True, ""

    def _inputs(self, image, prompt: str, answer: str) -> dict:
        content = [{"type": "image", "image": image}, {"type": "text", "text": prompt}]
        head = self.proc.apply_chat_template([{"role": "user", "content": content}], add_generation_prompt=True, tokenize=False, **({"chat_template": self.template} if self.template else {}))
        return dict(self.proc(text=[head + answer], images=[image], return_tensors="pt"))

    def score(self, image, prompt: str, answers: list[str]) -> list[float] | None:
        import torch
        from transformers import DynamicCache
        kind, place = next(p.dtype for p in self.model.parameters() if p.is_floating_point()), next(self.model.parameters()).device
        batches = [{k: v.to(place, kind) if v.is_floating_point() else v.to(place) for k, v in self._inputs(image, prompt, a).items()} for a in answers]
        ids = [b["input_ids"][0].tolist() for b in batches]
        shared = next((i for i, row in enumerate(zip(*ids)) if len(set(row)) > 1), min(map(len, ids)))
        shared = max(1, min(shared, min(map(len, ids)) - 1))
        types = batches[0].get("token_type_ids")
        out: list[float] = []
        with torch.inference_mode():
            whole = types is not None and bool(types[0, shared:].any())      # the answers part inside the picture: no sharing
            if not whole:
                cache = DynamicCache(config=self.model.config.get_text_config())
                first = {k: v[:, :shared] if k in ("input_ids", "attention_mask", "token_type_ids") else v for k, v in batches[0].items()}
                head = self.model(**first, past_key_values=cache, use_cache=True).logits[0]
            for b, row, a in zip(batches, ids, answers):
                if whole:
                    logits = self.model(**b).logits[0]
                else:
                    cache.crop(shared)
                    more = self.model(input_ids=b["input_ids"][:, shared:], attention_mask=b["attention_mask"], past_key_values=cache, use_cache=True,
                                      cache_position=torch.arange(shared, len(row), device=place)).logits[0]
                    logits = torch.cat([head, more])
                n, got = 0, ""
                while len(got) < len(a) and n < len(row) - 1:                # how many tokens at the end hold the answer
                    n += 1
                    got = self.proc.tokenizer.decode(row[-n:])
                if not got.endswith(a):
                    self.available, self.why = False, "the prompt does not end with the given answer"
                    return None
                at = torch.arange(len(row) - n, len(row), device=logits.device)
                lp = torch.log_softmax(logits[at - 1].float(), -1)
                out.append(float(lp[torch.arange(n), b["input_ids"][0, at].to(lp.device)].sum()))
        return out


# ---- what follows from it -------------------------------------------------------------------------
def ratios(scorer, image, row_hint: str, raw: str, listed: list[str]) -> dict[str, float] | None:
    """failed number -> how many times likelier (natural log) it is than the number as read. Below 0: the picture speaks for the reading."""
    same = codes.batch(raw)
    want = list(dict.fromkeys(c for c in listed if c != same))
    if not same or not want:
        return None
    got = scorer.score(image, question(row_hint), [reply(raw.strip())] + [reply(as_printed(raw, c)) for c in want])
    return None if got is None else {c: x - got[0] for c, x in zip(want, got[1:])}


def settle(d: Decision, ratio: dict[str, float] | None, margin: float = MARGIN) -> Decision:
    """The decision after forced scoring. Only a CHECK that hangs on doubtful characters can change, and only to "no match"."""
    if ratio is None or d.status != CHECK or d.always or not d.candidates:
        return d
    if d.close > len(d.candidates) or any(c.entry.code not in ratio for c in d.candidates):          # a failed number that nobody asked about
        return d
    if not all(x <= -margin for x in ratio.values()):              # said this way round, an answer that is no number clears nothing
        return d
    return replace(d, status=NO_MATCH, reasons=["a second question about the picture speaks clearly for the number as read and against every failed number close to it"])
