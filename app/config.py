from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "Arcwise AI Lab"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./learning_lab.db")
    llm_provider: str = os.getenv("LLM_PROVIDER", "local").lower()
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5.6-luna")
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "10"))

    @property
    def use_openai(self) -> bool:
        return self.llm_provider == "openai" and bool(self.openai_api_key)


settings = Settings()

