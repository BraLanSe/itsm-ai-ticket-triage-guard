"""Core ITSM ticket triage use case orchestrating sanitization, lexicon decoding, security guard, RAG, and LLM."""

from __future__ import annotations

from uuid import uuid4

from app.application.lexicon_resolver import LexiconResolver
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
    """Application service coordinating the end-to-end GDPR-safe ITSM triage pipeline."""

    def __init__(
        self,
        sanitizer: PIISanitizer,
        lexicon_resolver: LexiconResolver,
        security_guard: SecurityGuard,
        knowledge_base: KnowledgeBasePort,
        llm_analyzer: LLMAnalyzerPort,
        canonical_groups: dict[str, str] | None = None,
        rag_top_k: int = 3,
    ) -> None:
        self._sanitizer = sanitizer
        self._lexicon_resolver = lexicon_resolver
        self._security_guard = security_guard
        self._knowledge_base = knowledge_base
        self._llm_analyzer = llm_analyzer
        self._canonical_groups = canonical_groups or {}
        self._rag_top_k = rag_top_k

    def _normalize_group_casing(self, group_code: str) -> str:
        """Enforce strict canonical casing on escalation groups (per 'Points à vérifier')."""
        cleaned = group_code.strip()
        if not cleaned:
            return "euc-servicedesk-n1"
        return self._canonical_groups.get(cleaned.lower(), cleaned.lower())

    async def triage_ticket(self, ticket: TicketInput) -> TriageResult:
        """Execute full GDPR-safe triage: Security Guard -> PII Mask -> Lexicon -> RAG -> LLM -> Read-Only PS."""
        ticket_id = f"INC-{uuid4().hex[:8].upper()}"

        # 1. Local deterministic security & social engineering assessment (runs strictly in-process)
        security_assessment = self._security_guard.assess_ticket(
            raw_subject=ticket.subject,
            raw_description=ticket.description,
            raw_reporter=ticket.reporter,
        )

        # 2. GDPR / PII sanitization BEFORE lexicon expansion, vector search, or LLM inference
        sanitization = self._sanitizer.sanitize_ticket(ticket)
        sanitized_combined = f"{sanitization.sanitized_subject}\n{sanitization.sanitized_description}"

        # 3. Field Business Lexicon resolution (translates LBR, TFD, POS, TPE, NOD, CI, F/O...)
        acronyms_detected = self._lexicon_resolver.detect_acronyms(sanitized_combined)
        weighted_ticket_text = (
            f"{sanitization.sanitized_subject}\n{sanitization.sanitized_subject}\n"
            f"{sanitization.sanitized_description}"
        )
        rag_query = self._lexicon_resolver.enrich_query_with_lexicon(
            weighted_ticket_text, acronyms_detected
        )
        if security_assessment.is_social_engineering_suspected:
            rag_query = (
                "social engineering ingenierie sociale phishing IAM bypass SOC escalation\n"
                + rag_query
            )

        # 4. Local RAG retrieval using ONLY sanitized + lexicon-enriched text
        matched_runbooks = self._knowledge_base.search(query=rag_query, top_k=self._rag_top_k)

        # 5. Local LLM (Ollama) analysis with deterministic decision-tree fallback
        draft = await self._llm_analyzer.analyze_ticket(
            sanitized=sanitization,
            security=security_assessment,
            runbooks=matched_runbooks,
            acronyms=acronyms_detected,
        )

        # 6. Enforce PowerShell Read-Only Guardrail (defense in depth against LLM hallucination)
        safe_commands: list[PowerShellCommand] = []
        blocked_commands: list[str] = []
        for cmd in draft.powershell_commands:
            if self._security_guard.is_readonly_powershell_command(cmd.command):
                safe_commands.append(cmd.model_copy(update={"read_only_verified": True}))
            else:
                blocked_commands.append(cmd.command)

        kb_reference = draft.kb_reference
        ci_to_use = draft.ci_to_use
        itil_category = draft.itil_category
        itil_subcategory = draft.itil_subcategory
        priority = draft.priority
        sla_target = draft.sla_target
        escalation_group = self._normalize_group_casing(draft.escalation_group)
        escalation_prerequisites = draft.escalation_prerequisites
        executive_summary = draft.executive_summary
        checklist = draft.n1_troubleshooting_steps

        # 7. Hard Security Override: never allow routine IAM/AD execution on CRITICAL social engineering
        if security_assessment.recommended_action == "BLOCK_AND_ESCALATE_SOC":
            kb_reference = "KB-RO-SEC-010"
            ci_to_use = "ParkOps Active Directory / Identity Security Guard"
            itil_category = "Security Incident"
            itil_subcategory = "Social Engineering / IAM & AD Procedure Bypass"
            priority = "P1"
            sla_target = "Immediate (< 15 min SOC triage)"
            escalation_group = self._normalize_group_casing("sec-soc-csirt")
            escalation_prerequisites = [
                "Identifiant du compte AD ciblé (sans aucune modification)",
                "Canal d'entrée et adresse expéditeur suspecte (conservés pour analyse SOC)",
                "Indicateurs d'ingénierie sociale relevés (contournement IT Request Portal, urgence coercitive, MFA/AD)",
                "Résultat de l'audit AD en lecture seule (verrouillage, groupes actuels)",
                "Horodatage exact et preuve préservée",
            ]
            executive_summary = (
                "BLOCAGE SÉCURITÉ — Tentative suspectée d'ingénierie sociale ou de contournement "
                f"de procédure IAM/AD (Score de risque : {security_assessment.risk_score}/100). "
                "Traitement standard bloqué : ne pas réactiver le compte, ne pas réinitialiser MFA/mot de passe "
                "et ne pas communiquer de clé BitLocker."
            )
            checklist = [
                DiagnosticStep(
                    step_number=1,
                    title="Geler immédiatement toute action IAM/AD",
                    instruction="Ne modifier aucun compte Active Directory, ne pas réactiver le compte, ne pas désactiver la MFA et ne pas dicter de clé BitLocker.",
                    expected_outcome="Compte ciblé et groupes privilégiés préservés sans altération.",
                ),
                DiagnosticStep(
                    step_number=2,
                    title="Contre-vérification d'identité hors-bande",
                    instruction="Contacter le collaborateur ou son responsable UNIQUEMENT via le numéro interne officiel de l'annuaire (jamais via l'email ou le téléphone fourni dans le ticket).",
                    expected_outcome="Confirmation de l'usurpation d'identité ou validation hiérarchique formelle.",
                ),
                DiagnosticStep(
                    step_number=3,
                    title="Auditer l'état Active Directory en lecture seule",
                    instruction="Exécuter Get-ADUser et Get-ADPrincipalGroupMembership en lecture seule pour relever le statut de verrouillage et les groupes actuels.",
                    expected_outcome="État de référence AD documenté pour la transmission au SOC.",
                ),
                DiagnosticStep(
                    step_number=4,
                    title="Escalader en P1 vers sec-soc-csirt",
                    instruction="Transférer le ticket avec les indicateurs anonymisés et l'audit lecture seule vers sec-soc-csirt.",
                    expected_outcome="Prise en charge SOC / CSIRT sous 15 minutes.",
                ),
            ]
            safe_commands = [
                PowerShellCommand(
                    title="Audit AD User Integrity & Lockout Status (Read-Only)",
                    command="Get-ADUser -Identity 'SAM_ACCOUNT_NAME' -Properties Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt | Select-Object SamAccountName,Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt",
                    purpose="Inspecter l'état du compte AD ciblé sans modifier aucun attribut.",
                    read_only_verified=True,
                    script_path="scripts/diagnostics/Get-AdUserLockoutStatus.ps1",
                ),
                PowerShellCommand(
                    title="Inspect Privileged AD Group Memberships (Read-Only)",
                    command="Get-ADPrincipalGroupMembership -Identity 'SAM_ACCOUNT_NAME' | Select-Object Name,GroupScope,GroupCategory",
                    purpose="Vérifier l'appartenance aux groupes AD avant escalade SOC.",
                    read_only_verified=True,
                    script_path="scripts/diagnostics/Get-AdUserLockoutStatus.ps1",
                ),
            ]

        primary_ps_cmd = safe_commands[0] if safe_commands else None

        return TriageResult(
            ticket_id=ticket_id,
            kb_reference=kb_reference,
            acronyms_detected=acronyms_detected,
            ci_to_use=ci_to_use,
            escalation_group=escalation_group,
            escalation_prerequisites=escalation_prerequisites,
            n1_troubleshooting_steps=checklist,
            security_risk_alert=security_assessment,
            powershell_verification_cmd=primary_ps_cmd,
            powershell_commands=safe_commands,
            blocked_unsafe_commands=blocked_commands,
            sanitization=sanitization,
            itil_category=itil_category,
            itil_subcategory=itil_subcategory,
            priority=priority,
            sla_target=sla_target,
            executive_summary=executive_summary,
            matched_runbooks=matched_runbooks,
            inference_mode=draft.inference_mode,
            model_used=draft.model_used,
        )
