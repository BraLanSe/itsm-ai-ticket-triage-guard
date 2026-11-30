"""Ollama local LLM adapter with automatic structured RAG demo fallback."""

from __future__ import annotations

import asyncio
import json
import logging
import re

import httpx

from app.domain.models import (
    DiagnosticStep,
    KnowledgeDocument,
    LLMAnalysisDraft,
    PowerShellCommand,
    PriorityLevel,
    RetrievedRunbook,
    SanitizationResult,
    SecurityAssessment,
)

logger = logging.getLogger(__name__)

_SLA_BY_PRIORITY: dict[PriorityLevel, str] = {
    "P1": "15 min response / 4h resolution",
    "P2": "30 min response / 8h resolution",
    "P3": "4h response / 24h resolution",
    "P4": "8h response / 72h resolution",
}

_SYSTEM_PROMPT = """You are a Senior ITIL Service Desk Architect and DevSecOps Triage Assistant.
You ONLY receive GDPR-anonymized ticket text (placeholders like [IPV4_REDACTED], [HOSTNAME_REDACTED], [EMAIL_REDACTED]).
Using the retrieved internal ITSM runbooks and the local security assessment, output a strict JSON object with these exact keys:
{
  "itil_category": "string",
  "itil_subcategory": "string",
  "priority": "P1" | "P2" | "P3" | "P4",
  "sla_target": "string",
  "escalation_group": "string",
  "executive_summary": "string",
  "diagnostic_checklist": [
    {"step_number": 1, "title": "string", "instruction": "string", "expected_outcome": "string"}
  ],
  "powershell_commands": [
    {"title": "string", "command": "string", "purpose": "string", "script_path": "string or null"}
  ],
  "security_notes": "string"
}
STRICT SECURITY RULE:
- Every PowerShell command MUST be 100% read-only (only Get-*, Test-NetConnection, Test-Connection, Resolve-DnsName, Select-Object, Where-Object, Format-Table, ipconfig, dsregcmd, nltest).
- NEVER output destructive commands (Set-, Remove-, Stop-, Restart-, Clear-, New-, Add-, Invoke-Expression, or shell chaining).
- Return ONLY valid JSON with no markdown fences."""


