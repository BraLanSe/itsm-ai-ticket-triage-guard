"""Domain models and strict Pydantic v2 contracts aligned with ITSM decision-tree workflows."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PriorityLevel = Literal["P1", "P2", "P3", "P4"]
ThreatLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
SecurityAction = Literal[
    "ALLOW_STANDARD_TRIAGE",
    "VERIFY_IDENTITY_REQUIRED",
    "BLOCK_AND_ESCALATE_SOC",
]
TicketChannel = Literal["Portal", "Email", "Phone", "Walk-in", "Monitoring"]
InferenceMode = Literal["ollama", "demo_fallback"]


class TicketInput(BaseModel):
    """Raw incoming ITSM incident or service request payload."""

    model_config = ConfigDict(str_strip_whitespace=True)

    subject: str = Field(
        ...,
        min_length=3,
        max_length=200,
        description="Short summary of the incident or request.",
    )
    description: str = Field(
        ...,
        min_length=10,
        max_length=5000,
        description="Full raw ticket text submitted by the user or monitoring system.",
    )
    reporter: str = Field(
        default="staff.member@resortops.local",
        max_length=160,
        description="Synthetic reporter name or email address.",
    )
    channel: TicketChannel = Field(
        default="Portal",
        description="Intake channel of the ticket.",
    )
    affected_site: str = Field(
        default="PARK-NORTH-OUTLET04",
        max_length=100,
        description="Synthetic site, outlet, hotel, or office identifier.",
    )

    @field_validator("subject", "description")
    @classmethod
    def reject_blank_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be blank.")
        return value


class RedactionEntity(BaseModel):
    """Single PII or infrastructure token masked before LLM inference."""

    entity_type: Literal[
        "EMAIL",
        "IPV4",
        "IPV6",
        "HOSTNAME",
        "PHONE",
        "USERNAME",
        "PERSON_NAME",
        "CARD_OR_IBAN",
        "MAC_ADDRESS",
    ]
    placeholder: str = Field(..., min_length=3)
    count: int = Field(..., ge=1)


class SanitizationResult(BaseModel):
    """GDPR / PII anonymization output guaranteed before any AI processing."""

    sanitized_subject: str
    sanitized_description: str
    sanitized_reporter: str
    redacted_entities: list[RedactionEntity] = Field(default_factory=list)
    total_redactions: int = Field(default=0, ge=0)
    gdpr_compliant: bool = True


class DetectedAcronym(BaseModel):
    """Field business acronym decoded from the internal ITSM lexicon before RAG search."""

    acronym: str = Field(..., min_length=2)
    term: str = Field(..., min_length=2)
    definition: str = Field(..., min_length=5)


class SecurityIndicator(BaseModel):
    """Specific security risk signal identified in the ticket."""

    rule_id: str = Field(..., min_length=2)
    category: Literal[
        "SOCIAL_ENGINEERING",
        "PRIVILEGE_BYPASS",
        "IAM_PROCEDURE_BYPASS",
        "PHISHING_LINK",
        "MFA_BYPASS",
        "AUTHORITY_IMPERSONATION",
        "UNAUTHORIZED_REMOTE_ACCESS",
        "EXTERNAL_CHANNEL_MISMATCH",
    ]
    severity: ThreatLevel
    weight: int = Field(..., ge=1, le=100)
    explanation: str = Field(..., min_length=5)
    matched_signal: str = Field(..., min_length=2)


class SecurityAssessment(BaseModel):
    """Aggregated cybersecurity and social engineering risk verdict."""

    risk_score: int = Field(..., ge=0, le=100)
    threat_level: ThreatLevel
    recommended_action: SecurityAction
    is_social_engineering_suspected: bool
    indicators: list[SecurityIndicator] = Field(default_factory=list)
    soc_guidance: str


class KnowledgeDocument(BaseModel):
    """Structured ITSM runbook stored in the local RAG knowledge base."""

    doc_id: str
    kb_reference: str
    title: str
    domain: str
    category: str
    default_priority: PriorityLevel
    ci_to_use: str
    escalation_group: str
    escalation_prerequisites: list[str] = Field(default_factory=list)
    script_reference: str | None = None
    tags: list[str] = Field(default_factory=list)
    content: str


class RetrievedRunbook(BaseModel):
    """Matched RAG knowledge base document with similarity score."""

    doc_id: str
    kb_reference: str
    title: str
    domain: str
    category: str
    ci_to_use: str
    escalation_group: str
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    script_reference: str | None = None
    excerpt: str


class DiagnosticStep(BaseModel):
    """Actionable chronological L1/On-Field troubleshooting checklist item."""

    step_number: int = Field(..., ge=1)
    title: str = Field(..., min_length=3)
    instruction: str = Field(..., min_length=5)
    expected_outcome: str = Field(..., min_length=3)


class PowerShellCommand(BaseModel):
    """Read-only PowerShell 7 verification command verified by security guardrail."""

    title: str = Field(..., min_length=3)
    command: str = Field(..., min_length=4)
    purpose: str = Field(..., min_length=5)
    read_only_verified: bool = True
    script_path: str | None = None


class LLMAnalysisDraft(BaseModel):
    """Structured triage synthesis returned by Ollama or the RAG decision-tree fallback."""

    kb_reference: str = Field(..., min_length=3)
    itil_category: str = Field(..., min_length=3)
    itil_subcategory: str = Field(..., min_length=2)
    priority: PriorityLevel
    sla_target: str = Field(..., min_length=3)
    ci_to_use: str = Field(..., min_length=2)
    escalation_group: str = Field(..., min_length=3)
    escalation_prerequisites: list[str] = Field(default_factory=list)
    executive_summary: str = Field(..., min_length=10)
    n1_troubleshooting_steps: list[DiagnosticStep] = Field(..., min_length=1)
    powershell_commands: list[PowerShellCommand] = Field(default_factory=list)
    security_notes: str = Field(default="")
    inference_mode: InferenceMode
    model_used: str


class TriageResult(BaseModel):
    """Complete structured response returned by the secure ITSM triage pipeline."""

    ticket_id: str
    processed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    kb_reference: str
    acronyms_detected: list[DetectedAcronym] = Field(default_factory=list)
    ci_to_use: str
    escalation_group: str
    escalation_prerequisites: list[str] = Field(default_factory=list)
    n1_troubleshooting_steps: list[DiagnosticStep]
    security_risk_alert: SecurityAssessment
    powershell_verification_cmd: PowerShellCommand | None = None
    powershell_commands: list[PowerShellCommand] = Field(default_factory=list)
    blocked_unsafe_commands: list[str] = Field(default_factory=list)
    sanitization: SanitizationResult
    itil_category: str
    itil_subcategory: str
    priority: PriorityLevel
    sla_target: str
    executive_summary: str
    matched_runbooks: list[RetrievedRunbook] = Field(default_factory=list)
    inference_mode: InferenceMode
    model_used: str


class SampleTicket(BaseModel):
    """Pre-filled synthetic scenario for portfolio demonstration."""

    id: str
    label: str
    badge: str
    is_security_scenario: bool = False
    ticket: TicketInput


class HealthStatus(BaseModel):
    """Backend health and component readiness status."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    ollama_reachable: bool
    ollama_model: str
    vector_store_backend: str
    knowledge_base_documents: int
    lexicon_terms: int
