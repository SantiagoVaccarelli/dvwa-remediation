"""Settings, read from the repo-root .env at startup (restart after editing it)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(PROJECT_ROOT / ".env"), extra="ignore")

    # OpenAI
    openai_api_key: str = ""
    llm_triage_model: str = "gpt-4o-mini"
    llm_fix_model: str = "gpt-4o"

    # GitHub: your fork of DVWA, e.g. "usuario/DVWA"
    github_token: str = ""
    github_repo: str = ""
    github_base_branch: str = "master"

    default_scan_path: str = "vulnerabilities/sqli/source/medium.php"
    rules_dir: Path = PROJECT_ROOT / "rules"
    workdir: Path = PROJECT_ROOT / "workdir"  # downloaded repos, one folder per run


settings = Settings()
