"""Model router — Aider-style architect/editor routing.

Re-exports ModelRouter and the provider layer for a stable public API.
"""

from __future__ import annotations

from ares.llm.base import HeuristicLLM, LLMInterface, parse_json_response
from ares.llm.provider import LLMProvider, LLMResponse, ModelRouter


def build_router(llm: LLMInterface) -> ModelRouter:
    """Wrap any :class:`LLMInterface` in the architect/editor router.

    ``ModelRouter`` only depends on the ``complete()`` surface, so both
    remote providers and the offline :class:`HeuristicLLM` work here.
    """
    return ModelRouter(llm)


__all__ = [
    "HeuristicLLM",
    "LLMInterface",
    "LLMProvider",
    "LLMResponse",
    "ModelRouter",
    "build_router",
    "parse_json_response",
]


