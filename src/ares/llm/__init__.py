"""LLM abstraction layer: provider-agnostic interface with offline fallback."""

from __future__ import annotations

from typing import Any

from ares.llm.base import HeuristicLLM, LLMInterface, parse_json_response
from ares.llm.provider import LLMProvider, LLMResponse, ModelRouter


def create_llm(settings: Any = None) -> LLMInterface:
    """Build the best available LLM backend for the given settings.

    Returns :class:`HeuristicLLM` (deterministic offline fallback) when
    no API key/base is configured or when the optional ``litellm``
    dependency is unavailable, so the pipeline stays fully functional
    without network access to an LLM provider.
    """
    config = (settings.llm if settings is not None else None) or None
    if config is None:
        from ares.config.settings import Settings

        config = Settings().llm
    if config.api_key or config.api_base:
        try:
            import litellm  # noqa: F401
        except ImportError:
            pass
        else:
            return LLMProvider(config)
    return HeuristicLLM()


__all__ = [
    "HeuristicLLM",
    "LLMInterface",
    "LLMProvider",
    "LLMResponse",
    "ModelRouter",
    "create_llm",
    "parse_json_response",
]


