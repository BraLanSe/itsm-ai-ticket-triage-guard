"""Ollama local LLM adapter with workbook-aligned decision-tree RAG fallback."""

from __future__ import annotations

import asyncio
import json
import logging
import re

import httpx

from app.domain.models import (
    DetectedAcronym,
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

_SYSTEM_PROMPT = """You are a Senior ITIL Service Desk Architect and DevSecOps Triage Assistant for ResortOps/ParkOps.
You ONLY receive GDPR-anonymized ticket text (placeholders like [IPV4_REDACTED], [HOSTNAME_REDACTED], [EMAIL_REDACTED]).
Using the decoded business lexicon, the retrieved internal ITSM decision-tree runbooks, and the local security assessment, output a strict JSON object with these exact keys:
{
  "kb_reference": "string (e.g. KB-RO-TPE-003)",
  "itil_category": "string",
  "itil_subcategory": "string",
  "priority": "P1" | "P2" | "P3" | "P4",
  "sla_target": "string",
  "ci_to_use": "string (exact Configuration Item rule: LBR + terminal, N° NOD, Device ID, or ParkOps app name)",
  "escalation_group": "string (strict canonical lowercase group code from runbook, e.g. euc-field-ops, euc-servicedesk-n1, euc-iam-security, euc-workstation, app-pos-support, app-monetique-support, ops-network, ops-datacenter-itoc, sec-soc-csirt)",
  "escalation_prerequisites": ["string"],
  "executive_summary": "string",
  "n1_troubleshooting_steps": [
    {"step_number": 1, "title": "string", "instruction": "string", "expected_outcome": "string"}
  ],
  "powershell_commands": [
    {"title": "string", "command": "string", "purpose": "string", "script_path": "string or null"}
  ],
  "security_notes": "string"
}
STRICT RULES:
- Include qualification questions in n1_troubleshooting_steps (1 device vs entire site? Wired vs Wi-Fi?).
- Every PowerShell command MUST be 100% read-only (only Get-*, Test-NetConnection, Test-Connection, Resolve-DnsName, Select-Object, Where-Object, Format-Table, ipconfig, dsregcmd, nltest, netsh wlan show).
- NEVER output destructive commands (Set-, Remove-, Stop-, Restart-, Clear-, New-, Add-, Invoke-Expression, or shell chaining).
- Return ONLY valid JSON with no markdown fences."""


class OllamaTriageAdapter:
    """Async Ollama HTTP client with seamless decision-tree RAG fallback when Ollama is offline."""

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
        acronyms: list[DetectedAcronym],
    ) -> LLMAnalysisDraft:
        """Attempt structured analysis via Ollama; fall back cleanly if daemon is unreachable."""
        try:
            ollama_draft = await self._invoke_ollama(sanitized, security, runbooks, acronyms)
            if ollama_draft is not None:
                return ollama_draft
        except Exception as exc:
            logger.info("Ollama unavailable or returned invalid payload (%s); using demo fallback.", exc)

        return self._build_grounded_fallback(sanitized, security, runbooks, acronyms)

    async def _invoke_ollama(
        self,
        sanitized: SanitizationResult,
        security: SecurityAssessment,
        runbooks: list[RetrievedRunbook],
        acronyms: list[DetectedAcronym],
    ) -> LLMAnalysisDraft | None:
        context_blocks: list[str] = []
        for rb in runbooks:
            full_doc = self._documents_by_id.get(rb.doc_id)
            body = full_doc.content if full_doc else rb.excerpt
            prereqs = "; ".join(full_doc.escalation_prerequisites) if full_doc else ""
            context_blocks.append(
                f"### Runbook [{rb.kb_reference}] {rb.title}\n"
                f"Domain: {rb.domain} | Category: {rb.category} | CI: {rb.ci_to_use} | "
                f"Escalation: {rb.escalation_group} | Prerequisites: {prereqs} | Script: {rb.script_reference}\n{body}"
            )

        lexicon_block = (
            "\n".join(f"- {a.acronym} ({a.term}): {a.definition}" for a in acronyms)
            if acronyms
            else "No field acronyms detected."
        )

        user_prompt = (
            f"SANITIZED SUBJECT: {sanitized.sanitized_subject}\n"
            f"SANITIZED REPORTER: {sanitized.sanitized_reporter}\n"
            f"SANITIZED DESCRIPTION:\n{sanitized.sanitized_description}\n\n"
            f"DECODED BUSINESS LEXICON:\n{lexicon_block}\n\n"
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
        raw_steps = parsed.get("n1_troubleshooting_steps") or parsed.get("diagnostic_checklist") or []
        steps = [
            DiagnosticStep(
                step_number=idx + 1,
                title=str(step.get("title", f"Diagnostic Step {idx + 1}")),
                instruction=str(step.get("instruction", "Follow standard L1 verification.")),
                expected_outcome=str(step.get("expected_outcome", "Normal baseline confirmed.")),
            )
            for idx, step in enumerate(raw_steps)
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

        primary_ref = runbooks[0].kb_reference if runbooks else "KB-RO-GEN-000"
        primary_ci = runbooks[0].ci_to_use if runbooks else "Device ID du poste"

        return LLMAnalysisDraft(
            kb_reference=str(parsed.get("kb_reference", primary_ref)),
            itil_category=str(parsed.get("itil_category", "IT Support Incident")),
            itil_subcategory=str(parsed.get("itil_subcategory", "L1 Diagnosis")),
            priority=priority,
            sla_target=str(parsed.get("sla_target", _SLA_BY_PRIORITY[priority])),
            ci_to_use=str(parsed.get("ci_to_use", primary_ci)),
            escalation_group=str(parsed.get("escalation_group", "euc-servicedesk-n1")),
            escalation_prerequisites=[
                str(p) for p in parsed.get("escalation_prerequisites", []) if str(p).strip()
            ],
            executive_summary=str(parsed.get("executive_summary", "Structured triage completed.")),
            n1_troubleshooting_steps=steps,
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
        acronyms: list[DetectedAcronym],
    ) -> LLMAnalysisDraft:
        """Generate a deterministic, decision-tree-grounded resolution sheet when Ollama is offline."""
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
            kb_ref = primary_doc.kb_reference
            category = primary_doc.category
            subcategory = primary_doc.title
            ci_to_use, escalation_group, priority = self._apply_decision_tree_routing(
                combined_lower=combined_lower,
                doc=primary_doc,
                base_priority=priority,
            )
            prerequisites = list(primary_doc.escalation_prerequisites)
            acronym_note = (
                f" Decoded {len(acronyms)} field acronym(s) ({', '.join(a.acronym for a in acronyms[:5])})."
                if acronyms
                else ""
            )
            summary = (
                f"Matched decision-tree runbook {kb_ref} — '{primary_doc.title}' ({primary_doc.domain}). "
                f"Redacted {sanitized.total_redactions} sensitive token(s) before RAG triage.{acronym_note} "
                f"Target group: {escalation_group} | Priority: {priority}."
            )
        else:
            kb_ref = "KB-RO-GEN-000"
            category = "Service Desk Incident"
            subcategory = "General L1 Workstation & Network Triage"
            ci_to_use = "Device ID du PC (étiquette bleue châssis)"
            escalation_group = "euc-servicedesk-n1"
            prerequisites = [
                "Identifiant utilisateur et numéro de téléphone",
                "Device ID du poste (lu sur l'unité centrale, pas l'écran)",
                "Périmètre (1 seul appareil ou plusieurs ?)",
                "Message d'erreur exact",
            ]
            summary = (
                f"Ticket anonymized ({sanitized.total_redactions} PII/infrastructure redaction(s)) "
                f"and pre-qualified as {priority}. Follow baseline L1 checks."
            )
            steps = [
                DiagnosticStep(
                    step_number=1,
                    title="Qualifier le périmètre (1 poste vs multi-utilisateurs)",
                    instruction="Confirmer si l'incident impacte un seul poste ou l'ensemble du site, et préciser filaire vs Wi-Fi.",
                    expected_outcome="Périmètre d'impact et priorité SLA confirmés.",
                ),
                DiagnosticStep(
                    step_number=2,
                    title="Collecter le Device ID et vérifier réseau/DNS",
                    instruction="Relever le Device ID sur l'étiquette bleue du châssis et lancer un contrôle réseau en lecture seule.",
                    expected_outcome="Bail IPv4, passerelle et DNS vérifiés sans modification.",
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
                    purpose="Collect latest system events without modifying host configuration.",
                    read_only_verified=True,
                    script_path="scripts/diagnostics/Get-WorkstationNetworkAudit.ps1",
                ),
            ]

        return LLMAnalysisDraft(
            kb_reference=kb_ref,
            itil_category=category,
            itil_subcategory=subcategory,
            priority=priority,
            sla_target=_SLA_BY_PRIORITY[priority],
            ci_to_use=ci_to_use,
            escalation_group=escalation_group,
            escalation_prerequisites=prerequisites,
            executive_summary=summary,
            n1_troubleshooting_steps=steps,
            powershell_commands=commands,
            security_notes=security.soc_guidance,
            inference_mode="demo_fallback",
            model_used="demo-fallback/rag-decision-tree-v2",
        )

    @staticmethod
    def _apply_decision_tree_routing(
        combined_lower: str,
        doc: KnowledgeDocument,
        base_priority: PriorityLevel,
    ) -> tuple[str, str, PriorityLevel]:
        """Apply specialized workbook decision trees (1 device vs all site, wired vs Wi-Fi, generic AD)."""
        ci = doc.ci_to_use
        group = doc.escalation_group
        priority = base_priority

        # VIP priority rule prevails over all non-security routing rules
        if re.search(r"\bvip\b", combined_lower) and doc.doc_id != "KB-SOC-901":
            return (ci, "euc-vip-support", "P1")

        # TPE decision tree (KB-TPE-103)
        if doc.doc_id == "KB-TPE-103":
            if any(
                m in combined_lower
                for m in ("tous les tpe", "all tpe", "plusieurs points de vente", "tous les paiements", "ensemble des tpe")
            ):
                return ("ParkOps REVELATION (Monétique Multi-TPE)", "app-monetique-support", "P1")
            if "guestpass" in combined_lower and ("cb ok" in combined_lower or "carte bancaire ok" in combined_lower):
                return ("LBR + N° de caisse + élément impacté", "app-pos-support", "P2")
            return ("LBR + N° de caisse + Device ID TPE (PAX Q30/A920)", "euc-field-ops", "P1" if "bloque" in combined_lower or "panne" in combined_lower else "P2")

        # Tablet Wi-Fi & Bluetooth decision tree (KB-TAB-104)
        if doc.doc_id == "KB-TAB-104":
            if any(
                m in combined_lower
                for m in ("toutes les tablettes", "multi-tablettes", "plusieurs tablettes", "ensemble des tablettes", "all tablets")
            ):
                return ("ParkOps WIFI-PARK ou WIFI-HOTEL (Production)", "ops-network", "P1")
            if any(m in combined_lower for m in ("a920", "clotur", "clôtur", "paiement", "transaction")):
                return ("Device ID tablette + LBR + Device ID TPE A920", "app-monetique-support", "P2")
            return ("Device ID de la tablette + LBR / N° terminal", "euc-field-ops", "P2")

        # POS Revelation Offline / Hardware decision tree (KB-POS-101)
        if doc.doc_id == "KB-POS-101":
            if any(m in combined_lower for m in ("plusieurs pos", "toutes les caisses", "zone", "reseau bureaux")):
                return ("ParkOps REVELATION / Réseau Zone POS", "ops-network", "P1")
            if any(m in combined_lower for m in ("ecran noir", "écran noir", "imprimante", "tiroir", "scanner", "msr", "materiel", "matériel", "un seul pos")):
                return ("LBR + N° de caisse + élément impacté (ou 000000-POS)", "euc-field-ops", priority)

        # IAM / Active Directory decision tree (KB-IAM-201)
        if doc.doc_id == "KB-IAM-201":
            if any(m in combined_lower for m in ("generique", "générique", "generic")):
                return ("ParkOps Active Directory (Compte Générique)", "euc-servicedesk-n1", "P2")
            if any(m in combined_lower for m in ("hors domaine", "plus sur le domaine", "not on domain")):
                return ("Device ID du PC (étiquette bleue châssis)", "euc-field-ops", "P2")
            if any(m in combined_lower for m in ("reactivation", "réactivation", "reactiver", "réactiver")):
                return ("ParkOps Active Directory", "euc-iam-security", "P2")
            if "myid" in combined_lower and "expir" in combined_lower:
                return ("MyID", "app-global-iam", "P2")

        # BitLocker decision tree (KB-BIT-202)
        if doc.doc_id == "KB-BIT-202":
            return ("Device ID du PC (étiquette bleue sur le châssis)", "euc-workstation", "P2")

        # VPN BIG-IP decision tree (KB-NET-203)
        if doc.doc_id == "KB-NET-203":
            if any(m in combined_lower for m in ("plusieurs utilisateurs", "multi-utilisateurs", "tous les utilisateurs")):
                return ("VPN BIG-IP Edge Client (Multi-Utilisateurs)", "ops-datacenter-itoc", "P1")
            if "wifi" in combined_lower or "wi-fi" in combined_lower:
                return ("ParkOps WIFI-PARK ou WIFI-HOTEL (Production)", "euc-field-ops", "P2")

        return (ci, group, priority)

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
            "tous les tpe",
            "toutes les tablettes",
            "multi-tablettes",
            "toutes les caisses",
            "tous les paiements",
            "incident majeur",
            "production down",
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
                instruction, expected = body, "Résultat nominal vérifié et consigné dans le ticket."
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
                title="Qualifier le périmètre (1 appareil vs tout le site)",
                instruction="Vérifier l'étendue de la panne et la connectivité (filaire vs Wi-Fi) avant escalade.",
                expected_outcome="Périmètre et CI exact validés.",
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

    async def refine_servicenow_draft(
        self,
        *,
        raw_notes: str,
        target_language: str,
        mode: str,
        parsed_fields: dict[str, object],
        baseline_draft: dict[str, str],
    ) -> dict[str, str] | None:
        """Optionally polish ServiceNow prose via local Ollama with strict anti-hallucination JSON rules.

        Returns None immediately when Ollama is offline or produces invalid JSON so callers
        seamlessly keep the deterministic spell-checked draft.
        """
        lang_name = "ENGLISH" if target_language == "en" else "FRENCH"
        system_prompt = (
            "You are a Senior IT Service Desk Editor preparing a ServiceNow Incident draft.\n"
            f"STRICT LANGUAGE RULE: Write ALL values in professional, natural, typo-free {lang_name}.\n"
            "STRICT ANTI-HALLUCINATION RULES:\n"
            "- NEVER invent commands, tools (no cleanmgr, DISM, SFC, gpupdate, net use, reboot, swap) unless explicitly present in raw_notes or parsed_fields.\n"
            "- NEVER invent or alter IDs, phone numbers, INC numbers, device IDs, amounts, or group names.\n"
            "- Fix all spelling mistakes, typos, and ALL-CAPS text into clean, concise professional prose.\n"
            "- Keep the exact numbered section structure used in baseline_draft.description.\n"
            "- Keep short_description under 140 characters.\n"
            "Return ONLY a valid JSON object with exact keys: "
            '{"short_description": "...", "description": "...", "work_notes": "...", "close_notes": "..."}.'
        )
        user_payload = json.dumps(
            {
                "target_language": target_language,
                "mode": mode,
                "raw_notes": raw_notes,
                "parsed_fields": parsed_fields,
                "baseline_draft": baseline_draft,
            },
            ensure_ascii=False,
        )

        payload = {
            "model": self._model,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        }

        try:
            timeout = httpx.Timeout(connect=0.5, read=min(self._timeout, 10.0), write=2.0, pool=1.0)
            async with httpx.AsyncClient(
                timeout=timeout,
                trust_env=False,
                transport=self._transport,
            ) as client:
                response = await asyncio.wait_for(
                    client.post(f"{self._base_url}/api/chat", json=payload),
                    timeout=min(self._timeout, 10.0),
                )
                response.raise_for_status()
                body = response.json()
        except Exception as exc:
            logger.debug("Ollama ServiceNow refiner unavailable (%s); using deterministic draft.", exc)
            return None

        raw_content = str(body.get("message", {}).get("content", "")).strip()
        if not raw_content:
            return None
        try:
            parsed = json.loads(raw_content)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None

        short_desc = str(parsed.get("short_description", "")).strip()
        desc = str(parsed.get("description", "")).strip()
        work_notes = str(parsed.get("work_notes", "")).strip()
        close_notes = str(parsed.get("close_notes", "")).strip()
        if len(short_desc) < 5 or len(desc) < 15:
            return None

        return {
            "short_description": short_desc[:160],
            "description": desc,
            "work_notes": work_notes,
            "close_notes": close_notes,
        }
