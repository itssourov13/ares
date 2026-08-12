"""
Planner — LangGraph-inspired state machine for penetration testing workflows.

Architecture Source: LangGraph (state schema + reducer functions + conditional edges)
Pattern: TypedDict state with add-reducers, Send API for parallel execution
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from ares.llm.base import LLMInterface
from ares.tools.registry import ToolRegistry
from ares.utils.logger import get_logger


# =============================================================================
# State Schema — LangGraph-style TypedDict with reducers
# =============================================================================


class NodeStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class PlanningState:
    """The shared state object (LangGraph-style TypedDict equivalent).

    Fields with list types use add-reducers (Annotated[list, add])
    so parallel nodes merge instead of overwrite.
    """
    target: str = ""
    scope: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    discovered_hosts: list[str] = field(default_factory=list)
    discovered_subdomains: list[str] = field(default_factory=list)
    open_ports: list[dict[str, Any]] = field(default_factory=list)
    technologies: dict[str, list[str]] = field(default_factory=dict)
    endpoints: list[str] = field(default_factory=list)
    secrets: list[dict[str, Any]] = field(default_factory=list)
    vulnerabilities: list[dict[str, Any]] = field(default_factory=list)
    current_step: int = 0
    total_steps: int = 16
    status: str = "initialized"
    metadata: dict[str, Any] = field(default_factory=dict)


# =============================================================================
# Node Definition — LangGraph concept
# =============================================================================

class GraphNode:
    """A single node in the assessment workflow graph."""

    def __init__(
        self,
        name: str,
        executor: Callable,
        description: str = "",
        is_aggressive: bool = False,
        dependencies: list[str] | None = None,
        timeout: int = 300,
    ):
        self.name = name
        self.executor = executor
        self.description = description
        self.is_aggressive = is_aggressive
        self.dependencies = dependencies or []
        self.timeout = timeout


# =============================================================================
# Planner — LangGraph-style Orchestrator
# =============================================================================

class Planner:
    """
    LangGraph-inspired planner with:
    - TypedDict state schema with reducer functions
    - Nodes as Python functions
    - Conditional edges for dynamic routing
    - Send API for parallel execution
    - Checkpoint/restore capability
    """

    def __init__(
        self,
        llm: LLMInterface,
        tool_registry: ToolRegistry,
    ):
        self._log = get_logger("ares.agent.planner")
        self.llm = llm
        self.tools = tool_registry
        self._nodes: dict[str, GraphNode] = {}
        self._edges: dict[str, list[str]] = {}  # node -> [next nodes]
        self._conditional_edges: dict[str, Callable] = {}  # node -> router function
        self._state = PlanningState()

    # ------------------------------------------------------------------
    # Graph Construction (build the DAG)
    # ------------------------------------------------------------------

    def add_node(self, node: GraphNode) -> "Planner":
        """Add a node to the execution graph."""
        self._nodes[node.name] = node
        if node.name not in self._edges:
            self._edges[node.name] = []
        return self

    def add_edge(self, from_node: str, to_node: str) -> "Planner":
        """Add a directed edge between two nodes."""
        if from_node in self._edges:
            self._edges[from_node].append(to_node)
        else:
            self._edges[from_node] = [to_node]
        return self

    def add_conditional_edge(
        self, from_node: str, router: Callable
    ) -> "Planner":
        """
        Add a conditional edge with a router function.

        The router receives the current state and returns the name
        of the next node to execute (LangGraph conditional_edges pattern).
        """
        self._conditional_edges[from_node] = router
        return self

    def build_assessment_graph(self) -> "Planner":
        """
        Build the complete 16-stage assessment workflow as a DAG.

        This mirrors LangGraph's graph construction pattern.
        """
        from ares.assessment.stages import AssessmentStages

        stages = AssessmentStages(self.llm, self.tools)

        # Register all 16 stages as nodes
        for stage in stages.all():
            self.add_node(stage)

        # Sequential edges for main pipeline
        prev = None
        for name in stages.names:
            if prev:
                self.add_edge(prev, name)
            prev = name

        # Add parallel branches at subdomain + port scan
        self.add_edge("dns_enumeration", "subdomain_discovery")
        self.add_edge("subdomain_discovery", "http_probing")
        self.add_edge("port_scanning", "http_probing")

        # Conditional: skip directory fuzz if no HTTP
        self.add_conditional_edge(
            "http_probing",
            lambda s: "directory_discovery" if s.technologies.get("http") else "parameter_discovery"
        )

        return self

    # ------------------------------------------------------------------
    # Execution — Send API for Parallel Nodes
    # ------------------------------------------------------------------

    async def execute(
        self,
        target: str,
        state: PlanningState | None = None,
        start_node: str | None = None,
    ) -> PlanningState:
        """
        Execute the workflow graph from start_node.

        Implements LangGraph's Send API pattern for parallel execution:
        - Nodes with multiple outgoing edges can run in parallel
        - State merging via reducer functions
        """
        self._state = state or PlanningState(target=target)
        self._state.target = target

        # Determine entry point
        current = start_node or list(self._nodes.keys())[0] if self._nodes else ""
        visited = set()

        self._log.info(f"Starting planner execution from node '{current}'")

        while current and current not in visited:
            node = self._nodes.get(current)
            if not node:
                self._log.warning(f"Node '{current}' not found, stopping")
                break

            visited.add(current)
            self._state.current_step += 1

            # Check dependencies
            deps_met = all(
                dep in visited for dep in node.dependencies
            )
            if not deps_met:
                self._log.warning(f"Dependencies not met for '{current}', skipping")
                self._state.warnings.append(f"Skipped {current}: unmet dependencies")
                current = self._get_next_node(current)
                continue

            # LangGraph Send API: check for parallel fan-out
            next_nodes = self._edges.get(current, [])
            if len(next_nodes) > 1:
                # Parallel execution (Send API pattern)
                self._log.info(f"Parallel execution: {', '.join(next_nodes)}")
                results = await asyncio.gather(
                    *[
                        self._execute_node(n, self._state)
                        for n in next_nodes
                        if n in self._nodes
                    ],
                    return_exceptions=True,
                )
                # Merge results back into state
                for result in results:
                    if isinstance(result, PlanningState):
                        self._merge_state(result)
                # After parallel, check conditional edges
                current = self._resolve_next(current)
            else:
                # Sequential execution
                result_state = await self._execute_node(current, self._state)
                if result_state:
                    self._merge_state(result_state)
                current = self._resolve_next(current)

        self._state.status = "completed"
        self._log.info(
            f"Planner completed: {len(self._state.findings)} findings, "
            f"{len(self._state.vulnerabilities)} vulnerabilities"
        )
        return self._state

    async def _execute_node(
        self, node_name: str, state: PlanningState
    ) -> PlanningState | None:
        """Execute a single node (LangGraph node function pattern)."""
        node = self._nodes.get(node_name)
        if not node:
            return None

        self._log.info(f"Executing node: {node.name} — {node.description}")
        try:
            result = await asyncio.wait_for(
                node.executor(state),
                timeout=node.timeout,
            )
            if isinstance(result, PlanningState):
                return result
            # If executor returned a dict, merge it
            if isinstance(result, dict):
                merged = PlanningState(**{**state.__dict__, **result})
                return merged
            return state
        except asyncio.TimeoutError:
            self._log.warning(f"Node '{node_name}' timed out after {node.timeout}s")
            state.errors.append(f"{node_name}: timeout")
            return None
        except Exception as exc:
            self._log.error(f"Node '{node_name}' failed: {exc}")
            state.errors.append(f"{node_name}: {exc}")
            return None

    def _merge_state(self, new_state: PlanningState) -> None:
        """Merge a new state into the current state (LangGraph reducer)."""
        # Append-only reducers (Annotated[list, add] pattern)
        self._state.findings.extend(new_state.findings)
        self._state.errors.extend(new_state.errors)
        self._state.warnings.extend(new_state.warnings)
        self._state.discovered_hosts.extend(new_state.discovered_hosts)
        self._state.discovered_subdomains.extend(new_state.discovered_subdomains)
        self._state.open_ports.extend(new_state.open_ports)
        self._state.endpoints.extend(new_state.endpoints)
        self._state.secrets.extend(new_state.secrets)
        self._state.vulnerabilities.extend(new_state.vulnerabilities)

        # Merge technologies dict
        for tech, vals in new_state.technologies.items():
            if tech not in self._state.technologies:
                self._state.technologies[tech] = []
            self._state.technologies[tech].extend(
                v for v in vals if v not in self._state.technologies[tech]
            )

    def _resolve_next(self, current: str) -> str | None:
        """Resolve the next node, checking conditional edges first."""
        # Check for conditional edges (LangGraph conditional_edges)
        if current in self._conditional_edges:
            router = self._conditional_edges[current]
            try:
                next_node = router(self._state)
                if next_node and next_node in self._nodes:
                    return next_node
            except Exception as exc:
                self._log.warning(f"Conditional edge failed: {exc}")

        # Fall back to static edges
        next_nodes = self._edges.get(current, [])
        if next_nodes:
            return next_nodes[0]
        return None

    def _get_next_node(self, current: str) -> str | None:
        """Get the next node in sequence."""
        return self._resolve_next(current)
