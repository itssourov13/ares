"""
Orchestrator — CrewAI-style role-based multi-agent system.

Architecture Source: CrewAI (role/goal/backstory agents) + AutoGen (multi-agent delegation)
Pattern: Role-based agents with delegation protocol, human-in-the-loop gates
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from ares.llm.base import LLMInterface
from ares.memory.manager import MemoryManager
from ares.tools.base import ToolResult
from ares.tools.registry import ToolRegistry
from ares.utils.logger import get_logger


class AgentRole(Enum):
    """Role definitions for the multi-agent crew."""
    ORCHESTRATOR = "orchestrator"       # Manager agent (plans, delegates)
    RECONNAISSANCE = "reconnaissance"   # Information gathering
    VULNERABILITY = "vulnerability"     # Vulnerability detection
    EXPLOITATION = "exploitation"       # Active exploitation
    ANALYST = "analyst"                 # Data correlation and analysis
    REPORTER = "reporter"               # Report generation


@dataclass
class AgentProfile:
    """CrewAI-style agent profile with role, goal, and backstory."""
    role: AgentRole
    name: str
    goal: str
    backstory: str
    tools: list[str] = field(default_factory=list)
    allow_delegation: bool = True
    max_iterations: int = 20
    verbose: bool = True


@dataclass
class Task:
    """A single task for an agent to perform."""
    id: str
    description: str
    assigned_to: AgentRole
    depends_on: list[str] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    expected_output: str = ""
    completed: bool = False
    result: Any = None
    error: str | None = None


@dataclass
class CrewContext:
    """Shared context across all agents in the crew."""
    target: str
    session_id: str
    tasks: dict[str, Task] = field(default_factory=dict)
    findings: list[dict[str, Any]] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    human_approval_required: bool = True


# =============================================================================
# Agent Profiles — CrewAI-style role definitions
# =============================================================================

AGENT_PROFILES = {
    AgentRole.ORCHESTRATOR: AgentProfile(
        role=AgentRole.ORCHESTRATOR,
        name="Aegis",
        goal="Orchestrate the penetration testing workflow efficiently and safely",
        backstory="""You are an experienced security assessment coordinator with 15 years 
        of penetration testing experience. You excel at planning, delegating, and 
        ensuring comprehensive coverage while maintaining safety standards.""",
        tools=[],
        allow_delegation=True,
    ),
    AgentRole.RECONNAISSANCE: AgentProfile(
        role=AgentRole.RECONNAISSANCE,
        name="Echo",
        goal="Discover all attack surface information about the target",
        backstory="""You are a reconnaissance specialist. Your expertise is in finding 
        every possible entry point — subdomains, IPs, technologies, endpoints, 
        hidden paths. You leave no stone unturned.""",
        tools=["subfinder", "amass", "assetfinder", "dnsx", "httpx", "naabu", "nmap"],
        allow_delegation=False,
    ),
    AgentRole.VULNERABILITY: AgentProfile(
        role=AgentRole.VULNERABILITY,
        name="Sentry",
        goal="Identify and verify security vulnerabilities in the target",
        backstory="""You are a vulnerability assessment expert. You have deep knowledge 
        of web application vulnerabilities, misconfigurations, and CVEs. You use 
        automated scanners and manual reasoning to find flaws.""",
        tools=["nuclei", "nikto", "wafw00f", "whatweb", "ffuf"],
        allow_delegation=False,
    ),
    AgentRole.EXPLOITATION: AgentProfile(
        role=AgentRole.EXPLOITATION,
        name="Razor",
        goal="Safely validate vulnerabilities through controlled exploitation",
        backstory="""You are an exploitation specialist. You verify vulnerabilities by 
        safely demonstrating impact. You ALWAYS require human confirmation before 
        any active exploitation attempt.""",
        tools=["sqlmap", "curl"],
        allow_delegation=False,
    ),
    AgentRole.ANALYST: AgentProfile(
        role=AgentRole.ANALYST,
        name="Oracle",
        goal="Correlate findings, remove duplicates, and prioritize risks",
        backstory="""You are a security analyst who excels at connecting the dots. You 
        correlate findings from multiple sources, remove false positives, 
        and prioritize real risks by business impact.""",
        tools=[],
        allow_delegation=False,
    ),
    AgentRole.REPORTER: AgentProfile(
        role=AgentRole.REPORTER,
        name="Quill",
        goal="Generate comprehensive, professional security assessment reports",
        backstory="""You are a technical writer specializing in security reports. You 
        transform technical findings into clear, actionable reports for both 
        technical teams and executive stakeholders.""",
        tools=[],
        allow_delegation=False,
    ),
}


class Orchestrator:
    """
    Multi-agent orchestrator — CrewAI/AutoGen fusion.

    CrewAI patterns:
    - Role-based agents with goal/backstory
    - Task assignment and delegation
    - Sequential and hierarchical processes

    AutoGen patterns:
    - ConversableAgent with auto-reply
    - Multi-agent delegation protocol
    - Human-in-the-loop feedback
    """

    def __init__(
        self,
        llm: LLMInterface,
        tool_registry: ToolRegistry,
        memory: MemoryManager,
    ):
        self._log = get_logger("ares.agent.orchestrator")
        self.llm = llm
        self.tools = tool_registry
        self.memory = memory
        self.context = CrewContext(
            target="",
            session_id=f"crew_{int(time.time())}",
        )
        self.agents: dict[AgentRole, AgentProfile] = {}
        self._task_id_counter = 0

    # ------------------------------------------------------------------
    # Crew Assembly
    # ------------------------------------------------------------------

    def assemble_crew(self, roles: list[AgentRole] | None = None) -> "Orchestrator":
        """Assemble a crew of AI agents (CrewAI pattern)."""
        roles = roles or list(AgentRole)
        for role in roles:
            if role in AGENT_PROFILES:
                self.agents[role] = AGENT_PROFILES[role]
                self._log.debug(f"Agent '{role.value}' added to crew")
        self._log.info(f"Crew assembled with {len(self.agents)} agents")
        return self

    # ------------------------------------------------------------------
    # Task Management
    # ------------------------------------------------------------------

    def create_task(
        self,
        description: str,
        assigned_to: AgentRole,
        depends_on: list[str] | None = None,
        context: dict[str, Any] | None = None,
        expected_output: str = "",
    ) -> Task:
        """Create a task for an agent (CrewAI task pattern)."""
        self._task_id_counter += 1
        task = Task(
            id=f"task_{self._task_id_counter}",
            description=description,
            assigned_to=assigned_to,
            depends_on=depends_on or [],
            context=context or {},
            expected_output=expected_output,
        )
        self.context.tasks[task.id] = task
        return task

    # ------------------------------------------------------------------
    # Main Execution — CrewAI Kickoff
    # ------------------------------------------------------------------

    async def kickoff(
        self,
        target: str,
        plan: dict[str, Any] | None = None,
    ) -> CrewContext:
        """
        Execute the crew mission (CrewAI's crew.kickoff() pattern).

        1. Orchestrator creates a plan
        2. Tasks are assigned to specialist agents
        3. Agents execute with AutoGen-style delegation
        4. Results flow back to orchestrator
        5. Analyst correlates findings
        6. Reporter generates output
        """
        self.context = CrewContext(
            target=target,
            session_id=f"crew_{int(time.time())}",
        )

        self._log.info(f"🚀 Crew mission started | target={target}")

        # Phase 1: Orchestrator plans
        orchestration_plan = await self._orchestrator_plan(target, plan)

        # Phase 2: Create tasks from plan
        tasks = self._create_tasks_from_plan(orchestration_plan)

        # Phase 3: Execute tasks (respecting dependencies)
        for task in self._topological_sort(tasks):
            executed = await self._execute_task(task)
            if executed.error:
                self._log.warning(f"Task {task.id} failed: {executed.error}")

        # Phase 4: Analyst correlates
        await self._analyze_findings()

        # Phase 5: Generate report
        await self._generate_report()

        self._log.info(
            f"🏁 Crew mission completed | "
            f"tasks={len(self.context.tasks)} | "
            f"findings={len(self.context.findings)}"
        )
        return self.context

    async def _orchestrator_plan(
        self, target: str, plan: dict[str, Any] | None
    ) -> dict[str, Any]:
        """Orchestrator agent plans the mission (CrewAI manager pattern)."""
        if plan:
            return plan

        profile = self.agents.get(AgentRole.ORCHESTRATOR)
        profile_info = f"Role: {profile.name}. Goal: {profile.goal}" if profile else "Orchestrator"

        prompt = f"""As the {profile_info}, create a penetration testing plan for {target}.

Available specialist agents:
{json.dumps({r.value: {"goal": p.goal, "tools": p.tools} for r, p in self.agents.items()}, indent=2)}

Create a plan with tasks assigned to specialist agents.
Each task should specify what tool to use and what to expect.

Respond in JSON:
{{
    "plan_name": "Mission plan name",
    "tasks": [
        {{
            "description": "what to do",
            "assigned_to": "reconnaissance/vulnerability/exploitation/analyst/reporter",
            "tool": "tool_name",
            "expected_output": "what we expect to find",
            "depends_on": []
        }}
    ]
}}"""

        response = await self.llm.complete(prompt, temperature=0.2)
        return self._parse_json(response, {"tasks": []})

    def _create_tasks_from_plan(
        self, plan: dict[str, Any]
    ) -> list[Task]:
        """Convert a plan into Task objects."""
        tasks = []
        role_map = {
            "reconnaissance": AgentRole.RECONNAISSANCE,
            "vulnerability": AgentRole.VULNERABILITY,
            "exploitation": AgentRole.EXPLOITATION,
            "analyst": AgentRole.ANALYST,
            "reporter": AgentRole.REPORTER,
        }
        for task_def in plan.get("tasks", []):
            role_str = task_def.get("assigned_to", "reconnaissance")
            role = role_map.get(role_str, AgentRole.RECONNAISSANCE)

            task = self.create_task(
                description=task_def.get("description", ""),
                assigned_to=role,
                depends_on=task_def.get("depends_on", []),
                expected_output=task_def.get("expected_output", ""),
            )
            task.context["tool"] = task_def.get("tool", "")
            tasks.append(task)

        return tasks

    async def _execute_task(self, task: Task) -> Task:
        """Execute a single task using the assigned agent (AutoGen delegation)."""
        agent = self.agents.get(task.assigned_to)
        if not agent:
            task.error = f"No agent for role {task.assigned_to}"
            task.completed = True
            return task

        self._log.info(f"Agent '{agent.name}' executing task: {task.description[:60]}...")

        # Check for human approval (CrewAI human-in-the-loop)
        if task.assigned_to == AgentRole.EXPLOITATION and self.context.human_approval_required:
            from ares.ui.prompts import confirm_exploitation
            approved = await confirm_exploitation(task.description)
            if not approved:
                task.error = "Human rejected exploitation task"
                task.completed = True
                return task

        # Execute with assigned tool
        tool_name = task.context.get("tool", "")
        if tool_name:
            tool = self.tools.get(tool_name)
            if tool and tool.installed:
                try:
                    result = await tool.execute(self.context.target)
                    task.result = {
                        "success": result.success,
                        "output": result.stdout[:2000],
                        "findings": result.parsed_data or [],
                    }
                except Exception as exc:
                    task.error = str(exc)
            else:
                task.error = f"Tool '{tool_name}' not available"

        # AI analysis of results
        if task.result:
            findings = await self._extract_findings(task, task.result)
            self.context.findings.extend(findings)

        task.completed = True
        return task

    async def _extract_findings(
        self, task: Task, result: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Use AI to extract structured findings from task results."""
        output = result.get("output", "")
        if not output:
            return []

        prompt = f"""Extract security findings from this {task.assigned_to.value} task.

TASK: {task.description}
OUTPUT: {output[:2000]}

Extract findings as JSON list:
[{{"title": "", "severity": "critical/high/medium/low/info", "evidence": "", "type": ""}}]"""

        response = await self.llm.complete(prompt, temperature=0.0, max_tokens=1000)
        return self._parse_json(response, [])

    async def _analyze_findings(self) -> None:
        """Analyst agent correlates and prioritizes findings (CrewAI context)."""
        if not self.context.findings:
            return

        analyst = self.agents.get(AgentRole.ANALYST)

        prompt = f"""As {analyst.name}, analyze these findings for {self.context.target}.

FINDINGS:
{json.dumps(self.context.findings, indent=2)}

1. Remove duplicates (same finding from different tools)
2. Correlate related findings
3. Prioritize by severity
4. Assign CVSS-like scores

Return JSON:
{{
    "correlated_findings": [...],
    "duplicates_removed": 0,
    "top_risks": ["risk1", "risk2"]
}}"""

        response = await self.llm.complete(prompt, temperature=0.1)
        analysis = self._parse_json(response, {})

        if "correlated_findings" in analysis:
            self.context.findings = analysis["correlated_findings"]

        self.context.artifacts["analysis"] = analysis

    async def _generate_report(self) -> None:
        """Reporter agent generates final output."""
        reporter = self.agents.get(AgentRole.REPORTER)

        prompt = f"""As {reporter.name}, generate an executive summary.

TARGET: {self.context.target}
FINDINGS COUNT: {len(self.context.findings)}
TASKS COMPLETED: {len([t for t in self.context.tasks.values() if t.completed])}

Write a concise security assessment summary."""

        summary = await self.llm.complete(prompt, temperature=0.3)
        self.context.artifacts["executive_summary"] = summary
        self._log.info(f"📄 Report summary generated")

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def _topological_sort(self, tasks: list[Task]) -> list[Task]:
        """Topological sort by dependencies."""
        task_map = {t.id: t for t in tasks}
        visited = set()
        result = []

        def visit(task_id: str) -> None:
            if task_id in visited:
                return
            visited.add(task_id)
            task = task_map.get(task_id)
            if task:
                for dep in task.depends_on:
                    visit(dep)
                result.append(task)

        for task in tasks:
            visit(task.id)

        return result

    def _parse_json(self, text: str, default: Any) -> Any:
        """Parse JSON with error handling (shared utility)."""
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            return default
