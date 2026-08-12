# ARES Architecture

## Design Philosophy

ARES combines the strongest architectural patterns from the open-source AI
agent ecosystem into a single, production-grade penetration testing framework.
Every component is modular, replaceable, and independently testable.

## Layer Architecture

### Layer 1: User Interface
- **Hermes-style CLI**: Slash commands, natural language input
- **Rich Console**: Colorized output, progress bars, live logs
- **Questionary prompts**: Interactive confirmation gates

### Layer 2: Agent Core
- **Agent Loop** (Hermes): Synchronous conversation with tool dispatch
- **Planner** (LangGraph): State graph with conditional edges
- **Orchestrator** (CrewAI/AutoGen): Role-based multi-agent crew
- **Workflow** (Claude Code): Ask-Plan-Execute-Verify phases

### Layer 3: Memory
- **Encode** (CrewAI): Importance scoring, contradiction detection
- **Consolidate**: Deduplication, hierarchy organization
- **Recall** (Hermes): FTS5 full-text search + vector semantic search
- **Extract**: Pattern extraction from past sessions
- **Forget**: Purposeful decay to prevent context bloat

### Layer 4: Tools
- **Registry** (Hermes/Continue): Entry-point discovery, capability mapping
- **BaseTool**: Abstract interface with retry, streaming, timeout
- **Executors** (Open Interpreter): Secure command execution sandbox

### Layer 5: Plugins
- **Two-surface discovery** (Hermes): pip entry_points + directories
- **Hooks**: Assessment start/complete, finding pipeline

## Data Flow

1. User inputs task → CLI parses
2. AgentCore.analyze_task() → LLM understanding
3. Planner.create_plan() → LangGraph state graph
4. Orchestrator.kickoff() → CrewAI multi-agent execution
5. Each agent → ToolRegistry.select_best_tool() → Tool.execute()
6. Results → MemoryManager.store() → Vector + SQLite
7. Findings → MemoryManager.search() for correlation
8. Report generation → Markdown/HTML/JSON/PDF
