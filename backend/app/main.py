"""FastAPI application factory and lifespan container wiring."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.application.lexicon_resolver import LexiconResolver
from app.application.pii_sanitizer import PIISanitizer
from app.application.servicenow_service import ServiceNowTicketService
from app.application.triage_service import TicketTriageService
from app.core.config import Settings, get_settings
from app.domain.security_guard import SecurityGuard
from app.infrastructure.kb_loader import (
    load_canonical_escalation_groups,
    load_markdown_knowledge_base,
)
from app.infrastructure.ollama_adapter import OllamaTriageAdapter
from app.infrastructure.servicenow_mapping_store import ServiceNowMappingStore
from app.infrastructure.vector_store import LocalRAGVectorStore

logger = logging.getLogger(__name__)


def _wire_dependencies(app: FastAPI, settings: Settings) -> None:
    """Instantiate Clean Architecture adapters and wire them into app.state."""
    sanitizer = PIISanitizer()
    lexicon_resolver = LexiconResolver(settings.knowledge_base_dir / "lexicon.json")
    canonical_groups = load_canonical_escalation_groups(settings.knowledge_base_dir)
    security_guard = SecurityGuard()
    vector_store = LocalRAGVectorStore(persist_dir=settings.chroma_persist_dir)

    documents = load_markdown_knowledge_base(settings.knowledge_base_dir)
    indexed = vector_store.index_documents(documents)
    logger.info(
        "Loaded %d ITSM runbook(s) and %d lexicon term(s) into %s from %s",
        indexed,
        lexicon_resolver.term_count,
        vector_store.backend_name,
        settings.knowledge_base_dir,
    )

    llm_adapter = OllamaTriageAdapter(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )
    llm_adapter.set_document_index(documents)

    triage_service = TicketTriageService(
        sanitizer=sanitizer,
        lexicon_resolver=lexicon_resolver,
        security_guard=security_guard,
        knowledge_base=vector_store,
        llm_analyzer=llm_adapter,
        canonical_groups=canonical_groups,
        rag_top_k=settings.rag_top_k,
    )

    servicenow_mapping_store = ServiceNowMappingStore(
        local_path=settings.servicenow_mapping_path,
        example_path=settings.servicenow_example_path,
        base_url_override=settings.servicenow_base_url,
    )
    servicenow_service = ServiceNowTicketService(
        mapping_store=servicenow_mapping_store,
        llm_adapter=llm_adapter,
    )

    app.state.settings = settings
    app.state.sanitizer = sanitizer
    app.state.lexicon_resolver = lexicon_resolver
    app.state.canonical_groups = canonical_groups
    app.state.security_guard = security_guard
    app.state.vector_store = vector_store
    app.state.llm_adapter = llm_adapter
    app.state.triage_service = triage_service
    app.state.servicenow_mapping_store = servicenow_mapping_store
    app.state.servicenow_service = servicenow_service


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        _wire_dependencies(application, resolved_settings)
        yield

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description=(
            "GDPR-compliant ITSM AI Ticket Triage & Cybersecurity Guard "
            "with business lexicon decoding, local RAG decision trees, Ollama LLM integration, "
            "and strictly read-only PowerShell verification."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router)
    return application


app = create_app()
