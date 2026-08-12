"""Application settings management with Pydantic."""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FilePath,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from ares.config.defaults import (
    ARES_HOME,
    DEFAULT_CONCURRENCY,
    DEFAULT_LLM_MAX_TOKENS,
    DEFAULT_LLM_MODEL,
    DEFAULT_LLM_TEMPERATURE,
    DEFAULT_RATE_LIMIT,
    DEFAULT_RETRIES,
    DEFAULT_TIMEOUT,
    LOGS_DIR,
    MEMORY_DIR,
    PLUGINS_DIR,
    REPORTS_DIR,
    WORKSPACE_DIR,
)


# =============================================================================
# Nested Configuration Models
# =============================================================================


class LLMConfig(BaseModel):
    """LLM provider configuration."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["openai", "anthropic", "google", "ollama", "openrouter", "custom"] = "openai"
    model: str = DEFAULT_LLM_MODEL
    api_key: str = ""
    api_base: str = ""
    temperature: float = DEFAULT_LLM_TEMPERATURE
    max_tokens: PositiveInt = DEFAULT_LLM_MAX_TOKENS
    timeout: PositiveInt = 120
    max_retries: PositiveInt = 3

    @field_validator("temperature")
    @classmethod
    def validate_temperature(cls, v: float) -> float:
        if not 0.0 <= v <= 2.0:
            raise ValueError("Temperature must be between 0.0 and 2.0")
        return v


class ExecutionConfig(BaseModel):
    """Command execution configuration."""

    model_config = ConfigDict(extra="forbid")

    timeout: PositiveInt = DEFAULT_TIMEOUT
    rate_limit: PositiveInt = DEFAULT_RATE_LIMIT
    concurrency: PositiveInt = DEFAULT_CONCURRENCY
    retries: PositiveInt = DEFAULT_RETRIES
    stream_output: bool = True
    require_confirmation: bool = True
    safe_mode: bool = True
    log_commands: bool = True
    working_directory: Path = Path.cwd()


class MemoryConfig(BaseModel):
    """Memory subsystem configuration."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    storage_path: Path = MEMORY_DIR
    vector_store: Literal["chroma", "memory"] = "chroma"
    top_k: PositiveInt = 10
    similarity_threshold: float = 0.6
    auto_prune: bool = True
    max_entries: PositiveInt = 10_000


class ToolConfig(BaseModel):
    """Security tool configuration."""

    model_config = ConfigDict(extra="forbid")

    auto_detect: bool = True
    auto_install: bool = False
    install_confirmation: bool = True
    tool_paths: dict[str, Path] = {}
    enabled_tools: list[str] = []
    disabled_tools: list[str] = []

    @field_validator("enabled_tools")
    @classmethod
    def validate_enabled_tools(cls, v: list[str]) -> list[str]:
        return list(set(v)) if v else v


class ReportingConfig(BaseModel):
    """Report generation configuration."""

    model_config = ConfigDict(extra="forbid")

    output_dir: Path = REPORTS_DIR
    formats: list[Literal["markdown", "html", "json", "pdf"]] = ["markdown", "json"]
    include_executive_summary: bool = True
    include_remediation: bool = True
    include_raw_findings: bool = False
    company_name: str = "Client"
    assessor_name: str = "ARES AI Security Agent"
    template: str = "default"


class PluginConfig(BaseModel):
    """Plugin system configuration."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    plugin_dirs: list[Path] = [PLUGINS_DIR]
    auto_load: bool = True
    safe_plugins_only: bool = True


class WorkspaceConfig(BaseModel):
    """Workspace configuration."""

    model_config = ConfigDict(extra="forbid")

    workspace_dir: Path = WORKSPACE_DIR
    current: str = "default"
    auto_save: bool = True
    history_limit: PositiveInt = 100


# =============================================================================
# Main Settings
# =============================================================================


class Settings(BaseSettings):
    """Master settings for ARES framework.

    Loaded from environment variables and config files.
    Environment variables prefixed with ARES_ override file settings.
    """

    model_config = SettingsConfigDict(
        env_prefix="ARES_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
        frozen=False,
        arbitrary_types_allowed=True,
    )

    # Core paths
    ares_home: Path = ARES_HOME
    logs_dir: Path = LOGS_DIR
    debug: bool = Field(default=False, description="Enable debug logging")
    verbose: bool = Field(default=False, description="Enable verbose output")

    # Nested configs
    llm: LLMConfig = LLMConfig()
    execution: ExecutionConfig = ExecutionConfig()
    memory: MemoryConfig = MemoryConfig()
    tool: ToolConfig = ToolConfig()
    reporting: ReportingConfig = ReportingConfig()
    plugin: PluginConfig = PluginConfig()
    workspace: WorkspaceConfig = WorkspaceConfig()

    # Assessment defaults
    target_scope: list[str] = Field(default_factory=list, description="Allowed target scope")
    max_duration_minutes: PositiveInt = 120
    auto_proceed: bool = False

    # Class-level config path
    config_path: ClassVar[Path] = ARES_HOME / "config" / "ares.yaml"

    @model_validator(mode="after")
    def _create_directories(self) -> "Settings":
        """Ensure all required directories exist."""
        directories = [
            self.ares_home,
            self.logs_dir,
            self.memory.storage_path,
            self.reporting.output_dir,
            self.workspace.workspace_dir,
            self.config_path.parent,
        ]
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
        return self

    def model_dump_safe(self) -> dict[str, Any]:
        """Dump settings with sensitive fields redacted."""
        data = self.model_dump()
        # Redact API keys
        if "llm" in data and "api_key" in data["llm"]:
            key = data["llm"]["api_key"]
            if key:
                data["llm"]["api_key"] = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else "***"
        return data

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        """Load settings from file, falling back to environment."""
        from ares.utils.logger import get_logger

        logger = get_logger(__name__)

        settings_path = path or cls.config_path
        if settings_path.exists():
            import yaml

            try:
                with open(settings_path) as f:
                    data = yaml.safe_load(f)
                if data:
                    logger.info(f"Loaded settings from {settings_path}")
                    return cls(**data)
            except Exception as exc:
                logger.warning(f"Failed to load {settings_path}: {exc}")

        logger.info("Using default settings (no config file found)")
        return cls()

    def save(self, path: Path | None = None) -> None:
        """Save current settings to file."""
        import yaml

        settings_path = path or self.config_path
        settings_path.parent.mkdir(parents=True, exist_ok=True)

        data = self.model_dump(exclude={"llm": {"api_key"}})
        with open(settings_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

        from ares.utils.logger import get_logger

        get_logger(__name__).info(f"Settings saved to {settings_path}")


# Global singleton
settings: Settings = Settings()
