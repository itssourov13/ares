<div align="center">

# 🔥 ARES — Autonomous Recon & Exploitation System

**AI-Powered Offensive Penetration Testing Orchestration Framework**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue)](https://python.org)
[![GitHub Stars](https://img.shields.io/badge/Stars-★★★★★-gold)]()
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen)]()

> *"The strongest AI agent framework ideas, unified into one production-grade pentest orchestrator."*

---

[Architecture](#-architecture) • [Quick Start](#-quick-start) • [Workflow](#-ai-assessment-workflow) • [Configuration](#-configuration) • [Plugins](#-plugin-system) • [Reporting](#-reporting) • [Contributing](#-contributing)

</div>

---

## 🎯 Overview

**ARES** combines the strongest architectural patterns from the open-source AI agent ecosystem into a single, production-grade penetration testing framework. It behaves like an experienced security engineer — planning, executing, analyzing, and reporting web application security assessments.

### Architecture Origins

| Component | Inspired By | Pattern Used |
|-----------|------------|--------------|
| **Agent Loop** | [Hermes Agent](https://github.com/NousResearch/hermes-agent) | Synchronous conversation loop with tool dispatch, retry, fallback, compression |
| **Memory System** | [CrewAI](https://github.com/crewAIInc/crewAI) + [Hermes](https://github.com/NousResearch/hermes-agent) | Cognitive memory: encode, consolidate, recall, forget; JSON/SQLite + ChromaDB |
| **State Machine** | [LangGraph](https://github.com/langchain-ai/langgraph) | TypedDict state + reducer functions + conditional edges |
| **Planner/Editor** | [Aider](https://github.com/Aider-AI/aider) | Architect LLM plans → Editor LLM executes |
| **Multi-Agent** | [AutoGen](https://github.com/microsoft/autogen) / [CrewAI](https://github.com/crewAIInc/crewAI) | Role-based agents with delegation protocols |
| **Code Execution** | [Open Interpreter](https://github.com/openinterpreter/openinterpreter) | ThreadManager → Session → AgentControl hierarchy |
| **Workflow** | [Claude Code](https://docs.anthropic.com/en/docs/claude-code) | Ask → Plan → Execute → Verify loop |
| **Sandbox** | [OpenHands](https://github.com/All-Hands-AI/OpenHands) | Docker-sandboxed execution with CodeAct paradigm |
| **Plugin System** | [Hermes Agent](https://github.com/NousResearch/hermes-agent) | Entry-point based discovery + plugin directories |
| **Human-in-Loop** | [OpenClaw](https://github.com/openclaw/openclaw) | Confirmation gates before all active/disruptive actions |
| **Tool Registry** | [Continue](https://github.com/continuedev/continue) | MCP-style tool discovery with capability mapping |
| **Async Agents** | [Continue.dev](https://github.com/continuedev/continue) | Background PR-style agents for scheduled scans |

## 🏗️ Architecture

```
src/ares/
├── agent/          # Core agent loop, state machine (AgentState: IDLE → … → COMPLETED)
├── assessment/     # Orchestration: stages.py (stage specs) + workflow.py (executor)
├── llm/            # AI decision engine: stage analysis, correlation, summarization
├── tools/          # Tool registry + wrappers
│   ├── network/    #   nmap, naabu, dnsx
│   ├── recon/      #   subfinder, amass, assetfinder, gau, waybackurls
│   ├── web/        #   httpx, ffuf, gobuster, dirsearch, nuclei, nikto,
│   │               #   wafw00f, whatweb, katana
│   ├── exploit/    #   sqlmap, git-dumper
│   └── misc/       #   curl, jq, trufflehog
├── executors/      # Command execution backends (local/containerized)
├── memory/         # Memory backend: JSON file store (SQLite/ChromaDB-ready)
├── models/         # Typed data models (findings, targets, results)
├── parsers/        # Tool output parsers (nmap XML, JSON lines, plain text)
├── plugins/        # Entry-point based plugin system
├── reporting/      # Report generators + Jinja2 templates
│   └── templates/  #   default.md.j2, executive.html.j2, findings.json.j2
├── config/         # Defaults + settings loading (~/.ares/config/ares.yaml)
├── ui/             # CLI (ares / ares-scan) and interactive TUI
└── utils/          # Helpers (target extraction, URL normalization)
```

### Execution Model

1. **Plan** — the workflow resolves each assessment stage (`target_validation` → `report_generation`) against `STAGE_SPECS`, honoring dependencies and the `aggressive` flag.
2. **Reason** — the LLM decides *which tool to use and why* for each stage, outputting structured JSON.
3. **Execute** — the tool registry resolves the tool wrapper; commands are built with normalized targets (host vs. host:port vs. URL), run with timeouts, and captured as structured output.
4. **Analyze** — parsers + LLM extract findings; a bracket-aware JSON extractor guarantees reliable parsing, and deduplication keys findings by `(title, target)` or full identity tuple for untitled entries.
5. **Report** — findings are exported as `AssessmentResult` JSON and rendered to Markdown / HTML / JSON via templates.

## Quick Start

```
# Install
pip install -e .

# Run a standard assessment (interactive confirmation)
ares-scan http://127.0.0.1:8080

# Run without confirmation prompts (non-interactive/CI)
ares-scan http://127.0.0.1:8080 --yes

# Full aggressive assessment (adds secret detection, vuln scanning, exploitation)
ares-scan http://127.0.0.1:8080 --full
```

Each run writes:

```
~/.ares/
├── config/ares.yaml     # Your settings (LLM, execution, reporting)
├── reports/             # AssessmentResult JSON exports
└── logs/                # Run logs
```

## Docker

```
docker build -t ares .
docker run -it --rm \
  -v ~/.ares:/root/.ares \
  -v /var/run/docker.sock:/var/run/docker.sock \
  ares
```

## 🤖 AI Decision Engine

```
┌────────────────────────────────────────────────────┐
│ 🧠 REASONING                                       │
│                                                    │
│ Step:    Port Scanning                             │
│ Why:     Identify open ports and running services  │
│          to map the attack surface                 │
│ Tool:    naabu → nmap                              │
│ Why:     naabu is 10x faster than traditional      │
│          nmap for port discovery; nmap provides    │
│          superior service/version detection        │
│ Expected: Open ports list with service versions    │
│ Alternative: masscan (faster but less accurate)    │
│                                                    │
│ Proceed? [Y] Yes  [N] No  [V] View full plan       │
└────────────────────────────────────────────────────┘
```

Every stage is gated by an LLM decision: the model justifies tool choice and expected output, and (unless `--yes`) a human confirmation is required before execution. Outputs are then re-analyzed by the LLM into structured findings.

## 🧠 Memory System

| Memory Type | Backend | Retention | Purpose |
|---|---|---|---|
| Short-Term | ChromaDB (RAG) | Session | Current scan context |
| Long-Term | SQLite + FTS5 | Persistent | Cross-session knowledge |
| Entity Memory | ChromaDB (RAG) | Persistent | Targets, findings, credentials |

The default backend (`ares.memory.store.JSONMemoryStore`) persists `MemoryItem`s to a JSON file with keyword search, session/kind filtering, and importance-weighted ranking — zero-dependency and trivially swappable for the vector backends above.

## AI Assessment Workflow

Stages are defined declaratively in `STAGE_SPECS` with dependencies, tool lists, and timeouts:

| Stage | Purpose | Tools |
|---|---|---|
| `target_validation` | Validate target, resolve DNS, check reachability | httpx, nmap, curl |
| `technology_fingerprinting` | Identify web technologies, WAF, server stack | whatweb, wafw00f, httpx |
| `dns_enumeration` | DNS records, zone transfer checks | dnsx, nmap |
| `subdomain_discovery` | Passive + active subdomain enumeration | subfinder, amass, assetfinder |
| `http_probing` | Status codes, headers, live endpoints | httpx, nmap |
| `port_scanning` | Open ports + service versions | nmap, naabu |
| `directory_discovery` | Hidden dirs, files, backups | ffuf, gobuster, dirsearch |
| `parameter_discovery` | Parameters and fuzzing entry points | ffuf, katana |
| `javascript_analysis` | Endpoints and secrets in JS files | katana, httpx |
| `api_endpoint_discovery` | REST/GraphQL endpoint discovery | katana, httpx |
| `secret_detection` *(aggressive)* | Leaked credentials, tokens, keys | trufflehog, gau, waybackurls |
| `configuration_review` | Misconfigs, `.git` exposure, backups | nikto, curl |
| `vulnerability_scanning` *(aggressive)* | Template-based CVE detection | nuclei, nikto, sqlmap |
| `finding_correlation` | AI-powered dedup + correlation | — (LLM) |
| `risk_prioritization` | CVSS scoring + business impact | — (LLM) |
| `report_generation` | Export results + render reports | — (workflow) |

## Configuration

Configuration lives in `~/.ares/config/ares.yaml`:

```yaml
llm:
  provider: anthropic
  model: claude-sonnet-4-20250514
  temperature: 0.2

execution:
  timeout: 300
  rate_limit: 50
  concurrency: 10
  require_confirmation: true

memory:
  enabled: true
  vector_store: chroma
  top_k: 10

reporting:
  formats:
    - markdown
    - html
    - json
  include_executive_summary: true
```

## Plugin System

Plugins are discovered through the `ares.plugins` entry-point group and user plugin directories (`~/.ares/plugins/`). The default plugin is registered as `ares.plugins.default:DefaultPlugin`; custom plugins can extend tool registration and stage behavior without forking the core.

## 📊 Reporting

```
# List available formats
ares-report --list-formats

# Generate all configured formats from an assessment export
ares-report ~/.ares/reports/assessment_<session_id>.json

# Choose formats and output directory explicitly
ares-report -f markdown,html,json -o ./reports/ ~/.ares/reports/assessment_<session_id>.json

# Pick a template (default: "default"; per-format variant <template>.<ext>.j2 wins)
ares-report --template default ~/.ares/reports/assessment_<session_id>.json
```

Every assessment run automatically exports an `AssessmentResult` JSON file to `~/.ares/reports/<session_id>.json`, so reports can be regenerated at any time without re-running the scan.

Templates live in `src/ares/reporting/templates/` (`default.md.j2`, `executive.html.j2`, `findings.json.j2`); if a template is missing or empty, generators fall back to built-in inline rendering, so report generation never fails.

### Formats

| Format | Generator | Output |
|---|---|---|
| Markdown | `MarkdownReport` | `*.md` |
| HTML | `HTMLReport` | `*.html` |
| JSON | `JSONReport` | `*.json` (valid JSON, not Markdown) |
| PDF | `PDFReport` | `*.pdf` (requires `weasyprint`; degrades gracefully) |

## Report Structure

```
├── Executive Summary
├── Assessment Scope
├── Methodology
├── Key Findings (sorted by severity)
│   ├── Critical (CVSS 9.0-10.0)
│   ├── High (CVSS 7.0-8.9)
│   ├── Medium (CVSS 4.0-6.9)
│   ├── Low (CVSS 0.1-3.9)
│   └── Informational
├── Detailed Findings
│   ├── Title
│   ├── Severity
│   ├── CVSS Score
│   ├── Evidence
│   ├── Tool Used
│   ├── Target
│   ├── Description
│   ├── Risk & Impact
│   ├── Recommendation
│   └── References
├── Technical Details
├── Remediation Plan
└── Appendices
```

## 🧪 Development

```
# Install development dependencies
pip install -e ".[dev]"

# Run tests
pytest

# With coverage
pytest --cov=ares --cov-report=html

# Type checking
mypy src/ares

# Linting
ruff check src/ares
ruff format src/ares
```

The test suite (`tests/`) covers tool command building, LLM output parsing (balanced-array extraction, finding deduplication), template-based report rendering, the memory store, tool registry, and agent state machine.

## 🐳 Docker Support

```
FROM kalilinux/kali-rolling:latest

RUN apt-get update && apt-get install -y \
    python3 python3-pip python3-venv \
    nmap ffuf gobuster dirsearch nuclei sqlmap \
    nikto wafw00f whatweb subfinder amass dnsx \
    katana naabu trufflehog git curl jq \
    && apt-get clean

WORKDIR /app
COPY . .
RUN pip install -e .

ENTRYPOINT ["ares"]
```

## 📚 Documentation

Full documentation at https://ares.hackerai.co

- Getting Started — install, configure, and run your first assessment
- Architecture — components, execution model, extension points
- Plugin Development — build custom tools and stages
- Workflow Configuration — stage specs and YAML reference
- API Reference — `ares-scan`, `ares-report`, `ares-interactive`

## 🤝 Contributing

We welcome contributions! Please see `CONTRIBUTING.md` for guidelines.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

