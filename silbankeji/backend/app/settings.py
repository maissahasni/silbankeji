from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "backend" / "data" / "silbankeji.db"


class Settings(BaseSettings):
    database_url: str = f"sqlite:///{DEFAULT_DB.as_posix()}"
    demo_mode: bool = True
    demo_history: bool = True
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    # Which brain answers: auto (Claude if a key is set, else the built-in Darija rules), rules,
    # anthropic, or lmstudio (any local OpenAI-compatible server: LM Studio, Ollama, llama.cpp).
    llm_provider: str = "auto"
    # llm: the model leads and the rules are the safety net. hybrid: the rules answer what they
    # recognise instantly and the model handles everything else.
    agent_mode: str = "llm"
    lmstudio_base_url: str = "http://127.0.0.1:1234/v1"
    lmstudio_model: str = ""
    lmstudio_api_key: str = "lm-studio"
    lmstudio_timeout: int = 120
    lmstudio_temperature: float = 0.2
    lmstudio_max_tokens: int = 500
    lmstudio_tool_mode: str = "auto"  # auto | native | prompt

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env") if (REPO_ROOT / ".env").exists() else None,
        extra="ignore",
    )
