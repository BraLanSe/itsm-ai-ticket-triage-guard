"""Domain ports (Clean Architecture interfaces) for adapters."""

from __future__ import annotations

from typing import Protocol

from app.domain.models import (
    DetectedAcronym,
    KnowledgeDocument,
    LLMAnalysisDraft,
    RetrievedRunbook,
    SanitizationResult,
    SecurityAssessment,
)


class KnowledgeBasePort(Protocol):
    """Port for local RAG vector indexing and semantic retrieval."""

    @property
    def backend_name(self) -> str:
        """Return the active vector store implementation name."""
        ...

    @property
    def document_count(self) -> int:
        """Return number of indexed ITSM procedures."""
        ...

    def index_documents(self, documents: list[KnowledgeDocument]) -> int:
        """Index Markdown knowledge base documents and return count indexed."""
        ...

    def search(self, query: str, top_k: int = 3) -> list[RetrievedRunbook]:
        """Retrieve top-k most relevant ITSM runbooks for a sanitized query."""
        ...

    def list_documents(self) -> list[KnowledgeDocument]:
        """Return all loaded runbooks."""
        ...


class LLMAnalyzerPort(Protocol):
    """Port for local LLM ticket analysis (Ollama or deterministic decision-tree fallback)."""

    async def is_available(self) -> bool:
        """Check whether the local Ollama daemon is reachable."""
        ...

    async def analyze_ticket(
        self,
        sanitized: SanitizationResult,
        security: SecurityAssessment,
        runbooks: list[RetrievedRunbook],
        acronyms: list[DetectedAcronym],
    ) -> LLMAnalysisDraft:
        """Generate a structured ITIL triage draft from sanitized data and decoded lexicon terms."""
        ...
