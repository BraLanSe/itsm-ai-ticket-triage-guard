"""Strict Pydantic v2 schemas for ServiceNow Incident drafting, Polaris URLs, and g_form scripts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ServiceNowMode = Literal["AUTO", "CLOSURE_N1", "ESCALATION_N2", "CHASER", "GUIDED_DIAGNOSTIC"]

ServiceNowCategory = Literal[
    "access",
    "check",
    "errormessage",
    "event",
    "hardware",
    "install",
    "performance",
    "remove",
    "repair",
    "security",
    "update",
]

ServiceNowRegion = Literal["APAC", "EMEA", "JP", "LATAM", "NA"]

ServiceNowSupportLevel = Literal["Level 1", "Level 2", "Level 3", "Other"]

ServiceNowContactType = Literal[
    "audits",
    "automation",
    "chat",
    "email",
    "governance",
    "phone",
    "self-service",
    "shoulder_tap",
    "walk_up",
]

ServiceNowCloseCode = Literal[
    "Solved (Work Around)",
    "Solved (Permanently)",
    "Solved Remotely (Work Around)",
    "Solved Remotely (Permanently)",
    "Not Solved (Not Reproducible)",
    "Closed/Resolved by Caller",
    "Working as Designed",
]

ServiceNowCodeArea = Literal[
    "data",
    "hardware",
    "software",
    "validation",
    "change_induced",
    "capacity_related",
    "knowledge_training",
    "security_related",
    "component_issue",
]

ServiceNowState = Literal[1, 10, 11, 14]

MappingSection = Literal[
    "assignment_groups",
    "cmdb_cis",
    "locations",
    "technology_codes",
    "sub_technology_codes",
]


class SubcategoryChoice(BaseModel):
    """Single ServiceNow subcategory option (value + display label)."""

    value: str
    label: str


class MissingSysIdWarning(BaseModel):
    """Warning surfaced in UI when a ServiceNow reference field has no mapped sys_id yet."""

    field: str
    section: MappingSection
    name: str
    message: str


class GuidedDiagnosticItem(BaseModel):
    """Concise L1 troubleshooting step/command when attempting N1 resolution before escalation."""

    title: str
    command_or_action: str
    purpose: str


class ParsedTicketFields(BaseModel):
    """Structured fields sorted and cleaned from raw technician notes (Stage 1 of pipeline)."""

    caller_name: str = ""
    cm_id: str = ""
    uid: str = ""
    sap_user: str = ""
    phone: str = ""
    site: str = ""
    zone: str = ""
    location_code: str = ""
    device_id: str = ""
    tpe_id: str = ""
    terminal_number: str = ""
    tablet_id: str = ""
    probe_id: str = ""
    incident_number: str | None = None
    transaction_ref: str = ""
    symptom_cleaned: str = ""
    actions_done: list[str] = Field(default_factory=list)
    resolution_status: Literal["CLOSURE_N1", "ESCALATION_N2", "CHASER", "GUIDED_DIAGNOSTIC"] = (
        "ESCALATION_N2"
    )


class ServiceNowDraftRequest(BaseModel):
    """Raw technician notes and optional manual overrides to build a ServiceNow draft."""

    model_config = ConfigDict(str_strip_whitespace=True)

    raw_notes: str = Field(
        ...,
        min_length=10,
        max_length=8000,
        description="Technician raw notes (phone, CM/PERNR ID, Device ID, location, symptom, actions done, INC#).",
    )
    mode: ServiceNowMode = Field(default="AUTO")
    include_guided_diagnostic: bool = Field(default=False)
    caller_id: str = Field(default="", max_length=160)
    u_email_recipient: str = Field(default="", max_length=160)
    u_machine_name: str = Field(default="", max_length=120)
    u_alternatecontactinfo: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=120)
    u_technology_code: str = Field(default="", max_length=120)
    u_sub_technology_code: str = Field(default="", max_length=120)
    assignment_group: str = Field(default="", max_length=120)
    cmdb_ci: str = Field(default="", max_length=160)
    category: ServiceNowCategory | None = None
    subcategory: str = Field(default="", max_length=80)
    impact: int | None = Field(default=None, ge=1, le=4)
    urgency: int | None = Field(default=None, ge=1, le=4)
    contact_type: ServiceNowContactType = Field(default="phone")
    u_support_level: ServiceNowSupportLevel = Field(default="Level 1")
    u_region: ServiceNowRegion = Field(default="EMEA")
    u_segment: str = Field(default="", max_length=120)
    close_code: ServiceNowCloseCode | None = None
    u_code_area: ServiceNowCodeArea | None = None

    @field_validator("raw_notes")
    @classmethod
    def reject_blank_notes(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("raw_notes must not be blank.")
        return value


class ServiceNowIncidentFields(BaseModel):
    """Exact ServiceNow `incident` table field set (display values + structured choices)."""

    caller_id: str = ""
    u_email_recipient: str = ""
    cmdb_ci: str = ""
    assignment_group: str = ""
    category: ServiceNowCategory
    subcategory: str = ""
    impact: int = Field(..., ge=1, le=4)
    urgency: int = Field(..., ge=1, le=4)
    short_description: str = Field(..., min_length=5, max_length=160)
    description: str = Field(..., min_length=10)
    u_region: ServiceNowRegion = "EMEA"
    u_segment: str = ""
    u_support_level: ServiceNowSupportLevel = "Level 1"
    contact_type: ServiceNowContactType = "phone"
    u_machine_name: str = ""
    u_alternatecontactinfo: str = ""
    location: str = ""
    u_technology_code: str = ""
    u_sub_technology_code: str = ""
    work_notes: str = ""
    state: ServiceNowState = 1
    close_code: ServiceNowCloseCode | None = None
    close_notes: str = ""
    u_code_area: ServiceNowCodeArea | None = None


class ServiceNowDraftResponse(BaseModel):
    """Complete ServiceNow draft package: parsed fields, language-aligned prose, and direct Polaris URL."""

    detected_mode: Literal["CLOSURE_N1", "ESCALATION_N2", "CHASER", "GUIDED_DIAGNOSTIC"]
    ticket_language: Literal["fr", "en"] = "fr"
    refinement_source: Literal["llm", "deterministic"] = "deterministic"
    existing_incident_number: str | None = None
    instance_url: str
    fields: ServiceNowIncidentFields
    parsed_fields: ParsedTicketFields = Field(default_factory=ParsedTicketFields)
    resolved_sys_ids: dict[str, str] = Field(default_factory=dict)
    missing_sys_ids: list[MissingSysIdWarning] = Field(default_factory=list)
    structured_ticket_fr: str
    short_description_en: str
    work_notes: str
    close_notes_en: str = ""
    work_notes_language: Literal["FR", "EN"] = "FR"
    polaris_url: str
    nav_to_url: str = ""
    url_length: int = Field(..., ge=1)
    max_url_length: int = Field(default=2000, ge=1)
    url_truncated_long_fields: bool = False
    excluded_url_fields: list[str] = Field(default_factory=list)
    extracted_entities: dict[str, str] = Field(default_factory=dict)
    gform_script: str = ""
    guided_diagnostic_steps: list[GuidedDiagnosticItem] = Field(default_factory=list)
    security_notice: str = (
        "Direct Polaris pre-fill URL only: zero session tokens, zero cookies, zero console script "
        "needed for daily ticketing, and manual review/save is always required in ServiceNow."
    )


class MappingMergeRequest(BaseModel):
    """JSON payload pasted from ServiceNow browser console to merge into local mapping."""

    instance_url: str | None = None
    assignment_groups: dict[str, str] = Field(default_factory=dict)
    cmdb_cis: dict[str, str] = Field(default_factory=dict)
    locations: dict[str, str] = Field(default_factory=dict)
    technology_codes: dict[str, str] = Field(default_factory=dict)
    sub_technology_codes: dict[str, str] = Field(default_factory=dict)
    subcategories_by_category: dict[str, list[SubcategoryChoice]] = Field(default_factory=dict)


class MappingEntryUpdateRequest(BaseModel):
    """Quick single-entry sys_id update directly from the UI warning card."""

    section: MappingSection
    name: str = Field(..., min_length=1, max_length=160)
    sys_id: str = Field(..., min_length=1, max_length=64)


class MappingSummaryResponse(BaseModel):
    """Current ServiceNow mapping state exposed to the Next.js UI."""

    using_local_config: bool
    instance_url: str
    defaults: dict[str, str]
    counts: dict[str, int]
    assignment_groups: dict[str, str]
    cmdb_cis: dict[str, str]
    locations: dict[str, str]
    technology_codes: dict[str, str]
    sub_technology_codes: dict[str, str]
    subcategories_by_category: dict[str, list[SubcategoryChoice]]
