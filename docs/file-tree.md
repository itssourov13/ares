##📁 File Tree
```
ares/
├── pyproject.toml                    # Package config, entry points, dependencies
├── README.md                         # Full documentation
├── LICENSE                           # MIT license
├── Makefile                          # Build, test, install commands
├── Dockerfile                        # Containerized deployment
├── .env.example                      # Environment template
├── .gitignore
├── CHANGELOG.md
├── docs/
│   ├── architecture.md              # Full architecture doc
│   ├── getting-started.md
│   ├── plugins.md
│   ├── workflows.md
│   └── api/
│       └── reference.md
├── examples/
│   ├── basic_scan.yaml
│   └── advanced_assessment.yaml
├── tests/
│   ├── conftest.py
│   ├── test_registry.py
│   ├── test_executor.py
│   ├── test_agent.py
│   ├── test_memory.py
│   ├── test_parser.py
│   └── test_reporting.py
└── src/
    └── ares/
        ├── __init__.py
        ├── config/
        │   ├── __init__.py
        │   ├── defaults.py
        │   └── settings.py
        ├── utils/
        │   ├── __init__.py
        │   ├── logger.py
        │   └── helpers.py
        ├── tools/
        │   ├── __init__.py
        │   ├── base.py
        │   ├── registry.py
        │   ├── network/
        │   │   ├── __init__.py
        │   │   ├── nmap.py
        │   │   ├── dnsx.py
        │   │   └── naabu.py
        │   ├── web/
        │   │   ├── __init__.py
        │   │   ├── httpx.py
        │   │   ├── ffuf.py
        │   │   ├── gobuster.py
        │   │   ├── dirsearch.py
        │   │   ├── nuclei.py
        │   │   ├── nikto.py
        │   │   ├── wafw00f.py
        │   │   ├── whatweb.py
        │   │   └── katana.py
        │   ├── recon/
        │   │   ├── __init__.py
        │   │   ├── subfinder.py
        │   │   ├── assetfinder.py
        │   │   ├── amass.py
        │   │   ├── gau.py
        │   │   └── waybackurls.py
        │   ├── exploit/
        │   │   ├── __init__.py
        │   │   ├── sqlmap.py
        │   │   └── git_dumper.py
        │   └── misc/
        │       ├── __init__.py
        │       ├── trufflehog.py
        │       ├── curl.py
        │       └── jq.py
        ├── parsers/
        │   ├── __init__.py
        │   ├── base.py
        │   ├── nmap_parser.py
        │   ├── nuclei_parser.py
        │   ├── sqlmap_parser.py
        │   └── generic_parser.py
        ├── executors/
        │   ├── __init__.py
        │   ├── base.py
        │   ├── local.py
        │   └── docker.py
        ├── agent/
        │   ├── __init__.py
        │   ├── core.py              # Hermes-style conversation loop
        │   ├── planner.py           # LangGraph-inspired state machine
        │   ├── orchestrator.py      # CrewAI-style role-based agents
        │   ├── architect.py         # Aider-style Architect/Editor
        │   └── workflow.py          # Claude Code Ask-Plan-Execute-Verify
        ├── memory/
        │   ├── __init__.py
        │   ├── base.py
        │   ├── store.py             # Hermes SQLite + CrewAI cognitive memory
        │   ├── vector.py            # ChromaDB vector store
        │   └── manager.py           # Memory manager (encode/consolidate/recall)
        ├── plugins/
        │   ├── __init__.py
        │   ├── base.py
        │   └── loader.py            # Hermes-style plugin discovery
        ├── models/
        │   ├── __init__.py
        │   ├── finding.py
        │   ├── target.py
        │   └── assessment.py
        ├── assessment/
        │   ├── __init__.py
        │   ├── workflow.py          # 16-stage assessment pipeline
        │   └── stages.py            # Individual stage implementations
        ├── reporting/
        │   ├── __init__.py
        │   ├── base.py
        │   ├── templates/
        │   │   ├── default.md.j2
        │   │   ├── executive.html.j2
        │   │   └── findings.json.j2
        │   ├── markdown.py
        │   ├── html.py
        │   ├── json_report.py
        │   └── pdf.py
        ├── ui/
        │   ├── __init__.py
        │   ├── cli.py               # Rich CLI (Hermes-style)
        │   ├── tui.py               # Textual TUI
        │   ├── prompts.py           # Interactive prompts
        │   ├── console.py           # Rich console config
        │   └── progress.py          # Progress bars
        └── llm/
            ├── __init__.py
            ├── base.py
            ├── provider.py          # LiteLLM multi-provider
            └── router.py            # Model router (Aider-style)


```
