"""Ways to reach Patram. All share one method: run(list[Request]) -> list[Completion]."""
from __future__ import annotations

from .cache import Replay
from .openai_http import OpenAIBackend
from .witness import WithWitness


def make(kind: str, **kw):
    if kind == "openai":
        return OpenAIBackend(**kw)
    if kind == "transformers":
        from .hf_local import TransformersBackend
        return TransformersBackend(**kw)
    if kind == "simulated":
        from .simulated import SimulatedReader
        return SimulatedReader(**kw)
    raise ValueError(f"unknown backend {kind!r}: use openai, transformers or simulated")


__all__ = ["make", "Replay", "OpenAIBackend", "WithWitness"]