class OllamaTriageAdapter:
    """Async Ollama HTTP client with seamless RAG-grounded fallback when Ollama is offline."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 25.0,
        documents_by_id: dict[str, KnowledgeDocument] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._documents_by_id = documents_by_id or {}
        self._transport = transport

    def set_document_index(self, documents: list[KnowledgeDocument]) -> None:
        """Keep a reference to full Markdown runbooks for grounded prompt context & demo fallback."""
        self._documents_by_id = {doc.doc_id: doc for doc in documents}

    async def is_available(self) -> bool:
        """Check whether the local Ollama daemon responds on /api/tags."""
        try:
            timeout = httpx.Timeout(connect=0.5, read=1.5, write=1.5, pool=1.5)
            async with httpx.AsyncClient(
                timeout=timeout,
                trust_env=False,
                transport=self._transport,
            ) as client:
                response = await asyncio.wait_for(
                    client.get(f"{self._base_url}/api/tags"),
                    timeout=2.0,
                )
                return response.status_code == 200
        except Exception:
            return False

    async def analyze_ticket(
        self,
        sanitized: SanitizationResult,
        security: SecurityAssessment,
        runbooks: list[RetrievedRunbook],
    ) -> LLMAnalysisDraft:
        """Attempt structured analysis via Ollama; fall back cleanly if daemon is unreachable."""
        try:
            ollama_draft = await self._invoke_ollama(sanitized, security, runbooks)
            if ollama_draft is not None:
                return ollama_draft
        except Exception as exc:
            logger.info("Ollama unavailable or returned invalid payload (%s); using demo fallback.", exc)

        return self._build_grounded_fallback(sanitized, security, runbooks)

    async def _invoke_ollama(
        self,
        sanitized: SanitizationResult,
        security: SecurityAssessment,
        runbooks: list[RetrievedRunbook],
    ) -> LLMAnalysisDraft | None:
        context_blocks: list[str] = []
        for rb in runbooks:
            full_doc = self._documents_by_id.get(rb.doc_id)
            body = full_doc.content if full_doc else rb.excerpt
            context_blocks.append(
                f"### Runbook [{rb.doc_id}] {rb.title} (Category: {rb.category}, Escalation: {rb.escalation_group}, Script: {rb.script_reference})\n{body}"
            )

        user_prompt = (
            f"SANITIZED SUBJECT: {sanitized.sanitized_subject}\n"
            f"SANITIZED REPORTER: {sanitized.sanitized_reporter}\n"
            f"SANITIZED DESCRIPTION:\n{sanitized.sanitized_description}\n\n"
            f"LOCAL SECURITY ASSESSMENT:\n"
            f"- Risk Score: {security.risk_score}/100 ({security.threat_level})\n"
            f"- Recommended Action: {security.recommended_action}\n"
            f"- Guidance: {security.soc_guidance}\n\n"
            f"RETRIEVED INTERNAL KNOWLEDGE BASE RUNBOOKS:\n"
            + ("\n\n".join(context_blocks) if context_blocks else "No runbook matched.")
        )

        payload = {
            "model": self._model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }

        timeout = httpx.Timeout(
            connect=min(2.0, self._timeout),
            read=self._timeout,
            write=min(5.0, self._timeout),
            pool=min(2.0, self._timeout),
        )
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            transport=self._transport,
        ) as client:
            resp = await asyncio.wait_for(
                client.post(f"{self._base_url}/api/chat", json=payload),
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()

        raw_content = data.get("message", {}).get("content", "").strip()
        if not raw_content:
            return None

        parsed = json.loads(raw_content)
        steps = [
            DiagnosticStep(
                step_number=idx + 1,
                title=str(step.get("title", f"Diagnostic Step {idx + 1}")),
                instruction=str(step.get("instruction", "Follow standard L1 verification.")),
                expected_outcome=str(step.get("expected_outcome", "Normal baseline confirmed.")),
            )
            for idx, step in enumerate(parsed.get("diagnostic_checklist", []))
        ]
        if not steps:
            return None

        commands = [
            PowerShellCommand(
                title=str(cmd.get("title", "Read-Only Verification")),
                command=str(cmd.get("command", "")),
                purpose=str(cmd.get("purpose", "Verify operational status safely.")),
                read_only_verified=False,
                script_path=cmd.get("script_path"),
            )
            for cmd in parsed.get("powershell_commands", [])
            if cmd.get("command")
        ]

        priority_raw = str(parsed.get("priority", "P3")).upper()
        priority: PriorityLevel = (
            priority_raw if priority_raw in {"P1", "P2", "P3", "P4"} else "P3"  # type: ignore[assignment]
        )

        return LLMAnalysisDraft(
            itil_category=str(parsed.get("itil_category", "IT Support Incident")),
            itil_subcategory=str(parsed.get("itil_subcategory", "L1 Diagnosis")),
            priority=priority,
            sla_target=str(parsed.get("sla_target", _SLA_BY_PRIORITY[priority])),
            escalation_group=str(parsed.get("escalation_group", "Service Desk L1")),
            executive_summary=str(parsed.get("executive_summary", "Structured triage completed.")),
            diagnostic_checklist=steps,
            powershell_commands=commands,
            security_notes=str(parsed.get("security_notes", security.soc_guidance)),
            inference_mode="ollama",
            model_used=f"ollama/{self._model}",
        )

    def _build_grounded_fallback(
        self,
        sanitized: SanitizationResult,
        security: SecurityAssessment,
        runbooks: list[RetrievedRunbook],
    ) -> LLMAnalysisDraft:
        """Generate a deterministic, runbook-grounded resolution sheet when Ollama is offline."""
        primary_doc: KnowledgeDocument | None = None
        if runbooks:
            primary_doc = self._documents_by_id.get(runbooks[0].doc_id)

        combined_lower = f"{sanitized.sanitized_subject} {sanitized.sanitized_description}".lower()
        priority = self._infer_priority(combined_lower, primary_doc, security)

        if primary_doc is not None:
            steps = self._extract_checklist_from_markdown(primary_doc.content)
            commands = self._extract_powershell_from_markdown(
                primary_doc.content, primary_doc.script_reference
            )
            category = primary_doc.category
            subcategory = primary_doc.title
            escalation_group = primary_doc.escalation_group
            summary = (
                f"Matched internal runbook '{primary_doc.title}' ({primary_doc.doc_id}). "
                f"Sanitized {sanitized.total_redactions} sensitive token(s) before RAG triage. "
                f"Classified as {priority} under {category} for {escalation_group}."
            )
        else:
            category = "Service Desk Incident"
            subcategory = "General L1 Workstation & Network Triage"
            escalation_group = "Service Desk L1"
            summary = (
                f"Ticket anonymized ({sanitized.total_redactions} PII/infrastructure redaction(s)) "
                f"and pre-qualified as {priority}. Follow baseline L1 network and service checks."
            )
            steps = [
                DiagnosticStep(
                    step_number=1,
                    title="Verify Scope & Business Impact",
                    instruction="Confirm whether the issue impacts a single workstation or multiple users at the site.",
                    expected_outcome="Incident scope and urgency validated for SLA tracking.",
                ),
                DiagnosticStep(
                    step_number=2,
                    title="Check Network & DNS Baseline",
                    instruction="Run read-only network interface and DNS checks on the affected host.",
                    expected_outcome="Valid IPv4 lease, default gateway reachability, and corporate DNS resolution.",
                ),
                DiagnosticStep(
                    step_number=3,
                    title="Inspect Windows Application & System Event Logs",
                    instruction="Review the latest critical or error events from the last 60 minutes.",
                    expected_outcome="Root error code identified for targeted resolution or L2 escalation.",
                ),
            ]
            commands = [
                PowerShellCommand(
                    title="Check Network Interface & Gateway Status",
                    command="Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer",
                    purpose="Inspect active IP addressing and DNS servers in read-only mode.",
                    read_only_verified=True,
                    script_path="scripts/diagnostics/Get-WorkstationNetworkAudit.ps1",
                ),
                PowerShellCommand(
                    title="Inspect Recent System Event Logs",
                    command="Get-WinEvent -LogName System -MaxEvents 10 | Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message",
                    purpose="Collect latest system error events without modifying host configuration.",
                    read_only_verified=True,
                    script_path="scripts/diagnostics/Get-WorkstationNetworkAudit.ps1",
                ),
            ]

        return LLMAnalysisDraft(
            itil_category=category,
            itil_subcategory=subcategory,
            priority=priority,
            sla_target=_SLA_BY_PRIORITY[priority],
            escalation_group=escalation_group,
            executive_summary=summary,
            diagnostic_checklist=steps,
            powershell_commands=commands,
            security_notes=security.soc_guidance,
            inference_mode="demo_fallback",
            model_used="demo-fallback/rag-structured-v1",
        )

    @staticmethod
    def _infer_priority(
        text_lower: str,
        doc: KnowledgeDocument | None,
        security: SecurityAssessment,
    ) -> PriorityLevel:
        if security.threat_level == "CRITICAL":
            return "P1"
        p1_markers = (
            "outage",
            "panne totale",
            "checkout down",
            "caisse bloquee",
            "caisse bloquée",
            "all terminals",
            "toutes les caisses",
            "production down",
            "store stopped",
            "magasin bloque",
            "magasin bloqué",
        )
        if any(marker in text_lower for marker in p1_markers):
            return "P1"
        if doc is not None:
            return doc.default_priority
        return "P3"

    @staticmethod
    def _extract_checklist_from_markdown(markdown: str) -> list[DiagnosticStep]:
        """Parse numbered checklist lines from a Markdown runbook."""
        steps: list[DiagnosticStep] = []
        pattern = re.compile(r"^\s*\d+\.\s+\*\*(.+?)\*\*[:\-]?\s*(.+)$", re.MULTILINE)
        for idx, match in enumerate(pattern.finditer(markdown), start=1):
            title = match.group(1).strip()
            body = match.group(2).strip()
            if "Expected:" in body:
                instruction, expected = body.split("Expected:", 1)
            else:
                instruction, expected = body, "Expected baseline confirmed and logged in ticket."
            steps.append(
                DiagnosticStep(
                    step_number=idx,
                    title=title,
                    instruction=instruction.strip().rstrip("."),
                    expected_outcome=expected.strip(),
                )
            )
            if idx >= 5:
                break

        if steps:
            return steps

        return [
            DiagnosticStep(
                step_number=1,
                title="Verify Runbook Preconditions",
                instruction="Review the matched ITSM procedure and confirm affected asset health.",
                expected_outcome="Symptom reproduced and initial telemetry captured.",
            )
        ]

    @staticmethod
    def _extract_powershell_from_markdown(
        markdown: str,
        script_reference: str | None,
    ) -> list[PowerShellCommand]:
        """Extract PowerShell fenced code blocks from a Markdown runbook."""
        commands: list[PowerShellCommand] = []
        block_pattern = re.compile(r"```powershell\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
        for block in block_pattern.findall(markdown):
            pending_comment = "Read-Only Verification Command"
            for raw_line in block.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                if line.startswith("#"):
                    pending_comment = line.lstrip("#").strip()
                    continue
                commands.append(
                    PowerShellCommand(
                        title=pending_comment,
                        command=line,
                        purpose=f"Non-destructive diagnostic check ({pending_comment}).",
                        read_only_verified=True,
                        script_path=script_reference,
                    )
                )
        return commands[:4]
