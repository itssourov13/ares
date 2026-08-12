"""Default configuration values for ARES framework."""

from __future__ import annotations

from pathlib import Path
from typing import Final

# =============================================================================
# Directory Layout
# =============================================================================

ARES_HOME: Final[Path] = Path.home() / ".ares"
WORKSPACE_DIR: Final[Path] = ARES_HOME / "workspaces"
CONFIG_DIR: Final[Path] = ARES_HOME / "config"
LOGS_DIR: Final[Path] = ARES_HOME / "logs"
MEMORY_DIR: Final[Path] = ARES_HOME / "memory"
PLUGINS_DIR: Final[Path] = ARES_HOME / "plugins"
REPORTS_DIR: Final[Path] = ARES_HOME / "reports"
CACHE_DIR: Final[Path] = ARES_HOME / "cache"
TEMPLATES_DIR: Final[Path] = ARES_HOME / "templates"

# =============================================================================
# Execution Defaults
# =============================================================================

DEFAULT_TIMEOUT: Final[int] = 300  # seconds
DEFAULT_RATE_LIMIT: Final[int] = 50  # requests per second
DEFAULT_CONCURRENCY: Final[int] = 10
DEFAULT_RETRIES: Final[int] = 3
DEFAULT_RETRY_DELAY: Final[float] = 2.0  # seconds
MAX_COMMAND_LENGTH: Final[int] = 4096
STREAM_BUFFER_SIZE: Final[int] = 8192

# =============================================================================
# AI / LLM Defaults
# =============================================================================

DEFAULT_LLM_MODEL: Final[str] = "gpt-4o"
DEFAULT_LLM_TEMPERATURE: Final[float] = 0.2
DEFAULT_LLM_MAX_TOKENS: Final[int] = 4096
DEFAULT_LLM_TIMEOUT: Final[int] = 120
MAX_REASONING_STEPS: Final[int] = 50
MEMORY_TOP_K: Final[int] = 10
VECTOR_DIMENSION: Final[int] = 768

# =============================================================================
# Assessment Defaults
# =============================================================================

MAX_SUBDOMAINS: Final[int] = 1000
MAX_DIRECTORIES: Final[int] = 5000
MAX_PORTS: Final[int] = 1000
MAX_PARAMETERS: Final[int] = 100
MAX_JS_FILES: Final[int] = 200
MAX_SECRET_SCAN_SIZE: Final[int] = 50_000_000  # 50 MB

# =============================================================================
# Plugins
# =============================================================================

PLUGIN_SEARCH_PATHS: Final[list[Path]] = [
    PLUGINS_DIR,
    Path("/usr/share/ares/plugins"),
]

# =============================================================================
# Logging
# =============================================================================

LOG_FORMAT: Final[str] = (
    "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s"
)
LOG_DATE_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S"
LOG_MAX_BYTES: Final[int] = 10 * 1024 * 1024  # 10 MB
LOG_BACKUP_COUNT: Final[int] = 5

# =============================================================================
# Reporting
# =============================================================================

REPORT_TEMPLATE_DIR: Final[Path] = Path(__file__).parent.parent / "reporting" / "templates"
COMPANY_NAME: Final[str] = "Client"
ASSESSOR_NAME: Final[str] = "ARES AI Security Agent"

# =============================================================================
# CVSS Scoring
# =============================================================================

CVSS_SEVERITY_THRESHOLDS: Final[dict[str, float]] = {
    "critical": 9.0,
    "high": 7.0,
    "medium": 4.0,
    "low": 0.1,
    "info": 0.0,
}

# =============================================================================
# Tool Detection
# =============================================================================

REQUIRED_TOOLS: Final[list[str]] = [
    "nmap",
    "curl",
    "jq",
    "python3",
]

OPTIONAL_TOOLS: Final[list[str]] = [
    "httpx",
    "ffuf",
    "gobuster",
    "dirsearch",
    "nuclei",
    "sqlmap",
    "nikto",
    "wafw00f",
    "whatweb",
    "subfinder",
    "assetfinder",
    "amass",
    "dnsx",
    "katana",
    "gau",
    "waybackurls",
    "naabu",
    "trufflehog",
    "git-dumper",
]

