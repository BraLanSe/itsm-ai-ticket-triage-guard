"""Versioned REST endpoints for ticket triage, PII sanitization, lexicon, groups, samples, and KB."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.domain.models import (
    HealthStatus,
    KnowledgeDocument,
    SampleTicket,
    SanitizationResult,
    TicketInput,
    TriageResult,
)
from app.domain.servicenow_models import (
    MappingEntryUpdateRequest,
    MappingMergeRequest,
    MappingSummaryResponse,
    ServiceNowDraftRequest,
    ServiceNowDraftResponse,
)
from app.infrastructure.sample_tickets import SAMPLE_TICKETS

router = APIRouter(prefix="/api/v1", tags=["ITSM Triage & Security Guard"])


@router.get("/health", response_model=HealthStatus)
async def get_health(request: Request) -> HealthStatus:
    """Return service health, Ollama reachability, RAG readiness, and lexicon count."""
    state = request.app.state
    ollama_ok = await state.llm_adapter.is_available()
    return HealthStatus(
        status="ok",
        service=state.settings.app_name,
        version=state.settings.app_version,
        ollama_reachable=ollama_ok,
        ollama_model=state.settings.ollama_model,
        vector_store_backend=state.vector_store.backend_name,
        knowledge_base_documents=state.vector_store.document_count,
        lexicon_terms=state.lexicon_resolver.term_count,
    )


@router.get("/samples", response_model=list[SampleTicket])
async def list_sample_tickets() -> list[SampleTicket]:
    """Return pre-filled synthetic ITSM and social engineering demo scenarios."""
    return SAMPLE_TICKETS


@router.get("/kb", response_model=list[KnowledgeDocument])
async def list_knowledge_base(request: Request) -> list[KnowledgeDocument]:
    """List all loaded fictional Markdown ITSM runbooks indexed in the local RAG store."""
    return request.app.state.vector_store.list_documents()


@router.get("/groups", response_model=list[str])
async def list_canonical_groups(request: Request) -> list[str]:
    """Return the strictly case-normalized canonical ServiceNow escalation group codes."""
    return sorted(set(request.app.state.canonical_groups.values()))


@router.post("/sanitize", response_model=SanitizationResult)
async def preview_sanitization(payload: TicketInput, request: Request) -> SanitizationResult:
    """Preview GDPR/PII anonymization output without invoking RAG or LLM."""
    return request.app.state.sanitizer.sanitize_ticket(payload)


@router.post("/triage", response_model=TriageResult)
async def triage_ticket(payload: TicketInput, request: Request) -> TriageResult:
    """Run full GDPR-safe triage: Security Guard -> PII Mask -> Lexicon -> RAG -> LLM -> Read-Only PS."""
    return await request.app.state.triage_service.triage_ticket(payload)


@router.get("/servicenow/mapping", response_model=MappingSummaryResponse)
async def get_servicenow_mapping(request: Request) -> MappingSummaryResponse:
    """Return local ServiceNow sys_id mapping (groups, CIs, locations, subcategories)."""
    return request.app.state.servicenow_mapping_store.get_summary()


@router.post("/servicenow/mapping/merge", response_model=MappingSummaryResponse)
async def merge_servicenow_mapping(
    payload: MappingMergeRequest, request: Request
) -> MappingSummaryResponse:
    """Merge JSON extracted from the ServiceNow browser console into config/servicenow_mapping.json."""
    return request.app.state.servicenow_mapping_store.merge_import(payload)


@router.patch("/servicenow/mapping/entry", response_model=MappingSummaryResponse)
async def upsert_servicenow_mapping_entry(
    payload: MappingEntryUpdateRequest, request: Request
) -> MappingSummaryResponse:
    """Quickly save or update a single ServiceNow reference sys_id directly from the UI."""
    return request.app.state.servicenow_mapping_store.upsert_entry(payload)


@router.get("/servicenow/extractor-script")
async def get_servicenow_extractor_script(request: Request) -> dict[str, str]:
    """Return the strictly read-only browser console script to extract ServiceNow sys_ids."""
    return {
        "script": request.app.state.servicenow_mapping_store.get_readonly_extractor_script()
    }


@router.post("/servicenow/draft", response_model=ServiceNowDraftResponse)
async def generate_servicenow_draft(
    payload: ServiceNowDraftRequest, request: Request
) -> ServiceNowDraftResponse:
    """Generate sorted, spell-checked ServiceNow fields and direct 1-click Polaris URL."""
    return await request.app.state.servicenow_service.generate_draft_async(payload)
