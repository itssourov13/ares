"""
LLM Provider — LiteLLM-based multi-provider interface with model routing.

Architecture Source: 
- Hermes Agent: Provider-agnostic agent loop with 200+ model support
- Aider: Architect/Editor dual-model pattern
- LiteLLM: Unified interface for OpenAI, Anthropic, Google, Ollama, etc.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from ares.config.settings import LLMConfig
from ares.utils.logger import get_logger


@dataclass
class LLMResponse:
    """Response from an LLM call."""
    content: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)
    duration: float = 0.0
    finish_reason: str = "stop"


class LLMProvider:
    """
    Multi-provider LLM interface using LiteLLM.

    Supported providers: openai, anthropic, google, ollama, openrouter, custom
    Follows Hermes Agent's provider-agnostic pattern with Aider's model routing.
    """

    provider_name: str = "litellm"

    def __init__(self, config: LLMConfig):
        self._log = get_logger("ares.llm.provider")
        self.config = config
        self._client = None
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the LLM provider."""
        if self._initialized:
            return

        try:
            import litellm
            litellm.set_verbose = False

            # Configure based on provider
            if self.config.provider == "openai":
                self._client = litellm
                if self.config.api_key:
                    litellm.api_key = self.config.api_key
            elif self.config.provider == "anthropic":
                self._client = litellm
                if self.config.api_key:
                    litellm.api_key = self.config.api_key
            elif self.config.provider == "ollama":
                self._client = litellm
                if self.config.api_base:
                    litellm.api_base = self.config.api_base
            else:
                self._client = litellm
                if self.config.api_key:
                    litellm.api_key = self.config.api_key
                if self.config.api_base:
                    litellm.api_base = self.config.api_base

            self._initialized = True
            self._log.info(f"LLM provider initialized: {self.config.provider}/{self.config.model}")

        except ImportError:
            self._log.warning("litellm not installed. Install with: pip install ares-framework[ai]")
            self._initialized = False

    async def complete(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
    ) -> str:
        """Send a completion request to the LLM."""
        if not self._initialized:
            await self.initialize()

        if not self._initialized:
            self._log.warning("LLM not available, returning prompt as-is")
            return prompt

        import litellm

        start = time.time()
        try:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            response = await litellm.acompletion(
                model=f"{self.config.provider}/{self.config.model}" 
                    if "/" not in self.config.model 
                    else self.config.model,
                messages=messages,
                temperature=temperature or self.config.temperature,
                max_tokens=max_tokens or self.config.max_tokens,
                stop=stop,
                timeout=self.config.timeout,
                api_key=self.config.api_key or None,
                api_base=self.config.api_base or None,
            )

            duration = time.time() - start
            content = response.choices[0].message.content or ""

            self._log.debug(
                f"LLM call: {len(prompt)} chars → {len(content)} chars "
                f"({duration:.1f}s)"
            )

            return content

        except Exception as exc:
            duration = time.time() - start
            self._log.error(f"LLM call failed after {duration:.1f}s: {exc}")
            raise

    async def complete_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Request a JSON response from the LLM."""
        json_prompt = f"{prompt}\n\nRespond with valid JSON only. No markdown fences, no explanation."
        response = await self.complete(
            json_prompt,
            system_prompt=system_prompt or "You are a JSON response generator. Output ONLY valid JSON.",
            temperature=temperature,
        )

        # Clean response
        response = response.strip()
        if response.startswith("```json"):
            response = response[7:]
        if response.startswith("```"):
            response = response[3:]
        if response.endswith("```"):
            response = response[:-3]
        response = response.strip()

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            self._log.warning(f"Failed to parse JSON response: {response[:100]}...")
            return {"error": "Failed to parse JSON", "raw": response[:500]}

    async def stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream a completion response token by token."""
        if not self._initialized:
            await self.initialize()

        if not self._initialized:
            yield prompt
            return

        import litellm

        try:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            stream = await litellm.astream(
                model=f"{self.config.provider}/{self.config.model}",
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )

            async for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    yield content

        except Exception as exc:
            self._log.error(f"Stream error: {exc}")
            yield f"[Error: {exc}]"


class ModelRouter:
    """
    Aider-style model router — selects appropriate model for task type.

    Architect/Editor pattern:
    - Architect model: Powerful, slower, for planning and reasoning
    - Editor model: Faster, cheaper, for execution and data extraction
    """

    def __init__(self, architect: LLMProvider, editor: LLMProvider | None = None):
        self.architect = architect
        self.editor = editor or architect
        self._log = get_logger("ares.llm.router")

    async def plan(self, prompt: str, **kwargs: Any) -> str:
        """Use the architect model for planning/reasoning tasks."""
        return await self.architect.complete(
            prompt,
            system_prompt="You are a senior penetration testing strategist. "
                          "Plan carefully, think step by step, and explain your reasoning.",
            **kwargs,
        )

    async def execute(self, prompt: str, **kwargs: Any) -> str:
        """Use the editor model for execution/data extraction tasks."""
        return await self.editor.complete(
            prompt,
            system_prompt="You are a precise tool output parser. Extract data accurately.",
            temperature=0.0,
            **kwargs,
        )

    async def analyze(self, prompt: str, **kwargs: Any) -> str:
        """Use the architect model for deep analysis."""
        return await self.architect.complete(
            prompt,
            system_prompt="You are a security findings analyst. "
                          "Correlate evidence, identify patterns, and prioritize risks.",
            temperature=0.2,
            **kwargs,
        )