# =============================================================================
# Tool Install URLs (fallback detection)
# =============================================================================

TOOL_INSTALL_INFO: Final[dict[str, dict[str, str]]] = {
    "nmap": {
        "purpose": "Network discovery and port scanning",
        "apt": "sudo apt install -y nmap",
        "size": "~15 MB",
    },
    "httpx": {
        "purpose": "HTTP probing and response analysis",
        "go": "go install -v github.com/projectdiscovery/httpx/cmd/httpx@latest",
        "apt": "sudo apt install -y httpx",
        "size": "~25 MB",
    },
    "ffuf": {
        "purpose": "Web fuzzing and directory discovery",
        "go": "go install github.com/ffuf/ffuf/v2@latest",
        "apt": "sudo apt install -y ffuf",
        "size": "~15 MB",
    },
    "gobuster": {
        "purpose": "Directory/file/DNS busting",
        "apt": "sudo apt install -y gobuster",
        "size": "~15 MB",
    },
    "dirsearch": {
        "purpose": "Web path discovery",
        "pip": "pip install dirsearch",
        "size": "~5 MB",
    },
    "nuclei": {
        "purpose": "Template-based vulnerability scanning",
        "apt": "sudo apt install -y nuclei",
        "go": "go install -v github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest",
        "size": "~50 MB (plus templates, ~200 MB)",
    },
    "sqlmap": {
        "purpose": "SQL injection detection and exploitation",
        "apt": "sudo apt install -y sqlmap",
        "size": "~25 MB",
    },
    "nikto": {
        "purpose": "Web server vulnerability scanner",
        "apt": "sudo apt install -y nikto",
        "size": "~10 MB",
    },
    "subfinder": {
        "purpose": "Passive subdomain enumeration",
        "apt": "sudo apt install -y subfinder",
        "size": "~20 MB",
    },
    "amass": {
        "purpose": "Subdomain enumeration and OSINT",
        "apt": "sudo apt install -y amass",
        "size": "~50 MB",
    },
    "wafw00f": {
        "purpose": "WAF detection and fingerprinting",
        "pip": "pip install wafw00f",
        "size": "~2 MB",
    },
    "whatweb": {
        "purpose": "Web technology fingerprinting",
        "apt": "sudo apt install -y whatweb",
        "size": "~10 MB",
    },
    "dnsx": {
        "purpose": "DNS probing and resolution",
        "go": "go install -v github.com/projectdiscovery/dnsx/cmd/dnsx@latest",
        "size": "~20 MB",
    },
    "katana": {
        "purpose": "Web crawling and endpoint discovery",
        "go": "go install github.com/projectdiscovery/katana/cmd/katana@latest",
        "size": "~25 MB",
    },
    "naabu": {
        "purpose": "Fast port scanning",
        "apt": "sudo apt install -y naabu",
        "size": "~20 MB",
    },
    "trufflehog": {
        "purpose": "Secret/credential scanning",
        "pip": "pip install trufflehog",
        "size": "~10 MB",
    },
    "assetfinder": {
        "purpose": "Passive subdomain discovery",
        "go": "go install -v github.com/tomnomnom/assetfinder@latest",
        "size": "~5 MB",
    },
    "gau": {
        "purpose": "Historical URL harvesting from public archives",
        "go": "go install -v github.com/lc/gau/v2/cmd/gau@latest",
        "size": "~20 MB",
    },
    "waybackurls": {
        "purpose": "URL harvesting from the Wayback Machine",
        "go": "go install -v github.com/tomnomnom/waybackurls@latest",
        "size": "~5 MB",
    },
    "git-dumper": {
        "purpose": "Dump exposed .git repositories",
        "pip": "pip install git-dumper",
        "size": "~5 MB",
    },
    "curl": {
        "purpose": "HTTP requests and raw response inspection",
        "apt": "sudo apt install -y curl",
        "size": "~5 MB",
    },
    "jq": {
        "purpose": "JSON processing of scan output",
        "apt": "sudo apt install -y jq",
        "size": "~1 MB",
    },
    "python3": {
        "purpose": "Python runtime for scripts and modules",
        "apt": "sudo apt install -y python3",
        "size": "system",
    },
}

