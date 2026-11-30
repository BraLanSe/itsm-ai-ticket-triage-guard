"""Centralized runtime settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _default_kb_dir() -> Path:
    """Resolve the default knowledge_base directory relative to the repository root."""
    env_path = os.getenv("KNOWLEDGE_BASE_DIR")
    if env_path:
        return Path(env_path).resolve()
    # backend/app/core/config.py -> repo_root/knowledge_base
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / "knowledge_base"
    if candidate.exists():
        return candidate
    # Fallback inside Docker container (/app/knowledge_base)
    docker_candidate = Path("/app/knowledge_base")
    if docker_candidate.exists():
        return docker_candidate
    return candidate


def _parse_cors_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    """Application settings."""

    app_name: str = "ITSM AI Ticket Triage Guard"
    app_version: str = "1.0.0"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_cors_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        )
    )
    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    )
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.2"))
    ollama_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "25"))
    )
    knowledge_base_dir: Path = field(default_factory=_default_kb_dir)
    chroma_persist_dir: str = field(
        default_factory=lambda: os.getenv("CHROMA_PERSIST_DIR", "./.chroma_data")
    )
    rag_top_k: int = field(default_factory=lambda: int(os.getenv("RAG_TOP_K", "3")))


def get_settings() -> Settings:
    """Return a fresh Settings instance reflecting current environment variables."""
    return Settings()
