"""Core ITSM ticket triage use case orchestrating sanitization, security guard, RAG, and LLM."""

from __future__ import annotations

from uuid import uuid4

from app.application.pii_sanitizer import PIISanitizer
from app.domain.models import (
    DiagnosticStep,
    PowerShellCommand,
    TicketInput,
    TriageResult,
)
from app.domain.ports import KnowledgeBasePort, LLMAnalyzerPort
from app.domain.security_guard import SecurityGuard


class TicketTriageService:
    """Application service coordinating the end-to-end secure ITSM triage pipeline."""

    def __init__(
        self,
        sanitizer: PIISanitizer,
        security_guard: SecurityGuard,
        knowledge_base: KnowledgeBasePort,
        llm_analyzer: LLMAnalyzerPort,
        rag_top_k: int = 3,
    ) -> None:
        self._sanitizer = sanitizer
        self._security_guard = security_guard
        self._knowledge_base = knowledge_base
        self._llm_analyzer = llm_analyzer
        self._rag_top_k = rag_top_k

    async def triage_ticket(self, ticket: TicketInput) -> TriageResult:
        """Execute full GDPR-safe triage, security evaluation, RAG lookup, and command validation."""
        ticket_id = f"INC-{uuid4().hex[:8].upper()}"

        # 1. Local deterministic security & social engineering assessment (runs strictly in-process)
        security_assessment = self._security_guard.assess_ticket(
            raw_subject=ticket.subject,
            raw_description=ticket.description,
            raw_reporter=ticket.reporter,
        )

        # 2. GDPR / PII sanitization BEFORE any vector search or LLM inference
        sanitization = self._sanitizer.sanitize_ticket(ticket)

        # 3. Local RAG retrieval using ONLY sanitized ticket text
        rag_query = f"{sanitization.sanitized_subject}\n{sanitization.sanitized_description}"
        if security_assessment.is_social_engineering_suspected:
            rag_query = f"social engineering phishing privilege bypass SOC escalation\n{rag_query}"
        matched_runbooks = self._knowledge_base.search(query=rag_query, top_k=self._rag_top_k)

        # 4. Local LLM (Ollama) analysis with deterministic structured fallback
        draft = await self._llm_analyzer.analyze_ticket(
            sanitized=sanitization,
            security=security_assessment,
            runbooks=matched_runbooks,
        )

        # 5. Enforce PowerShell Read-Only Guardrail (defense in depth against LLM hallucination)
        safe_commands: list[PowerShellCommand] = []
        blocked_commands: list[str] = []
        for cmd in draft.powershell_commands:
            if self._security_guard.is_readonly_powershell_command(cmd.command):
                safe_commands.append(cmd.model_copy(update={"read_only_verified": True}))
            else:
                blocked_commands.append(cmd.command)

        itil_category = draft.itil_category
        itil_subcategory = draft.itil_subcategory
        priority = draft.priority
        sla_target = draft.sla_target
        escalation_group = draft.escalation_group
        executive_summary = draft.executive_summary
        checklist = draft.diagnostic_checklist

        # 6. Hard Security Override: never allow routine fulfillment on CRITICAL social engineering
        if security_assessment.recommended_action == "BLOCK_AND_ESCALATE_SOC":
            itil_category = "Security Incident"
            itil_subcategory = "Social Engineering / Unauthorized Privilege Bypass"
            priority = "P1"
            sla_target = "Immediate (< 15 min SOC triage)"
            escalation_group = "SOC / CSIRT Tier-2 (Security Operations)"
            executive_summary = (
                "SECURITY HOLD — Suspected social engineering or privilege escalation attempt "
                f"(Risk Score: {security_assessment.risk_score}/100). Standard fulfillment is blocked. "
                "Do not reset MFA, do not disclose credentials, and do not grant administrative privileges."
            )
            checklist = [
                DiagnosticStep(
                    step_number=1,
                    title="Freeze Fulfillment & Preserve Evidence",
                    instruction="Do not modify Active Directory, MFA settings, or passwords. Preserve ticket headers and channel metadata.",
                    expected_outcome="Account remains untouched and forensic audit trail is intact.",
                ),
                DiagnosticStep(
                    step_number=2,
                    title="Out-of-Band Identity Verification",
                    instruction="Contact the purported requester ONLY via the official corporate directory phone number (never reply to external email/numbers in the ticket).",
                    expected_outcome="Confirmed whether the employee actually initiated the request or is being impersonated.",
                ),
                DiagnosticStep(
                    step_number=3,
                    title="Audit Account Lockout & Recent AD Logons (Read-Only)",
                    instruction="Run read-only Active Directory status verification to inspect lockout status and recent group membership changes.",
                    expected_outcome="Baseline identity state documented for SOC handoff.",
                ),
                DiagnosticStep(
                    step_number=4,
                    title="Escalate to SOC / CSIRT Tier-2",
                    instruction="Create a linked Security Incident with the anonymized indicators and notify SOC on-call immediately.",
                    expected_outcome="SOC acknowledges ownership and initiates containment/phishing analysis.",
                ),
            ]
            if not safe_commands:
                safe_commands = [
                    PowerShellCommand(
                        title="Audit AD User Status & Lockout (Read-Only)",
                        command="Get-ADUser -Identity '<samAccountName>' -Properties LockedOut,PasswordLastSet,LastBadPasswordAttempt,Enabled | Select-Object SamAccountName,Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt",
                        purpose="Verify account integrity without modifying attributes.",
                        read_only_verified=True,
                        script_path="scripts/diagnostics/Get-AdUserLockoutStatus.ps1",
                    ),
                    PowerShellCommand(
                        title="Inspect Privileged Group Membership (Read-Only)",
                        command="Get-ADPrincipalGroupMembership -Identity '<samAccountName>' | Select-Object Name,GroupScope,GroupCategory",
                        purpose="Confirm current RBAC group assignments before escalating to SOC.",
                        read_only_verified=True,
                        script_path="scripts/diagnostics/Get-AdUserLockoutStatus.ps1",
                    ),
                ]

        return TriageResult(
            ticket_id=ticket_id,
            sanitization=sanitization,
            security_assessment=security_assessment,
            itil_category=itil_category,
            itil_subcategory=itil_subcategory,
            priority=priority,
            sla_target=sla_target,
            escalation_group=escalation_group,
            executive_summary=executive_summary,
            diagnostic_checklist=checklist,
            powershell_commands=safe_commands,
            blocked_unsafe_commands=blocked_commands,
            matched_runbooks=matched_runbooks,
            inference_mode=draft.inference_mode,
            model_used=draft.model_used,
        )
