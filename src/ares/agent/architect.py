"""Planning agent — plan generation, validation, and budget control."""

from __future__ import annotations

from typing import Any

from ares.llm.base import LLMInterface
from ares.tools.registry import ToolRegistry
from ares.utils.logger import get_logger

MAX_PLAN_STEPS = 24
MAX_PLAN_STEP_DURATION = 120  # minutes


class PlanningAgent:
    """Generates and validates assessment plans.

    Architecture Source: Aider's architect/editor split — the architect
    reasons about *what* to do; executors handle *how*.
    """

    def __init__(
        self,
        llm: LLMInterface,
        tools: ToolRegistry | None = None,
        max_steps: int = MAX_PLAN_STEPS,
    ) -> None:
        self._log = get_logger("ares.agent.architect")
        self.llm = llm
        self.tools = tools
        self.max_steps = max_steps

    # ------------------------------------------------------------------
    # Plan generation
    # ------------------------------------------------------------------

    async def create_plan(self, target: str, full: bool = False) -> dict[str, Any]:
        """Generate a structured assessment plan for a target."""
        available = self._available_tools()
        prompt = self._build_prompt(target, full, available)
        raw = await self.llm.complete(prompt)
        plan = self._parse_plan(raw)
        plan = self._normalize_plan(plan, target)
        return plan

    def _build_prompt(self, target: str, full: bool, available: list[str]) -> str:
        mode = "comprehensive 16-stage" if full else "standard"
        return (
            "Create a penetration testing execution plan.\n\n"
            f"TARGET: {target}\n"
            f"MODE: {mode}\n"
            f"AVAILABLE TOOLS: {available}\n\n"
            "Respond in JSON only with keys: "
            "plan_name, estimated_duration_minutes, steps (list of "
            "{tool, target_arg, reasoning, is_aggressive}), "
            "fallback_strategy, success_criteria."
        )

    # ------------------------------------------------------------------
    # Plan validation & normalization
    # ------------------------------------------------------------------

    def _parse_plan(self, raw: str) -> dict[str, Any]:
        parsed = self._extract_json(raw)
        if not isinstance(parsed, dict):
            self._log.warning("Plan response was not a JSON object; using fallback plan")
            return self._fallback_plan()
        return parsed

    def _extract_json(self, text: str) -> Any:
        try:
            import json

            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Strip markdown fences and retry
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
        try:
            import json

            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None

    def _fallback_plan(self) -> dict[str, Any]:
        """Deterministic plan used when the LLM returns unusable output."""
        steps = [
            {
                "tool": "httpx",
                "target_arg": "{target}",
                "reasoning": "Fingerprint the target and detect technologies.",
                "is_aggressive": False,
            },
            {
                "tool": "nmap",
                "target_arg": "{target}",
                "reasoning": "Discover open ports and running services.",
                "is_aggressive": True,
            },
            {
                "tool": "ffuf",
                "target_arg": "{target}",
                "reasoning": "Enumerate directories and endpoints.",
                "is_aggressive": True,
            },
        ]
        return {
            "plan_name": "Fallback assessment plan",
            "estimated_duration_minutes": 20,
            "steps": steps,
            "fallback_strategy": "Deterministic plan used because LLM plan was unusable.",
            "success_criteria": "Findings collected from fingerprinting, port scan, and content discovery.",
        }

    def _normalize_plan(
        self, plan: dict[str, Any], target: str
    ) -> dict[str, Any]:
        """Validate structure and enforce budget and tool availability."""
        steps = plan.get("steps", [])
        if not isinstance(steps, list) or not steps:
            self._log.warning("Plan has no usable steps; using fallback")
            plan = self._fallback_plan()
            steps = plan.get("steps", [])

        errors = self.validate_plan(plan)
        for error in errors:
            self._log.warning(f"Plan validation: {error}")

        filtered: list[dict[str, Any]] = []
        for step in steps:
            if not isinstance(step, dict) or not step.get("tool"):
                continue
            tool_name = step["tool"]
            if self.tools is not None:
                tool = self.tools.get(tool_name)
                if tool is None:
                    self._log.debug(f"Dropping step for unavailable tool: {tool_name}")
                    continue
            step = dict(step)
            step.setdefault("target_arg", "{target}")
            step.setdefault("reasoning", "")
            step.setdefault("is_aggressive", False)
            filtered.append(step)

        plan["steps"] = filtered[: self.max_steps]
        plan["steps"] = self._substitute_target(plan["steps"], target)
        return plan

    @staticmethod
    def _substitute_target(
        steps: list[dict[str, Any]], target: str
    ) -> list[dict[str, Any]]:
        for step in steps:
            target_arg = step.get("target_arg", "{target}")
            if isinstance(target_arg, str):
                step["target_arg"] = target_arg.replace("{target}", target)
        return steps

    def validate_plan(self, plan: dict[str, Any]) -> list[str]:
        """Return a list of validation errors for a plan."""
        errors: list[str] = []
        steps = plan.get("steps", [])
        if not isinstance(steps, list):
            errors.append("steps is not a list")
            return errors
        if not steps:
            errors.append("plan contains no steps")
        if len(steps) > self.max_steps:
            errors.append(f"plan exceeds {self.max_steps} steps")
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                errors.append(f"step {i} is not an object")
                continue
            if not step.get("tool"):
                errors.append(f"step {i} missing 'tool'")
            duration = step.get("estimated_duration_minutes")
            if isinstance(duration, (int, float)) and duration > MAX_PLAN_STEP_DURATION:
                errors.append(f"step {i} duration exceeds budget")
        return errors

    def _available_tools(self) -> list[str]:
        if self.tools is None:
            return []
        return [t.name for t in self.tools.tools if t.installed]

