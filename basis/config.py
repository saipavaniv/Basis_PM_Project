"""Settings for Basis.

Everything configurable lives here and can be overridden with environment
variables (or a `.env` file in the project root). Nothing secret is ever
hard-coded: API keys are read from the environment only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def _load_dotenv() -> None:
    """Load PROJECT_ROOT/.env. Values in .env take precedence over the shell's environment, because
    on a shared machine variables like LLM_MODEL are often left over from other projects."""
    path = PROJECT_ROOT / ".env"
    if not path.exists():
        return
    try:
        from dotenv import dotenv_values
        values = dotenv_values(path)
    except ImportError:  # pragma: no cover - minimal parser when python-dotenv is missing
        values = {}
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip().removeprefix("export ").strip()] = v.strip().strip('"').strip("'")
    for k, v in values.items():
        if v not in (None, ""):
            os.environ[k] = v            # the project's .env wins over leftovers from other projects/shells


_load_dotenv()


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value in (None, "") and name.startswith("BASIS_"):
        value = os.environ.get("HINDSIGHT_" + name[6:])        # the project's former name
    return value if value not in (None, "") else default


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_env("BASIS_DATA_DIR", str(PROJECT_ROOT / "data"))))
    database_url: str | None = _env("BASIS_DATABASE_URL")
    apps_file: Path = field(default_factory=lambda: Path(_env("BASIS_APPS_FILE", str(PROJECT_ROOT / "config" / "apps.yaml"))))
    reports_dir: Path = field(default_factory=lambda: Path(_env("BASIS_REPORTS_DIR", str(PROJECT_ROOT / "reports"))))
    # Phase 6: the recipe the loop tunes, and where its lab notebook (results.tsv, recipes/) lives
    recipe_file: Path = field(default_factory=lambda: Path(_env("BASIS_RECIPE_FILE", str(PROJECT_ROOT / "config" / "recipe.yaml"))))
    research_dir: Path = field(default_factory=lambda: Path(_env("BASIS_RESEARCH_DIR", str(PROJECT_ROOT / "research"))))

    # --- API (Phase 7)
    secret_key: str | None = _env("BASIS_SECRET_KEY")    # signs session tokens; generated into data/.secret_key if unset
    public_url: str = (_env("BASIS_PUBLIC_URL", "http://127.0.0.1:3100") or "").rstrip("/")   # links in emails
    cors_origins: str = _env("BASIS_CORS_ORIGINS", "http://localhost:3100,http://127.0.0.1:3100,http://localhost:3000,http://127.0.0.1:3000") or ""

    # --- collection
    request_pause_s: float = float(_env("BASIS_REQUEST_PAUSE", "0.4"))
    page_size: int = int(_env("BASIS_PAGE_SIZE", "200"))
    max_retries: int = int(_env("BASIS_MAX_RETRIES", "5"))

    # --- LLM (used for naming issues and translating quotes)
    # provider: anthropic | openai | none
    llm_provider: str = _env("LLM_PROVIDER", "anthropic") or "anthropic"
    llm_model: str | None = _env("LLM_MODEL")
    anthropic_api_key: str | None = _env("ANTHROPIC_API_KEY")
    openai_api_key: str | None = _env("OPENAI_API_KEY")
    openai_base_url: str | None = _env("OPENAI_BASE_URL")
    # optional: "none" | "minimal" | "low" ... sent as reasoning_effort to OpenAI-compatible servers
    # (Gemini 2.5+/3 'think' before answering; low effort keeps naming fast and cheap)
    llm_reasoning_effort: str | None = _env("LLM_REASONING_EFFORT")
    llm_rpm: str | None = _env("LLM_RPM")          # max requests per minute (free tiers); Gemini defaults to 12

    # --- embeddings
    embedding_model: str = _env("EMBEDDING_MODEL", "intfloat/multilingual-e5-base") or "intfloat/multilingual-e5-base"
    embedding_batch_size: int = int(_env("EMBEDDING_BATCH_SIZE", "64"))
    embedding_device: str | None = _env("EMBEDDING_DEVICE")  # cpu | cuda | mps

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.reports_dir = Path(self.reports_dir)
        self.recipe_file = Path(self.recipe_file)
        self.research_dir = Path(self.research_dir)
        if not self.database_url:
            db_file = self.data_dir / "basis.db"
            legacy = self.data_dir / "hindsight.db"          # the project's former name
            if not db_file.exists() and legacy.exists():
                db_file = legacy
            self.database_url = f"sqlite:///{db_file.as_posix()}"

    # Derived folders -------------------------------------------------
    @property
    def snapshots_dir(self) -> Path:
        return self.data_dir / "snapshots"

    @property
    def embeddings_dir(self) -> Path:
        return self.data_dir / "embeddings"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.snapshots_dir, self.embeddings_dir, self.outputs_dir, self.reports_dir):
            p.mkdir(parents=True, exist_ok=True)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.ensure_dirs()
    return _settings


def set_settings(settings: Settings) -> Settings:
    """Replace the global settings (used by tests and notebooks)."""
    global _settings
    _settings = settings
    settings.ensure_dirs()
    return settings


def load_app_catalogue(path: Path | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read config/apps.yaml → (defaults, list of app dicts with defaults applied)."""
    path = Path(path or get_settings().apps_file)
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    defaults = raw.get("defaults", {}) or {}
    apps = []
    seen = set()
    for item in raw.get("apps", []) or []:
        if "key" not in item:
            raise ValueError(f"App entry without a key in {path}: {item}")
        if item["key"] in seen:
            raise ValueError(f"Duplicate app key '{item['key']}' in {path}")
        seen.add(item["key"])
        merged = {**defaults, **item}
        merged.setdefault("holdout", False)
        merged.setdefault("apple_id", None)
        merged.setdefault("play_id", None)
        apps.append(merged)
    return defaults, apps
