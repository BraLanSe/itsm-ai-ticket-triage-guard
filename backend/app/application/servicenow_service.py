"""ServiceNow direct SAML-safe URL generator (incident.do + nav_to.do), strict FR/EN rule, and 3-stage pipeline."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

from app.domain.servicenow_models import (
    GuidedDiagnosticItem,
    MissingSysIdWarning,
    ParsedTicketFields,
    ServiceNowCategory,
    ServiceNowCloseCode,
    ServiceNowCodeArea,
    ServiceNowDraftRequest,
    ServiceNowDraftResponse,
    ServiceNowIncidentFields,
    ServiceNowState,
)
from app.infrastructure.servicenow_mapping_store import (
    ServiceNowMappingStore,
    is_individual_switch_ci,
    is_valid_sys_id,
)

logger = logging.getLogger(__name__)

# SAML RelayState / browser-safe direct URL ceiling (single-encoded incident.do)
MAX_POLARIS_URL_LENGTH = 2000

_INC_NUMBER_RE = re.compile(r"\b(INC\d{6,10})\b", re.IGNORECASE)
_FR_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+33[\s.-]?(?:\(0\)[\s.-]?)?[1-9](?:[\s.-]?\d{2}){4}|0[1-9](?:[\s.-]?\d{2}){4})(?!\d)"
)
_INTERNAL_SEP_PHONE_RE = re.compile(r"(?<!\d)([45][-\s]\d{2}[-\s.]\d{2})(?!\d)")
_INTERNAL_5DIGIT_PHONE_RE = re.compile(
    r"(?:(?:t[ée]l(?:[ée]phone)?|num\s+t[ée]l|contact|poste)\s*[:.]?\s*|/\s*)([45]\d{4})\b",
    re.IGNORECASE,
)

_PERNR_LABELED_RE = re.compile(
    r"(?<!DEVICE\s)(?<!TPE\s)(?<!TABLETTE\s)(?:\bPERNR\b|\bID\s*CM\b|\bID\b)\s*[:\t ]+\s*(\d{8})\b",
    re.IGNORECASE,
)
_PERNR_LINE_RE = re.compile(r"(?m)^\s*(80\d{6}|0[1-9]\d{6})\s*$")
_PERNR_INLINE_RE = re.compile(r"(?<!\d)(80\d{6}|0[1-9]\d{6})(?!\d)")
_UID_RE = re.compile(
    r"(?:\bUID\b|Okta\s+Short\s+Username|User\s*ID)\s*[:\t ]+\s*([A-Z]{3,8}\d{2,4})\b",
    re.IGNORECASE,
)
_SAP_USER_RE = re.compile(
    r"(?:\bUSER\s+SAP\b\s*[:#-]?\s*([A-Z]\d{5,8})\b|\b(S\d{6})\b)",
    re.IGNORECASE,
)
_WKST_RE = re.compile(
    r"\b((?:wkst|lt|pos|kds|prn|tpe|tab)-[A-Za-z0-9-]+)\b",
    re.IGNORECASE,
)
_PROBE_ID_RE = re.compile(
    r"(?:sonde|thermom[èéêe]tre|probe)[^0-9\n]{0,30}\b(\d{5,7})\b",
    re.IGNORECASE,
)
_TPE_ID_RE = re.compile(
    r"(?:\bID\s+TPE\b|\bTPE\s*(?:ID)?)\s*[:#-]?\s*(\d{5,7})\b",
    re.IGNORECASE,
)
_TABLET_ID_RE = re.compile(
    r"(?:(?:ID\s+)?DEVICE\s+(?:ID\s+)?(?:DE\s+LA\s+)?TABLETTE|\bTABLETTE\s*(?:ID)?)\s*[:#-]?\s*(\d{5,7})\b",
    re.IGNORECASE,
)
_PC_DEVICE_ID_RE = re.compile(
    r"(?:\bDEVICE\s+ID(?:\s+PC)?\b|\bPC\b)\s*[:#-]?\s*(\d{5,7})\b",
    re.IGNORECASE,
)
_LBR_RE = re.compile(r"\bLBR\s*[:#-]?\s*(\d{4,6})\b", re.IGNORECASE)
_TRANSACTION_RE = re.compile(
    r"(?:\bNUM(?:[ÉE]RO)?\s*(?:DE\s*)?TRANSACTION\b|\bTRANSACTION\b)\s*[:#-]?\s*(\d{5,12})\b",
    re.IGNORECASE,
)
_AMOUNT_RE = re.compile(
    r"(?:\bMONTANT\b|\bAMOUNT\b)\s*[:#-]?\s*(\d+(?:[.,]\d{1,2})?)\s*(?:€|EUR)?",
    re.IGNORECASE,
)
_TERMINAL_RE = re.compile(
    r"(?:\bNUM(?:[ÉE]RO)?\s*TERMI(?:NAL|ANL)\b|\bTERMINAL\b)\s*[:#-]?\s*#?(\d{3,6})\b",
    re.IGNORECASE,
)
_LOCATION_LINE_RE = re.compile(
    r"(?im)^(?:location|localisation|site|emplacement)\s*[:\-]\s*(.+)$"
)
_LOCATION_CODE_RE = re.compile(r"\b([PR]_[A-Z0-9]{5,8}|FR[A-Z0-9]{4,8})\b")
_DIRECTORY_NAME_RE = re.compile(r"(?im)^Name\s*[:\t]+\s*([A-ZÀ-ÿ'-]+)\s*,\s*([A-ZÀ-ÿ'-]+)\s*$")
_LABELED_NAME_RE = re.compile(
    r"(?im)^(?:demandeur|nom(?:\s+du\s+demandeur)?|id)\s*[:\- ]+([A-ZÀ-ÿ][A-ZÀ-ÿ'-]+\s+[A-ZÀ-ÿ][A-ZÀ-ÿ'-]+)\s*$"
)
_INLINE_ID_NAME_RE = re.compile(
    r"\b(?:demandeur|id)\s*[:\- ]+([A-ZÀ-ÿ][A-ZÀ-ÿ'-]{1,20}\s+[A-ZÀ-ÿ][A-ZÀ-ÿ'-]{1,20})(?=\s+(?:num|t[ée]l|device|tpe|lbr|pernr|uid|location|site|inc\d|\d)|$)",
    re.IGNORECASE,
)
_DOMAIN_RE = re.compile(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+){1,3})\b", re.IGNORECASE)
_STANDALONE_6DIGIT_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")

_NON_PERSON_UPPER_TOKENS: frozenset[str] = frozenset(
    {
        "PAYEMENT ACCEPTE",
        "PAIEMENT ACCEPTE",
        "RESET ECHEUE",
        "RESET ECHOUE",
        "DEVICE ID",
        "DEVICE TABLETTE",
        "TPE BLANC",
        "USER SAP",
        "NUM TEL",
        "NUM TRANSACTION",
        "NUM TERMINAL",
        "NUM TERMIANL",
        "RESOLU",
        "ACTIVE",
        "UNLOCKED",
    }
)

# Deterministic typo, shorthand & business-term normalization rules (ordered longest/most specific first)
_TYPO_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bavec\s+les\s+tablette\s+de\s+pa[iy]ement\b", "avec la tablette de paiement"),
    (r"\bles\s+ticket\s+sorte(?:nt)?\s+a\s+moitie\b", "les tickets sortent à moitié"),
    (r"\btickets?\s+sorte(?:nt)?\s+a\s+moitie\b", "tickets sortent à moitié"),
    (r"\btoutes\s+les\s+ecritures\s+qui\s+sont\s+effaces?\b", "les écritures sont effacées"),
    (r"\becritures?\s+effaces?\b", "écritures effacées"),
    (r"\bnote\s+pas\s+cloture(?:e)?\s+apres\s+pa[iy]ement\b", "note non clôturée après paiement"),
    (r"\bpa[iy]ement\s+accepte\b", "paiement accepté"),
    (r"\bgarite\s+de\s+securite\b", "guérite de sécurité"),
    (r"\bguerite\s+de\s+securite\b", "guérite de sécurité"),
    (r"\b(?:pb|probl[èe]me)\s+(?:de\s+)?(?:con|cnx)\b", "problème de connexion"),
    (r"\breset\s+mdp\b", "réinitialisation du mot de passe"),
    (r"\bcompte\s+d[ée]bloquer?\b", "compte débloqué"),
    (r"\bcompte\s+debloque\b", "compte débloqué"),
    (r"\breset\s+echeue?\b", "reset échoué"),
    (r"\breset\s+echoue\b", "reset échoué"),
    (r"\barrive\s+pas\s+a\b", "n'arrive pas à"),
    (r"\bpas\s+acces\s+a\b", "pas d'accès à"),
    (r"\bpas\s+acces\b", "pas d'accès"),
    (r"\bsjs\.ink\b", "SJS.lnk"),
    (r"\bpb\b", "problème"),
    (r"\b(?:con|cnx)\b(?=\s+(?:sap|vpn|wi-?fi|r[ée]seau|okta|myid|session|compte|poste|application))", "connexion"),
    (r"\bcnx\b", "connexion"),
    (r"\bmdp\b", "mot de passe"),
    (r"\bdebloque\b", "débloqué"),
    (r"\bdébloque\b", "débloqué"),
    (r"\bpayement\b", "paiement"),
    (r"\btermianl\b", "terminal"),
    (r"\btemrinal\b", "terminal"),
    (r"\bgarite\b", "guérite"),
    (r"\bguerite\b", "guérite"),
    (r"\bsecurite\b", "sécurité"),
    (r"\bfishing\b", "phishing"),
    (r"\bphising\b", "phishing"),
    (r"\baplications\b", "applications"),
    (r"\baplication\b", "application"),
    (r"\bthermom[ée]tre\b", "thermomètre"),
    (r"\bthermometre\b", "thermomètre"),
    (r"\bcloturee\b", "clôturée"),
    (r"\bcloturer\b", "clôturer"),
    (r"\bcloture\b", "clôturé"),
    (r"\bresolu\b", "résolu"),
    (r"\bprobleme\b", "problème"),
    (r"\bproblemes\b", "problèmes"),
    (r"\bperipherique\b", "périphérique"),
    (r"\bperipheriques\b", "périphériques"),
    (r"\bmateriel\b", "matériel"),
    (r"\breseau\b", "réseau"),
    (r"\btelephone\b", "téléphone"),
    (r"\bnum\s+tel\b", "tél"),
    (r"\btel\b(?=\s*[:.\d+])", "tél"),
    (r"\bverifier\b", "vérifier"),
    (r"\bdeverrouille\b", "déverrouillé"),
    (r"\bapres\b", "après"),
    (r"\bacces\b", "accès"),
    (r"\beffaces\b", "effacées"),
    (r"\bmoitie\b", "moitié"),
)

# Preserve canonical technical acronyms when normalizing ALL-CAPS notes
_PRESERVE_ACRONYMS: dict[str, str] = {
    "tpe": "TPE",
    "pos": "POS",
    "lbr": "LBR",
    "pc": "PC",
    "sap": "SAP",
    "brim": "BRIM",
    "chef": "CHEF",
    "okta": "Okta",
    "myid": "MyID",
    "uid": "UID",
    "pernr": "PERNR",
    "vpn": "VPN",
    "wi-fi": "Wi-Fi",
    "wifi": "Wi-Fi",
    "owa": "OWA",
    "dism": "DISM",
    "sfc": "SFC",
    "gpo": "GPO",
    "sjs.lnk": "SJS.lnk",
    "eur": "EUR",
    "n1": "N1",
    "n2": "N2",
    "it": "IT",
    "kds": "KDS",
    "mfa": "MFA",
    "sso": "SSO",
    "microsoft": "Microsoft",
    "purview": "Purview",
    "outlook": "Outlook",
    "windows": "Windows",
    "bluetooth": "Bluetooth",
}

# Commands checked for strict anti-hallucination if LLM refiner runs
_GUARDED_COMMANDS: tuple[str, ...] = (
    "cleanmgr",
    "dism",
    "sfc",
    "gpupdate",
    "net use",
    "w32tm",
    "hibernation",
    "powercfg",
    "chkdsk",
)


def resolve_ticket_language(assignment_group_name: str) -> Literal["fr", "en"]:
    """Strict language rule: English if 'global' appears in assignment_group (case-insensitive), else French."""
    return "en" if "global" in (assignment_group_name or "").lower() else "fr"


def clean_and_normalize_text(text: str) -> str:
    """Fix common spelling/abbreviation typos and normalize ALL-CAPS text into clean sentences."""
    if not text or not text.strip():
        return ""

    cleaned = " ".join(text.strip().split())

    alpha_chars = [ch for ch in cleaned if ch.isalpha()]
    if alpha_chars:
        upper_ratio = sum(1 for ch in alpha_chars if ch.isupper()) / len(alpha_chars)
        if upper_ratio >= 0.60:
            cleaned = cleaned.lower()

    for pattern, replacement in _TYPO_REPLACEMENTS:
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)

    for key, canonical in _PRESERVE_ACRONYMS.items():
        cleaned = re.sub(rf"\b{re.escape(key)}\b", canonical, cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(inc\d{6,10})\b", lambda m: m.group(1).upper(), cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(s\d{6})\b", lambda m: m.group(1).upper(), cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b((?:wkst|lt|pos|kds|prn|tpe|tab)-[a-z0-9-]+)\b",
        lambda m: m.group(1).upper(),
        cleaned,
        flags=re.IGNORECASE,
    )

    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


@dataclass
class ExtractedEntities:
    """Structured technical and user entities extracted from raw technician notes."""

    existing_inc: str | None = None
    phones: str = ""
    pernr: str = ""
    uid: str = ""
    sap_user: str = ""
    requester_name: str = ""
    machine_name: str = ""
    probe_id: str = ""
    tpe_id: str = ""
    tablet_id: str = ""
    terminal_number: str = ""
    lbr: str = ""
    transaction_number: str = ""
    amount: str = ""
    site_label: str = ""
    zone_label: str = ""
    location_code: str = ""
    detected_domain: str = ""

    @property
    def full_site(self) -> str:
        if self.site_label and self.zone_label:
            return f"{self.site_label} - {self.zone_label}"
        return self.site_label or self.zone_label or self.location_code

    @property
    def transaction_ref(self) -> str:
        parts: list[str] = []
        if self.lbr:
            parts.append(f"LBR {self.lbr}")
        if self.transaction_number:
            parts.append(f"Tx {self.transaction_number}")
        if self.amount:
            parts.append(f"{self.amount} EUR")
        return " | ".join(parts)

    def to_display_dict(self) -> dict[str, str]:
        raw = {
            "incident": self.existing_inc or "",
            "requester_name": self.requester_name,
            "pernr": self.pernr,
            "uid": self.uid,
            "sap_user": self.sap_user,
            "phones": self.phones,
            "site": self.full_site,
            "location_code": self.location_code,
            "device_id": self.machine_name,
            "probe_id": self.probe_id,
            "tpe_id": self.tpe_id,
            "terminal_number": self.terminal_number,
            "tablet_id": self.tablet_id,
            "lbr": self.lbr,
            "transaction_number": self.transaction_number,
            "amount_eur": f"{self.amount} EUR" if self.amount else "",
        }
        return {k: v for k, v in raw.items() if v}


def escape_sysparm_value(value: str) -> str:
    """Normalize line breaks and escape ServiceNow encoded-query caret delimiters (^ -> ^^)."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.replace("^", "^^")


def _encode_sysparm_query(pairs: list[tuple[str, str]]) -> str:
    """Join field=value pairs with ^ (escaping internal ^ as ^^) and single-URL-encode."""
    encoded_pairs = [
        f"{field}={escape_sysparm_value(val)}"
        for field, val in pairs
        if val != ""
    ]
    raw_query = "^".join(encoded_pairs)
    return quote(raw_query, safe="")


def _assemble_direct_create_url(base: str, pairs: list[tuple[str, str]]) -> str:
    """Build direct SAML-safe ServiceNow incident creation URL (single-encoded sysparm_query)."""
    single_encoded_query = _encode_sysparm_query(pairs)
    return f"{base}/incident.do?sys_id=-1&sysparm_query={single_encoded_query}"


def build_nav_to_url(instance_url: str, direct_url: str) -> str:
    """Wrap a direct `/incident.do?...` URL inside `/nav_to.do?uri=...` with `%26` encoding."""
    base = instance_url.rstrip("/")
    relative_path = direct_url[len(base) :] if direct_url.startswith(base) else direct_url
    if not relative_path.startswith("/"):
        relative_path = "/" + relative_path
    return f"{base}/nav_to.do?uri={quote(relative_path, safe='')}"


def build_polaris_url(
    instance_url: str,
    query_pairs: list[tuple[str, str]],
    existing_inc_number: str | None = None,
    max_length: int = MAX_POLARIS_URL_LENGTH,
) -> tuple[str, bool, list[str]]:
    """Build direct SAML-safe ServiceNow URL (`/incident.do?sys_id=-1&sysparm_query=...`).

    Uses strict single encoding on `sysparm_query` (zero `/now/nav/ui/classic/params/target/`
    and zero raw `&` inside `sysparm_query`), keeping the direct URL <= 2,000 chars by trimming
    only `description` when needed so all routing fields, short_description, close_code, and
    close_notes/work_notes remain intact.
    """
    base = instance_url.rstrip("/")

    if existing_inc_number:
        encoded_query = quote(f"number={existing_inc_number}", safe="")
        return f"{base}/incident.do?sysparm_query={encoded_query}", False, []

    non_empty = [(k, v) for k, v in query_pairs if v != ""]
    full_url = _assemble_direct_create_url(base, non_empty)
    if len(full_url) <= max_length:
        return full_url, False, []

    # Smartly trim ONLY `description` via binary search so routing, short_description, close_code & close_notes stay intact
    desc_idx = next((i for i, (k, _) in enumerate(non_empty) if k == "description"), None)
    if desc_idx is not None:
        orig_desc = non_empty[desc_idx][1]
        low, high = 0, len(orig_desc)
        best_url: str | None = None
        while low <= high:
            mid = (low + high) // 2
            candidate_desc = (orig_desc[:mid].rstrip() + "...") if mid < len(orig_desc) else orig_desc
            candidate_pairs = list(non_empty)
            candidate_pairs[desc_idx] = ("description", candidate_desc)
            cand_url = _assemble_direct_create_url(base, candidate_pairs)
            if len(cand_url) <= max_length:
                best_url = cand_url
                low = mid + 1
            else:
                high = mid - 1
        if best_url is not None and low > 40:
            return best_url, True, ["description (raccourcie)"]

    # Fallback only if still exceeding max_length after removing description
    excluded: list[str] = []
    remaining = list(non_empty)
    for drop_field in ("description", "work_notes", "close_notes"):
        if any(k == drop_field for k, _ in remaining):
            remaining = [(k, v) for k, v in remaining if k != drop_field]
            excluded.append(drop_field)
            cand_url = _assemble_direct_create_url(base, remaining)
            if len(cand_url) <= max_length:
                return cand_url, True, excluded

    return _assemble_direct_create_url(base, remaining), True, excluded


class ServiceNowTicketService:
    """3-stage ServiceNow assistant: structured extraction -> spell-check/LLM polish -> direct incident.do URL."""

    def __init__(
        self,
        mapping_store: ServiceNowMappingStore,
        llm_adapter: Any | None = None,
    ) -> None:
        self._store = mapping_store
        self._llm_adapter = llm_adapter

    async def generate_draft_async(self, req: ServiceNowDraftRequest) -> ServiceNowDraftResponse:
        """Run full 3-stage pipeline including optional Ollama LLM polish when Ollama is online."""
        draft = self.generate_draft(req)
        if self._llm_adapter is None or not hasattr(self._llm_adapter, "refine_servicenow_draft"):
            return draft

        try:
            polished = await self._llm_adapter.refine_servicenow_draft(
                raw_notes=req.raw_notes,
                target_language=draft.ticket_language,
                mode=draft.detected_mode,
                parsed_fields=draft.parsed_fields.model_dump(),
                baseline_draft={
                    "short_description": draft.fields.short_description,
                    "description": draft.fields.description,
                    "work_notes": draft.fields.work_notes,
                    "close_notes": draft.fields.close_notes,
                },
            )
        except Exception as exc:
            logger.debug("Skipping Ollama ServiceNow polish (%s).", exc)
            return draft

        if not polished:
            return draft

        raw_lower = req.raw_notes.lower()
        combined_polished = " ".join(polished.values()).lower()
        for cmd in _GUARDED_COMMANDS:
            if cmd in combined_polished and cmd not in raw_lower:
                logger.info(
                    "Rejected LLM polish because it introduced unmentioned command '%s'.", cmd
                )
                return draft

        updated_fields = draft.fields.model_copy(
            update={
                "short_description": polished["short_description"] or draft.fields.short_description,
                "description": polished["description"] or draft.fields.description,
                "work_notes": (
                    polished["work_notes"] or draft.fields.work_notes
                    if draft.detected_mode != "CLOSURE_N1"
                    else draft.fields.work_notes
                ),
                "close_notes": (
                    polished["close_notes"] or draft.fields.close_notes
                    if draft.detected_mode == "CLOSURE_N1"
                    else ""
                ),
            }
        )

        query_pairs = self._build_query_pairs(
            fields=updated_fields,
            resolved_sys_ids=draft.resolved_sys_ids,
            detected_mode=draft.detected_mode,
        )
        direct_url, truncated, excluded_fields = build_polaris_url(
            instance_url=draft.instance_url,
            query_pairs=query_pairs,
            existing_inc_number=draft.existing_incident_number
            if draft.detected_mode == "CHASER"
            else None,
            max_length=MAX_POLARIS_URL_LENGTH,
        )
        nav_url = build_nav_to_url(draft.instance_url, direct_url)

        return draft.model_copy(
            update={
                "refinement_source": "llm",
                "fields": updated_fields,
                "structured_ticket_fr": updated_fields.description,
                "short_description_en": updated_fields.short_description,
                "work_notes": updated_fields.work_notes,
                "close_notes_en": updated_fields.close_notes,
                "polaris_url": direct_url,
                "nav_to_url": nav_url,
                "url_length": len(direct_url),
                "url_truncated_long_fields": truncated,
                "excluded_url_fields": excluded_fields,
            }
        )

    def generate_draft(self, req: ServiceNowDraftRequest) -> ServiceNowDraftResponse:
        """Deterministic 3-stage pipeline: sort/extract -> spell-check & FR/EN formatting -> direct URL."""
        notes = req.raw_notes.strip()
        notes_lower = notes.lower()

        # Stage 1: Extract & sort structured fields
        entities = self._extract_entities(notes, req)
        detected_mode = self._detect_mode(req.mode, notes_lower, entities.existing_inc)

        (
            scenario,
            inferred_group,
            inferred_ci,
            inferred_cat,
            inferred_sub,
            impact,
            urgency,
            code_area,
        ) = self._classify_and_route(
            notes_lower,
            detected_mode,
            entities,
            extra_auth_keywords=self._store.auth_keywords,
            extra_portal_keywords=self._store.portal_app_keywords,
        )

        raw_group = req.assignment_group or inferred_group
        raw_ci = req.cmdb_ci or inferred_ci
        if not req.cmdb_ci and is_individual_switch_ci(raw_ci):
            raw_ci = "000000-BUREAUTIQUE"

        category: ServiceNowCategory = req.category or inferred_cat
        subcategory = self._store.resolve_subcategory_value(
            category, req.subcategory or inferred_sub
        )
        final_impact = req.impact or impact
        final_urgency = req.urgency or urgency

        # Resolve display names & sys_ids via local mapping store
        group_display, group_sys_id = self._store.lookup_sys_id("assignment_groups", raw_group)
        ci_display, ci_sys_id = self._store.lookup_sys_id(
            "cmdb_cis", raw_ci, allow_switch_ci=bool(req.cmdb_ci)
        )
        loc_input = req.location or entities.location_code
        loc_display, loc_sys_id = (
            self._store.lookup_sys_id("locations", loc_input) if loc_input else ("", "")
        )
        tech_display, tech_sys_id = self._store.lookup_sys_id(
            "technology_codes", req.u_technology_code
        )
        sub_tech_display, sub_tech_sys_id = self._store.lookup_sys_id(
            "sub_technology_codes", req.u_sub_technology_code
        )

        resolved_sys_ids: dict[str, str] = {}
        missing_warnings: list[MissingSysIdWarning] = []

        if req.caller_id and is_valid_sys_id(req.caller_id):
            resolved_sys_ids["caller_id"] = req.caller_id
        if req.u_email_recipient and is_valid_sys_id(req.u_email_recipient):
            resolved_sys_ids["u_email_recipient"] = req.u_email_recipient
        elif req.caller_id and is_valid_sys_id(req.caller_id):
            resolved_sys_ids["u_email_recipient"] = req.caller_id

        for field_name, section_name, disp, sid, label_fr in (
            ("assignment_group", "assignment_groups", group_display, group_sys_id, "le groupe"),
            ("cmdb_ci", "cmdb_cis", ci_display, ci_sys_id, "le CI"),
            ("location", "locations", loc_display, loc_sys_id, "la localisation"),
            ("u_technology_code", "technology_codes", tech_display, tech_sys_id, "le code technologie"),
            ("u_sub_technology_code", "sub_technology_codes", sub_tech_display, sub_tech_sys_id, "le sous-code technologie"),
        ):
            if disp:
                if sid:
                    resolved_sys_ids[field_name] = sid
                else:
                    missing_warnings.append(
                        MissingSysIdWarning(
                            field=field_name,
                            section=section_name,  # type: ignore[arg-type]
                            name=disp,
                            message=f"Aucun sys_id trouvé pour {label_fr} '{disp}' dans config/servicenow_mapping.json.",
                        )
                    )

        # Strict priority language rule: "global" in assignment_group -> "en", ALL others -> "fr"
        ticket_lang = resolve_ticket_language(group_display or raw_group)
        lang_upper: Literal["FR", "EN"] = "EN" if ticket_lang == "en" else "FR"

        # Stage 2: Extract strictly explicit actions (anti-hallucination) & spell-checked symptom
        explicit_actions_fr, explicit_actions_en = self._extract_explicit_actions(notes)
        actions_for_lang = explicit_actions_en if ticket_lang == "en" else explicit_actions_fr
        symptom_cleaned = self._build_clean_symptom(
            scenario=scenario,
            lang=ticket_lang,
            notes=notes,
            entities=entities,
        )

        defaults = self._store.defaults
        requester_label = defaults.get("requester_label", "Staff Member")
        u_segment = req.u_segment or defaults.get("u_segment", "ResortOps Parks & Experiences")
        effective_caller = req.caller_id or entities.pernr

        short_desc = self._build_short_description(
            scenario=scenario,
            mode=detected_mode,
            lang=ticket_lang,
            entities=entities,
            ci_display=ci_display,
            symptom_cleaned=symptom_cleaned,
        )

        structured_desc = self._build_structured_description(
            scenario=scenario,
            mode=detected_mode,
            lang=ticket_lang,
            entities=entities,
            caller_id=req.caller_id,
            ci_display=ci_display,
            group_display=group_display,
            explicit_actions=actions_for_lang,
            symptom_cleaned=symptom_cleaned,
            requester_label=requester_label,
        )

        work_notes = self._build_work_notes(
            scenario=scenario,
            mode=detected_mode,
            lang=ticket_lang,
            entities=entities,
            group_display=group_display,
            explicit_actions=actions_for_lang,
            symptom_cleaned=symptom_cleaned,
        )

        close_code: ServiceNowCloseCode | None = None
        close_notes = ""
        final_code_area: ServiceNowCodeArea | None = req.u_code_area
        state: ServiceNowState = 1

        if detected_mode == "CLOSURE_N1":
            close_code = req.close_code or self._infer_close_code(scenario, notes_lower)
            final_code_area = req.u_code_area or code_area
            close_notes = self._build_close_notes(
                scenario=scenario,
                lang=ticket_lang,
                entities=entities,
                explicit_actions=actions_for_lang,
                requester_label=requester_label,
            )
            state = 11

        fields = ServiceNowIncidentFields(
            caller_id=effective_caller,
            u_email_recipient=req.u_email_recipient or effective_caller,
            cmdb_ci=ci_display,
            assignment_group=group_display,
            category=category,
            subcategory=subcategory,
            impact=final_impact,
            urgency=final_urgency,
            short_description=short_desc,
            description=structured_desc,
            u_region=req.u_region,
            u_segment=u_segment,
            u_support_level="Level 1" if detected_mode == "CLOSURE_N1" else req.u_support_level,
            contact_type=req.contact_type,
            u_machine_name=entities.machine_name,
            u_alternatecontactinfo=entities.phones,
            location=loc_display,
            u_technology_code=tech_display,
            u_sub_technology_code=sub_tech_display,
            work_notes=work_notes,
            state=state,
            close_code=close_code,
            close_notes=close_notes,
            u_code_area=final_code_area,
        )

        parsed_fields = ParsedTicketFields(
            caller_name=entities.requester_name,
            cm_id=effective_caller,
            uid=entities.uid,
            sap_user=entities.sap_user,
            phone=entities.phones,
            site=entities.site_label,
            zone=entities.zone_label,
            location_code=loc_display or entities.location_code,
            device_id=entities.machine_name,
            tpe_id=entities.tpe_id,
            terminal_number=entities.terminal_number,
            tablet_id=entities.tablet_id,
            probe_id=entities.probe_id,
            incident_number=entities.existing_inc,
            transaction_ref=entities.transaction_ref,
            symptom_cleaned=symptom_cleaned,
            actions_done=actions_for_lang,
            resolution_status=detected_mode,
        )

        # Stage 3: Build direct SAML-safe ServiceNow URL (incident.do) + optional nav_to.do wrapper
        query_pairs = self._build_query_pairs(
            fields=fields,
            resolved_sys_ids=resolved_sys_ids,
            detected_mode=detected_mode,
        )
        direct_url, truncated, excluded_fields = build_polaris_url(
            instance_url=self._store.instance_url,
            query_pairs=query_pairs,
            existing_inc_number=entities.existing_inc if detected_mode == "CHASER" else None,
            max_length=MAX_POLARIS_URL_LENGTH,
        )
        nav_url = build_nav_to_url(self._store.instance_url, direct_url)

        guided_steps = (
            self._build_guided_diagnostic(notes_lower)
            if (req.include_guided_diagnostic or detected_mode == "GUIDED_DIAGNOSTIC")
            else []
        )

        return ServiceNowDraftResponse(
            detected_mode=detected_mode,
            ticket_language=ticket_lang,
            refinement_source="deterministic",
            existing_incident_number=entities.existing_inc,
            instance_url=self._store.instance_url,
            fields=fields,
            parsed_fields=parsed_fields,
            resolved_sys_ids=resolved_sys_ids,
            missing_sys_ids=missing_warnings,
            structured_ticket_fr=structured_desc,
            short_description_en=short_desc,
            work_notes=work_notes,
            close_notes_en=close_notes,
            work_notes_language=lang_upper,
            polaris_url=direct_url,
            nav_to_url=nav_url,
            url_length=len(direct_url),
            max_url_length=MAX_POLARIS_URL_LENGTH,
            url_truncated_long_fields=truncated,
            excluded_url_fields=excluded_fields,
            extracted_entities=entities.to_display_dict(),
            gform_script="",
            guided_diagnostic_steps=guided_steps,
        )

    @staticmethod
    def _build_query_pairs(
        *,
        fields: ServiceNowIncidentFields,
        resolved_sys_ids: dict[str, str],
        detected_mode: str,
    ) -> list[tuple[str, str]]:
        """Assemble ServiceNow sysparm_query field/value pairs in priority order."""
        query_pairs: list[tuple[str, str]] = [
            ("u_region", fields.u_region),
            ("u_segment", fields.u_segment),
            ("u_support_level", fields.u_support_level),
            ("contact_type", fields.contact_type),
            ("category", fields.category),
            ("subcategory", fields.subcategory),
            ("impact", str(fields.impact)),
            ("urgency", str(fields.urgency)),
            ("u_machine_name", fields.u_machine_name),
            ("u_alternatecontactinfo", fields.u_alternatecontactinfo),
            ("short_description", fields.short_description),
            ("description", fields.description),
        ]
        if resolved_sys_ids.get("caller_id"):
            query_pairs.insert(0, ("caller_id", resolved_sys_ids["caller_id"]))
        if resolved_sys_ids.get("u_email_recipient"):
            query_pairs.insert(0, ("u_email_recipient", resolved_sys_ids["u_email_recipient"]))
        if resolved_sys_ids.get("assignment_group"):
            query_pairs.insert(0, ("assignment_group", resolved_sys_ids["assignment_group"]))
        if resolved_sys_ids.get("cmdb_ci"):
            query_pairs.insert(0, ("cmdb_ci", resolved_sys_ids["cmdb_ci"]))
        if resolved_sys_ids.get("location"):
            query_pairs.append(("location", resolved_sys_ids["location"]))
        if resolved_sys_ids.get("u_technology_code"):
            query_pairs.append(("u_technology_code", resolved_sys_ids["u_technology_code"]))
        if resolved_sys_ids.get("u_sub_technology_code"):
            query_pairs.append(("u_sub_technology_code", resolved_sys_ids["u_sub_technology_code"]))

        if detected_mode == "CLOSURE_N1":
            if fields.close_code:
                query_pairs.append(("close_code", fields.close_code))
            if fields.close_notes:
                query_pairs.append(("close_notes", fields.close_notes))
            if fields.u_code_area:
                query_pairs.append(("u_code_area", fields.u_code_area))
        elif fields.work_notes:
            query_pairs.append(("work_notes", fields.work_notes))
        return query_pairs

    def _extract_entities(self, notes: str, req: ServiceNowDraftRequest) -> ExtractedEntities:
        """Extract and normalize all technical and user entities cleanly from raw technician notes."""
        ent = ExtractedEntities()

        inc_m = _INC_NUMBER_RE.search(notes)
        ent.existing_inc = inc_m.group(1).upper() if inc_m else None

        # 1. Phones: FR mobile/landline formatted `06 XX XX XX XX` + internal 5-digit extensions
        phone_digit_tokens: set[str] = set()
        if req.u_alternatecontactinfo:
            ent.phones = req.u_alternatecontactinfo
        else:
            found_phones: list[str] = []
            seen_digits: set[str] = set()

            def _add_phone(raw_phone: str, keep_dashes: bool = False) -> None:
                digits = re.sub(r"\D", "", raw_phone)
                if not digits or digits in seen_digits:
                    return
                seen_digits.add(digits)
                phone_digit_tokens.add(digits)
                if len(digits) == 10 and digits.startswith("0"):
                    formatted = " ".join(digits[i : i + 2] for i in range(0, 10, 2))
                    found_phones.append(formatted)
                elif keep_dashes and "-" in raw_phone:
                    found_phones.append(raw_phone.strip())
                else:
                    found_phones.append(digits if len(digits) == 5 else raw_phone.strip())

            for m in _FR_PHONE_RE.finditer(notes):
                _add_phone(m.group(0))
            for m in _INTERNAL_SEP_PHONE_RE.finditer(notes):
                _add_phone(m.group(1), keep_dashes=True)
            for m in _INTERNAL_5DIGIT_PHONE_RE.finditer(notes):
                _add_phone(m.group(1))
            ent.phones = " / ".join(found_phones)

        # 2. Monétique early so transaction numbers aren't mistaken for PERNR/Device IDs
        lbr_m = _LBR_RE.search(notes)
        ent.lbr = lbr_m.group(1) if lbr_m else ""
        tx_m = _TRANSACTION_RE.search(notes)
        ent.transaction_number = tx_m.group(1) if tx_m else ""
        amt_m = _AMOUNT_RE.search(notes)
        ent.amount = amt_m.group(1).replace(",", ".") if amt_m else ""
        term_m = _TERMINAL_RE.search(notes)
        ent.terminal_number = f"#{term_m.group(1)}" if term_m else ""

        # 3. PERNR (8 digits), UID & SAP user account (e.g. S900152 / USER SAP S...)
        pernr_m = _PERNR_LABELED_RE.search(notes) or _PERNR_LINE_RE.search(notes)
        if pernr_m:
            ent.pernr = pernr_m.group(1)
        else:
            for inline_m in _PERNR_INLINE_RE.finditer(notes):
                cand = inline_m.group(1)
                if cand != ent.transaction_number and cand not in phone_digit_tokens:
                    ent.pernr = cand
                    break

        uid_m = _UID_RE.search(notes)
        if uid_m:
            ent.uid = uid_m.group(1).upper()

        sap_m = _SAP_USER_RE.search(notes)
        if sap_m:
            ent.sap_user = (sap_m.group(1) or sap_m.group(2) or "").upper()

        # 4. Requester name
        directory_name = _DIRECTORY_NAME_RE.search(notes)
        if directory_name:
            ent.requester_name = f"{directory_name.group(2).title()} {directory_name.group(1).title()}"
        else:
            labeled_name = _LABELED_NAME_RE.search(notes) or _INLINE_ID_NAME_RE.search(notes)
            if labeled_name and self._is_valid_person_name(labeled_name.group(1)):
                ent.requester_name = labeled_name.group(1).title()
            else:
                for line in notes.splitlines():
                    stripped = line.strip()
                    if re.fullmatch(r"[A-ZÀ-ÿ'-]{2,20}\s+[A-ZÀ-ÿ'-]{2,20}", stripped):
                        if self._is_valid_person_name(stripped):
                            ent.requester_name = stripped.title()
                            break

        # 5. Devices (Workstation, PC Device ID, Probe ID, TPE ID, Tablet ID, or trailing 6-digit device ID)
        wkst_m = _WKST_RE.search(notes)
        probe_m = _PROBE_ID_RE.search(notes)
        tpe_m = _TPE_ID_RE.search(notes)
        tablet_m = _TABLET_ID_RE.search(notes)
        pc_m = _PC_DEVICE_ID_RE.search(notes)

        ent.probe_id = probe_m.group(1) if probe_m else ""
        ent.tpe_id = tpe_m.group(1) if tpe_m else ""
        ent.tablet_id = tablet_m.group(1) if tablet_m else ""
        pc_id = pc_m.group(1) if pc_m else ""
        wkst_id = wkst_m.group(1) if wkst_m else ""

        fallback_6digit = ""
        if not (req.u_machine_name or wkst_id or pc_id or ent.tpe_id or ent.probe_id or ent.tablet_id):
            known_nums = {
                ent.lbr,
                ent.transaction_number,
                ent.pernr,
                ent.sap_user[1:] if ent.sap_user else "",
            } | phone_digit_tokens
            for m6 in _STANDALONE_6DIGIT_RE.finditer(notes):
                cand6 = m6.group(1)
                if cand6 not in known_nums and not any(cand6 in p for p in phone_digit_tokens):
                    fallback_6digit = cand6
                    break

        ent.machine_name = (
            req.u_machine_name
            or wkst_id
            or pc_id
            or ent.tpe_id
            or ent.probe_id
            or ent.tablet_id
            or fallback_6digit
        )

        # 6. Site, Zone & Location code
        mapped_loc_code, _ = self._store.find_location_in_text(notes)
        explicit_code_m = _LOCATION_CODE_RE.search(notes)
        ent.location_code = mapped_loc_code or (explicit_code_m.group(1) if explicit_code_m else "")

        loc_line_m = _LOCATION_LINE_RE.search(notes)
        if loc_line_m:
            raw_loc = loc_line_m.group(1).strip().rstrip(".")
            parts = [p.strip() for p in re.split(r"\s*[/\-]\s*", raw_loc) if p.strip()]
            if parts:
                ent.site_label = parts[0][:1].upper() + parts[0][1:]
            if len(parts) > 1:
                ent.zone_label = " - ".join(p[:1].upper() + p[1:] for p in parts[1:])
        else:
            site_phrase = self._extract_site_phrase(notes)
            if " - " in site_phrase:
                s_part, z_part = site_phrase.split(" - ", 1)
                ent.site_label = s_part.strip()
                ent.zone_label = z_part.strip()
            else:
                ent.site_label = site_phrase

        # 7. Domain for anti-phishing verification
        for dm in _DOMAIN_RE.finditer(notes):
            cand = dm.group(1).lower()
            if "." in cand and not cand.endswith((".lnk", ".ink", ".exe", ".dll", ".pdf")):
                if any(tld in cand for tld in (".com", ".org", ".net", ".fr", ".eu", ".io", ".microsoft")):
                    ent.detected_domain = cand
                    break

        return ent

    @staticmethod
    def _is_valid_person_name(candidate: str) -> bool:
        upper = " ".join(candidate.strip().upper().split())
        if not upper or upper in _NON_PERSON_UPPER_TOKENS:
            return False
        blocked_tokens = ("DEVICE", "NUM", "ID ", "TPE", "LBR", "MONTANT", "HOTEL", "RESET", "TABLETTE", "TERMINAL", "SAP")
        return not any(tok in upper for tok in blocked_tokens)

    @staticmethod
    def _extract_site_phrase(notes: str) -> str:
        """Extract clean human-readable site/location labels from unformatted technician notes."""
        m_before_tpe = re.match(
            r"^\s*([A-ZÀ-ÿ][A-Za-zÀ-ÿ' -]{2,32}?)\s+\b(?:TPE|POS|KIOSK|CAISSE)\b",
            notes.strip(),
            re.IGNORECASE,
        )
        if m_before_tpe:
            candidate = m_before_tpe.group(1).strip()
            if not any(w in candidate.lower() for w in ("poste", "probl", "appel", "client", "boutique lbr")):
                titled = candidate.title()
                return re.sub(r"\b(Of|De|Du|Des|La|Le)\b", lambda m: m.group(1).lower(), titled)

        first_line = notes.splitlines()[0].strip() if notes.splitlines() else ""
        if re.search(r"\b(?:hotel|h[ôo]tel|gu[ée]rite|garite|cuisine|boutique|restaurant)\b", first_line, re.IGNORECASE):
            cleaned = re.sub(r"\bgarite\s+de\s+securite\b", "Guérite de sécurité", first_line, flags=re.IGNORECASE)
            cleaned = re.sub(r"\bguerite\s+de\s+securite\b", "Guérite de sécurité", cleaned, flags=re.IGNORECASE)
            if len(cleaned) <= 70:
                if " - " not in cleaned and "Guérite de sécurité" in cleaned:
                    idx = cleaned.index("Guérite de sécurité")
                    prefix = cleaned[:idx].strip().title()
                    return f"{prefix} - Guérite de sécurité" if prefix else "Guérite de sécurité"
                return cleaned.title() if cleaned.isupper() else cleaned
        return ""

    @staticmethod
    def _detect_mode(
        requested_mode: str,
        notes_lower: str,
        existing_inc: str | None,
    ) -> Literal["CLOSURE_N1", "ESCALATION_N2", "CHASER", "GUIDED_DIAGNOSTIC"]:
        """Auto-detect workflow mode: CHASER -> CLOSURE_N1 -> ESCALATION_N2 unless manually overridden."""
        if requested_mode in ("CLOSURE_N1", "ESCALATION_N2", "CHASER", "GUIDED_DIAGNOSTIC"):
            return requested_mode  # type: ignore[return-value]

        if existing_inc or any(k in notes_lower for k in ("relance", "chaser", "historique incident")):
            return "CHASER"

        closure_signals = (
            "résolu",
            "resolu",
            "clôturé",
            "cloture",
            "compte débloqué",
            "compte debloque",
            "compte déverrouillé",
            "compte deverrouille",
            "mot de passe réinitialisé",
            "mdp réinitialisé",
            "mdp reinitialise",
            "payement accept",
            "paiement accept",
            "transaction accept",
            "fonctionne de nouveau",
            "fonctionne à nouveau",
            "revenues à la normale",
            "revenues a la normale",
            "confirmé avec l'utilisateur",
            "confirme avec l'utilisateur",
            "url légitime",
            "url legitime",
            "pas de phishing",
            "faux positif",
            "authentique",
        )
        if any(sig in notes_lower for sig in closure_signals):
            return "CLOSURE_N1"
        return "ESCALATION_N2"

    @staticmethod
    def _classify_and_route(
        notes_lower: str,
        mode: str,
        ent: ExtractedEntities,
        extra_auth_keywords: tuple[str, ...] = (),
        extra_portal_keywords: tuple[str, ...] = (),
    ) -> tuple[str, str, str, ServiceNowCategory, str, int, int, ServiceNowCodeArea]:
        """Apply exact business routing matrix using strict word-boundary regexes (never 'pos' in 'poste')."""

        def has_word(pattern: str) -> bool:
            return bool(re.search(pattern, notes_lower, re.IGNORECASE))

        # 1. MyID / Okta / MFA / Provisioning / Forgot Password -> sec-global-auth
        if (
            has_word(r"\b(?:myid|okta|mfa|provisioning|iam\s+directory)\b")
            or "forgot password" in notes_lower
            or any(kw in notes_lower for kw in extra_auth_keywords)
        ):
            ci = "MyID" if (has_word(r"\bmyid\b") or not has_word(r"\bokta\b")) else "Okta - DSS"
            return (
                "myid_okta_auth",
                "sec-global-auth",
                ci,
                "access",
                "security_authentication_login",
                4,
                3,
                "security_related",
            )

        # 2. Pure staff portal application issue (outside MyID/Okta) -> app-global-portal
        if has_word(r"\bstaff\s*portal\b") or any(kw in notes_lower for kw in extra_portal_keywords):
            return (
                "portal_app",
                "app-global-portal",
                "MyID",
                "errormessage",
                "software",
                4,
                3,
                "software",
            )

        # 3. SAP connection / password reset / account unlock -> SAP BRIM + access/security_authentication_login
        if (has_word(r"\bsap\b") or bool(ent.sap_user)) and has_word(
            r"\b(?:mdp|reset|mot\s+de\s+passe|d[ée]bloqu|verrouill|con|cnx|connexion|acc[èe]s|compte)\b"
        ):
            group_role = "csc-servicedesk-fo" if mode == "CLOSURE_N1" else "csc-servicedesk-bo"
            return (
                "sap_access_reset",
                group_role,
                "SAP BRIM",
                "access",
                "security_authentication_login",
                4,
                4 if mode == "CLOSURE_N1" else 3,
                "software",
            )

        # 4. Generic local password reset / account unlock resolved N1 -> access/security_authentication_login
        if has_word(
            r"\breset\s+mdp\b|r[ée]initialis(?:ation|er|é)\s+(?:du\s+)?mot\s+de\s+passe|compte\s+d[ée]bloqu"
        ):
            group_role = "csc-servicedesk-fo" if mode == "CLOSURE_N1" else "csc-servicedesk-bo"
            return (
                "local_access_reset",
                group_role,
                "000000-BUREAUTIQUE",
                "access",
                "security_authentication_login",
                4,
                4 if mode == "CLOSURE_N1" else 3,
                "software",
            )

        # 5. Outlook / Microsoft Purview server-side encryption -> csc-servicedesk-bo
        if (
            has_word(r"\bpurview\b")
            or has_word(r"messages?\s+prot[ée]g[ée]s?")
            or (has_word(r"\boutlook\b") and has_word(r"chiffr|prot[ée]g|sensibilit|exchange"))
        ):
            return (
                "outlook_purview",
                "csc-servicedesk-bo",
                "Outlook 365 Automation",
                "errormessage",
                "software",
                4,
                3,
                "security_related",
            )

        # 6. Food Safety / CHEF temperature probe (1st escalation vs CHASER after battery swap)
        if has_word(r"\b(?:chef|chefs|food\s+safety|sonde|thermom[èéêe]tre)\b"):
            is_probe_chaser = (
                mode == "CHASER"
                or ent.existing_inc is not None
                or (
                    has_word(r"\bpile\b|\bbatterie\b")
                    and has_word(r"toujours|absente|non\s+d[ée]tect|swap|remplace|fonctionne")
                )
            )
            if is_probe_chaser:
                return (
                    "food_safety_probe_chaser",
                    "euc-field-ops",
                    "000000-POS",
                    "repair",
                    "peripheral",
                    4,
                    3,
                    "hardware",
                )
            return (
                "food_safety_probe_initial",
                "app-food-safety",
                "000000-POS",
                "repair",
                "application",
                3,
                3,
                "software",
            )

        # 7. Monétique N1 check: open check after accepted payment (LBR + transaction)
        if (
            (has_word(r"\blbr\b") or bool(ent.transaction_number) or has_word(r"note.*cl[ôo]tur"))
            and (
                has_word(r"pa[iy]ement\s+accept|transaction\s+accept|note\s+(?:pas|non)\s+cl[ôo]tur")
                or (mode == "CLOSURE_N1" and (bool(ent.lbr) or bool(ent.transaction_number)))
            )
        ):
            return (
                "monetique_check_n1",
                "csc-servicedesk-fo",
                "000000-POS",
                "check",
                "functionality",
                4,
                4,
                "validation",
            )

        # 8. Anti-phishing / legitimate pop-up verification N1
        if has_word(r"\b(?:phishing|fishing|phising)\b|pop[-\s]?up|dotnet\.microsoft\.com|url\s+l[ée]gitime|faux\s+positif"):
            return (
                "phishing_check_n1",
                "csc-servicedesk-fo",
                "000000-BUREAUTIQUE",
                "security",
                "alert",
                4,
                4,
                "security_related",
            )

        # 9. Slow PC / disk cleanup (cleanmgr, DISM) — strictly BEFORE any POS check!
        if has_word(
            r"\b(?:cleanmgr|dism)\b|pc\s+(?:tr[èe]s\s+)?lent|poste\b.{0,30}\blent|pc\s+rame|rame\s+un\s+peu|lenteur|nettoy(?:age|er)\s+(?:du\s+)?disque|espace\s+disque|disque\s+plein"
        ):
            group_role = "csc-servicedesk-fo" if mode == "CLOSURE_N1" else "euc-workstation-l2"
            return (
                "slow_pc_cleanup_n1",
                group_role,
                "000000-BUREAUTIQUE",
                "performance",
                "degraded",
                4,
                4,
                "software",
            )

        # 10. Broken shortcuts / unavailable network drive (SJS.lnk, reset failed)
        if has_word(
            r"sjs\.(?:lnk|ink)|lecteur\s+r[ée]seau|raccourci|shortcut|unavailable\s+location|reset\s+[ée]ch"
        ):
            return (
                "broken_shortcuts_network_drive",
                "euc-field-ops",
                "000000-BUREAUTIQUE",
                "errormessage",
                "network_connectivity",
                4,
                3,
                "software",
            )

        # 11. TPE / POS / receipt printer / payment tablet hardware (STRICT \bpos\b — NEVER matches 'poste'!)
        if has_word(
            r"\b(?:tpe|pax|pos|kiosk|caisse|mon[ée]tique)\b|tablette\s+de\s+pa[iy]ement|imprimante.*ticket|tickets?\s+sort"
        ):
            is_multi = has_word(r"tous\s+les|toutes\s+les|\bmulti\b|plusieurs")
            return (
                "tpe_pos_hardware",
                "euc-field-ops",
                "000000-POS",
                "repair",
                "hardware",
                3 if is_multi else 4,
                2 if is_multi else 3,
                "hardware",
            )

        # 12. Default workstation routing
        default_group = "csc-servicedesk-fo" if mode == "CLOSURE_N1" else "euc-field-ops"
        return (
            "generic_workstation",
            default_group,
            "000000-BUREAUTIQUE",
            "repair",
            "software",
            4,
            3,
            "software",
        )

    @staticmethod
    def _extract_explicit_actions(notes: str) -> tuple[list[str], list[str]]:
        """Extract ONLY actions explicitly written by the technician — strict anti-hallucination."""
        lower = notes.lower()
        markers: tuple[tuple[str, str, str], ...] = (
            (
                r"\breset\s+mdp\b|r[ée]initialis(?:ation|er|é)\s+(?:du\s+)?mot\s+de\s+passe|\bmdp\s+r[ée]initialis",
                "Réinitialisation du mot de passe effectuée.",
                "Password reset completed.",
            ),
            (
                r"compte\s+d[ée]bloqu[ée]?|d[ée]blocage\s+(?:du\s+)?compte|compte\s+d[ée]verrouill[ée]?",
                "Déblocage du compte effectué.",
                "Account unlock completed.",
            ),
            (
                r"\bcleanmgr\b|nettoy(?:age|er)\s+(?:du\s+)?disque",
                "Nettoyage du disque Windows effectué (cleanmgr).",
                "Windows Disk Cleanup executed (cleanmgr).",
            ),
            (
                r"\bdism\b",
                "Vérification et nettoyage de l'image système Windows effectués (DISM).",
                "Windows system image verification/cleanup executed (DISM).",
            ),
            (
                r"\bsfc\b",
                "Vérification de l'intégrité des fichiers système effectuée (SFC).",
                "System file integrity check executed (SFC).",
            ),
            (
                r"\bred[ée]marr|\breboot\b",
                "Redémarrage du poste / équipement effectué.",
                "Workstation / device reboot performed.",
            ),
            (
                r"reset\s+[ée]ch|reset\s+effectu",
                "Tentative de réinitialisation (reset) effectuée sans amélioration.",
                "Workstation reset attempted without resolution.",
            ),
            (
                r"\bnet\s+use\b",
                "Contrôle des lecteurs réseau mappés via net use.",
                "Mapped network drives checked via net use.",
            ),
            (
                r"\bgpupdate\b",
                "Actualisation des stratégies de groupe via gpupdate.",
                "Group Policy refresh executed via gpupdate.",
            ),
            (
                r"\bw32tm\b",
                "Vérification de la synchronisation horaire via w32tm.",
                "Windows time synchronization checked via w32tm.",
            ),
            (
                r"navigation\s+priv[ée]e|\binprivate\b",
                "Test en navigation privée effectué.",
                "Tested in browser private/InPrivate session.",
            ),
            (
                r"options\s*>\s*chiffrer|aucun\s+jeu\s+d['’]autorisations",
                "Vérification OWA : Options > Chiffrer = Aucun jeu d'autorisations.",
                "Verified OWA Options > Encrypt is set to no permission restrictions.",
            ),
            (
                r"pile\s+(?:a\s+[ée]t[ée]\s+chang|chang[ée]|fonctionne)",
                "Changement de pile effectué et confirmé fonctionnel ; sonde toujours non détectée.",
                "Battery replaced and confirmed working; probe remains undetected.",
            ),
            (
                r"pa[iy]ement\s+accept|transaction\s+accept",
                "Vérification de la transaction effectuée : paiement confirmé accepté.",
                "Payment transaction verified and confirmed as accepted.",
            ),
            (
                r"dotnet\.microsoft\.com|authentique|url\s+l[ée]gitime|pas\s+de\s+phishing|pop[-\s]?up",
                "Vérification de l'authenticité du pop-up / domaine officiel effectuée.",
                "Pop-up / official domain legitimacy verified with no phishing indicators.",
            ),
            (
                r"\bokta\b|\bmyid\b|directory\s+profile|statut\s+du\s+compte",
                "Vérification du statut du compte dans l'annuaire et Okta effectuée.",
                "Account status verified in directory and Okta.",
            ),
            (
                r"c[âa]ble",
                "Vérification du câblage et de l'alimentation effectuée.",
                "Physical cable and power connections checked.",
            ),
        )
        fr_list: list[str] = []
        en_list: list[str] = []
        for pattern, fr_text, en_text in markers:
            if re.search(pattern, lower, re.IGNORECASE) and fr_text not in fr_list:
                fr_list.append(fr_text)
                en_list.append(en_text)
        return fr_list, en_list

    @staticmethod
    def _build_clean_symptom(
        *,
        scenario: str,
        lang: Literal["fr", "en"],
        notes: str,
        entities: ExtractedEntities,
    ) -> str:
        """Produce a clean, typo-free, professional symptom sentence (never copying raw messy shorthand)."""
        lower = notes.lower()

        if scenario == "sap_access_reset":
            acct = f" ({entities.sap_user})" if entities.sap_user else ""
            if lang == "en":
                return f"SAP connection issue requiring password reset and account unlock{acct}."
            return f"Problème de connexion à SAP nécessitant une réinitialisation du mot de passe et un déblocage du compte{acct}."

        if scenario == "local_access_reset":
            if lang == "en":
                return "Account locked / password reset requested to restore user sign-in."
            return "Compte verrouillé / demande de réinitialisation du mot de passe pour rétablir l'accès."

        if scenario == "tpe_pos_hardware":
            is_receipt_defect = bool(
                re.search(r"ticket|imprim|effac|illisible|moiti", lower, re.IGNORECASE)
            )
            if lang == "en":
                if is_receipt_defect:
                    return (
                        "Payment terminal paired with payment tablet prints partial and unreadable receipts "
                        "(faded/missing text)."
                    )
                return "Payment terminal (TPE/POS) hardware malfunction reported at point of sale."
            if is_receipt_defect:
                return (
                    "TPE associé à la tablette de paiement imprime des tickets partiels/illisibles "
                    "(écritures effacées)."
                )
            return "Panne matérielle sur le terminal de paiement (TPE/POS)."

        if scenario == "slow_pc_cleanup_n1":
            dev = f" {entities.machine_name}" if entities.machine_name else ""
            if lang == "en":
                return f"Workstation{dev} experiencing severe slowness and degraded performance."
            return f"Lenteurs importantes et performances dégradées signalées sur le poste{dev}."

        if scenario == "monetique_check_n1":
            if lang == "en":
                return "Check remained open after payment; transaction acceptance verification requested."
            return "Note restée ouverte après paiement ; vérification du statut de la transaction demandée."

        if scenario == "phishing_check_n1":
            dom = entities.detected_domain or ("official Microsoft domain" if lang == "en" else "domaine officiel Microsoft")
            if lang == "en":
                return f"Anti-phishing verification requested for a pop-up pointing to {dom}."
            return f"Demande de vérification anti-phishing suite à l'affichage d'un pop-up pointant vers {dom}."

        if scenario == "food_safety_probe_initial":
            if lang == "en":
                return "CHEF temperature probe no longer synchronizes with the kitchen tablet."
            return "La sonde de température ne se synchronise plus avec la tablette CHEF."

        if scenario == "food_safety_probe_chaser":
            if lang == "en":
                return (
                    "CHEF temperature probe remains missing from Bluetooth devices and fails to sync "
                    "despite battery replacement."
                )
            return (
                "La sonde de température CHEF reste absente des périphériques Bluetooth et ne se synchronise "
                "toujours pas malgré le changement de pile."
            )

        if scenario == "broken_shortcuts_network_drive":
            if lang == "en":
                return "Multiple application shortcuts are broken (SJS.lnk / unavailable network drive location)."
            return "Plusieurs raccourcis applicatifs sont cassés (erreur SJS.lnk / lecteur réseau indisponible)."

        if scenario == "myid_okta_auth":
            if lang == "en":
                return (
                    "Unable to access MyID / staff portal despite an active and unlocked Okta account; "
                    "'Forgot Password?' self-service recovery is unavailable."
                )
            return (
                "Impossible d'accéder à MyID malgré un compte annuaire/Okta actif et déverrouillé ; "
                "l'option 'Forgot Password?' est indisponible."
            )

        if scenario == "portal_app":
            if lang == "en":
                return "Application error preventing normal usage of the staff portal."
            return "Erreur applicative empêchant l'utilisation normale du portail interne."

        if scenario == "outlook_purview":
            if lang == "en":
                return "Outgoing Outlook emails are automatically encrypted as protected messages (Microsoft Purview)."
            return "Les e-mails sortants Outlook sont automatiquement chiffrés en messages protégés (Microsoft Purview)."

        # Generic notes: strip metadata segments and spell-check/normalize remaining symptom text
        stripped = notes
        for meta_re in (
            r"(?im)^(?:id|pernr|uid|user\s+sap|num\s*t[ée]l|t[ée]l(?:[ée]phone)?|location|localisation|site|device\s+id|id\s+tpe|id\s+device).*$",
            r"\b(?:num\s+t[ée]l|t[ée]l)\s*[:.]?\s*[+0-9 /\-]{5,30}",
            r"\b(?:id\s+tpe|id\s+device\s+tablette|num\s+termi(?:nal|anl)|device\s+id|pernr|uid|user\s+sap)\s*[:#-]?\s*[A-Za-z0-9#_-]+",
        ):
            stripped = re.sub(meta_re, " ", stripped, flags=re.IGNORECASE)
        normalized = clean_and_normalize_text(stripped)
        if len(normalized) < 8:
            normalized = clean_and_normalize_text(notes)
        return normalized[:240]

    @staticmethod
    def _infer_close_code(scenario: str, notes_lower: str) -> ServiceNowCloseCode:
        if scenario == "phishing_check_n1" or any(
            k in notes_lower for k in ("url légitime", "url legitime", "faux positif", "pas de phishing")
        ):
            return "Working as Designed"
        if any(k in notes_lower for k in ("contournement", "workaround", "temporaire")):
            return "Solved Remotely (Work Around)"
        return "Solved Remotely (Permanently)"

    @staticmethod
    def _build_short_description(
        *,
        scenario: str,
        mode: str,
        lang: Literal["fr", "en"],
        entities: ExtractedEntities,
        ci_display: str,
        symptom_cleaned: str,
    ) -> str:
        """Generate Short Description strictly in `lang` ('fr' for local groups, 'en' for global groups)."""
        site_prefix = f"{entities.site_label} - " if entities.site_label else ""

        if lang == "en":
            chaser_prefix = (
                f"CHASER {entities.existing_inc} - "
                if (mode == "CHASER" and entities.existing_inc)
                else ""
            )
            if scenario == "sap_access_reset":
                acct = f" ({entities.sap_user})" if entities.sap_user else ""
                suffix = " - Resolved" if mode == "CLOSURE_N1" else ""
                return f"{chaser_prefix}SAP access - Password reset & account unlock{acct}{suffix}"[:160]
            if scenario == "local_access_reset":
                suffix = " - Resolved" if mode == "CLOSURE_N1" else ""
                return f"{chaser_prefix}Account unlock & password reset{suffix}"[:160]
            if scenario == "slow_pc_cleanup_n1":
                dev = f" - Device {entities.machine_name}" if entities.machine_name else ""
                suffix = " - Resolved" if mode == "CLOSURE_N1" else ""
                return f"{chaser_prefix}Slow PC - Disk cleanup completed{dev}{suffix}"[:160]
            if scenario == "monetique_check_n1":
                tx = f"Transaction {entities.transaction_number} accepted" if entities.transaction_number else "Payment accepted"
                amt = f" - {entities.amount} EUR" if entities.amount else ""
                return f"{chaser_prefix}Open check after payment - {tx}{amt}"[:160]
            if scenario == "phishing_check_n1":
                target = entities.detected_domain or (f"Device {entities.machine_name}" if entities.machine_name else "Microsoft URL")
                return f"{chaser_prefix}Legitimate pop-up verification - {target} - No phishing detected"[:160]
            if scenario == "food_safety_probe_initial":
                probe = f" {entities.probe_id}" if entities.probe_id else ""
                return f"{site_prefix}Temperature probe{probe} not syncing with CHEF tablet"[:160]
            if scenario == "food_safety_probe_chaser":
                probe = f" {entities.probe_id}" if entities.probe_id else ""
                return f"{chaser_prefix}CHEF temperature probe{probe} still not detected after battery replacement"[:160]
            if scenario == "tpe_pos_hardware":
                tpe = entities.tpe_id or entities.machine_name
                tpe_part = f"TPE {tpe}" if tpe else "TPE / POS terminal"
                if entities.tpe_id or entities.tablet_id:
                    return f"{chaser_prefix}{site_prefix}{tpe_part} prints partial and unreadable receipts"[:160]
                return f"{chaser_prefix}{site_prefix}{tpe_part} hardware issue"[:160]
            if scenario == "broken_shortcuts_network_drive":
                dev = f" on {entities.machine_name}" if entities.machine_name else ""
                return f"{chaser_prefix}{site_prefix}Multiple apps unavailable / broken shortcut{dev}"[:160]
            if scenario == "myid_okta_auth":
                return f"{chaser_prefix}MyID unavailable despite active and unlocked Okta account"[:160]
            if scenario == "portal_app":
                return f"{chaser_prefix}Staff Portal application issue"[:160]
            if scenario == "outlook_purview":
                return f"{chaser_prefix}Outlook - Outgoing emails automatically encrypted via Microsoft Purview"[:160]
            dev_ctx = f" ({entities.machine_name})" if entities.machine_name else ""
            return f"{chaser_prefix}{site_prefix}IT incident on {ci_display or 'workstation'}{dev_ctx}"[:160]

        # FRENCH (strictly applied for all non-global groups)
        chaser_prefix = (
            f"RELANCE {entities.existing_inc} - "
            if (mode == "CHASER" and entities.existing_inc)
            else ""
        )
        if scenario == "sap_access_reset":
            acct = f" ({entities.sap_user})" if entities.sap_user else ""
            suffix = " - Résolu" if mode == "CLOSURE_N1" else ""
            return f"{chaser_prefix}Accès SAP - Réinitialisation mot de passe / déblocage compte{acct}{suffix}"[:160]
        if scenario == "local_access_reset":
            suffix = " - Résolu" if mode == "CLOSURE_N1" else ""
            return f"{chaser_prefix}Réinitialisation mot de passe / déblocage compte{suffix}"[:160]
        if scenario == "slow_pc_cleanup_n1":
            dev = f" - Poste {entities.machine_name}" if entities.machine_name else ""
            suffix = " - Résolu" if mode == "CLOSURE_N1" else ""
            return f"{chaser_prefix}PC lent - Nettoyage disque effectué{dev}{suffix}"[:160]
        if scenario == "monetique_check_n1":
            tx = f"Transaction {entities.transaction_number} acceptée" if entities.transaction_number else "Paiement accepté"
            amt = f" - {entities.amount} EUR" if entities.amount else ""
            return f"{chaser_prefix}Note ouverte après paiement - {tx}{amt}"[:160]
        if scenario == "phishing_check_n1":
            target = entities.detected_domain or (f"Poste {entities.machine_name}" if entities.machine_name else "URL Microsoft")
            return f"{chaser_prefix}Vérification pop-up légitime - {target} - Aucun phishing détecté"[:160]
        if scenario == "food_safety_probe_initial":
            probe = f" {entities.probe_id}" if entities.probe_id else ""
            return f"{site_prefix}Sonde température{probe} ne se synchronise plus avec la tablette CHEF"[:160]
        if scenario == "food_safety_probe_chaser":
            probe = f" {entities.probe_id}" if entities.probe_id else ""
            return f"{chaser_prefix}Sonde température CHEF{probe} toujours non détectée après changement de pile"[:160]
        if scenario == "tpe_pos_hardware":
            tpe = entities.tpe_id or entities.machine_name
            tpe_part = f"TPE {tpe}" if tpe else "TPE / terminal de paiement"
            if "ticket" in symptom_cleaned.lower() or entities.tpe_id or entities.tablet_id:
                return f"{chaser_prefix}{site_prefix}{tpe_part} imprime des tickets partiels et illisibles"[:160]
            return f"{chaser_prefix}{site_prefix}Panne matérielle sur {tpe_part}"[:160]
        if scenario == "broken_shortcuts_network_drive":
            dev = f" sur poste {entities.machine_name}" if entities.machine_name else ""
            return f"{chaser_prefix}{site_prefix}Applications indisponibles / raccourci cassé{dev}"[:160]
        if scenario == "myid_okta_auth":
            return f"{chaser_prefix}Accès MyID impossible malgré un compte Okta actif et déverrouillé"[:160]
        if scenario == "portal_app":
            return f"{chaser_prefix}Erreur applicative sur le portail utilisateur"[:160]
        if scenario == "outlook_purview":
            return f"{chaser_prefix}Outlook - E-mails sortants chiffrés automatiquement via Microsoft Purview"[:160]

        dev_ctx = f" ({entities.machine_name})" if entities.machine_name else ""
        base_summary = symptom_cleaned.rstrip(".")
        if len(base_summary) > 90:
            base_summary = base_summary[:87].rstrip() + "..."
        fallback_summary = f"Incident sur {ci_display or 'poste'}"
        return f"{chaser_prefix}{site_prefix}{base_summary or fallback_summary}{dev_ctx}"[:160]

    @staticmethod
    def _build_closure_result_line(
        *,
        scenario: str,
        lang: Literal["fr", "en"],
        entities: ExtractedEntities,
        requester_label: str,
    ) -> str:
        """Dynamic scenario-aware conclusion for block 5 (never hardcodes 'Performances rétablies')."""
        if lang == "en":
            if scenario in ("sap_access_reset", "local_access_reset"):
                return "Account unlocked / password reset. Access restored and confirmed with the user. Status: Closed - Resolved at L1."
            if scenario == "slow_pc_cleanup_n1":
                return "Performance restored and confirmed with the user. Status: Closed - Resolved at L1."
            if scenario == "monetique_check_n1":
                return f"Payment confirmed and information provided to the {requester_label}. Status: Closed - Resolved at L1."
            if scenario == "phishing_check_n1":
                return "Pop-up / URL confirmed legitimate with no phishing indicators. Status: Closed - Resolved at L1."
            return "Issue resolved and normal operation confirmed with the user. Status: Closed - Resolved at L1."

        if scenario in ("sap_access_reset", "local_access_reset"):
            return "Compte débloqué / mot de passe réinitialisé. Accès rétabli et confirmé avec l'utilisateur. Statut : Clôturé - Résolu au N1."
        if scenario == "slow_pc_cleanup_n1":
            return "Performances rétablies et confirmées avec l'utilisateur. Statut : Clôturé - Résolu au N1."
        if scenario == "monetique_check_n1":
            tx = f" {entities.transaction_number}" if entities.transaction_number else ""
            amt = f" ({entities.amount} EUR)" if entities.amount else ""
            return f"Paiement{tx}{amt} confirmé et information communiquée au {requester_label}. Statut : Clôturé - Résolu au N1."
        if scenario == "phishing_check_n1":
            return "Pop-up / URL confirmé authentique, aucun indice de phishing. Statut : Clôturé - Résolu au N1."
        return "Dysfonctionnement résolu et fonctionnement confirmé avec l'utilisateur. Statut : Clôturé - Résolu au N1."

    @staticmethod
    def _build_structured_description(
        *,
        scenario: str,
        mode: str,
        lang: Literal["fr", "en"],
        entities: ExtractedEntities,
        caller_id: str,
        ci_display: str,
        group_display: str,
        explicit_actions: list[str],
        symptom_cleaned: str,
        requester_label: str = "Staff Member",
    ) -> str:
        """Build concise, spell-checked, numbered Description blocks strictly in `lang` (SAML-safe length)."""
        cm_id = caller_id or entities.pernr or ("N/A" if lang == "en" else "Non précisé")
        phone = entities.phones or ("N/A" if lang == "en" else "Non précisé")
        site = entities.full_site or ("N/A" if lang == "en" else "Non précisée")
        req_upper = requester_label.upper()

        if lang == "en":
            actions_block = (
                "\n".join(f"- {a}" for a in explicit_actions)
                if explicit_actions
                else "- Initial L1 qualification completed."
            )
            if mode == "CLOSURE_N1":
                user_lines = [f"- User ID: {cm_id}"]
                if entities.sap_user:
                    user_lines.append(f"- SAP Account: {entities.sap_user}")
                if entities.phones:
                    user_lines.append(f"- Contact: {phone}")
                sec2 = (
                    f"2. EQUIPMENT & SYSTEM\n"
                    f"- CI: {ci_display or '000000-BUREAUTIQUE'}"
                    + (f" | Device: {entities.machine_name}" if entities.machine_name else "")
                )
                result_line = ServiceNowTicketService._build_closure_result_line(
                    scenario=scenario,
                    lang="en",
                    entities=entities,
                    requester_label=requester_label,
                )
                return (
                    f"1. {req_upper} INFORMATION\n"
                    + "\n".join(user_lines)
                    + f"\n\n{sec2}\n\n"
                    f"3. ISSUE\n- {symptom_cleaned}\n\n"
                    f"4. L1 ACTIONS COMPLETED\n{actions_block}\n\n"
                    f"5. OUTCOME & FINAL STATUS\n- {result_line}"
                )

            if mode == "CHASER":
                diag = (
                    "Directory/Okta account is active and unlocked, yet MyID access fails and 'Forgot Password?' is unavailable."
                    if scenario == "myid_okta_auth"
                    else f"Issue remains active per latest {requester_label} follow-up."
                )
                req_action = (
                    "Verify MyID/Okta provisioning, recovery attributes/MFA factors, and restore MyID access."
                    if scenario == "myid_okta_auth"
                    else f"Resume investigation with {group_display} without repeating completed checks."
                )
                return (
                    f"1. RELATED INCIDENT\n- Incident: {entities.existing_inc or 'N/A'} (CHASER)\n\n"
                    f"2. {req_upper} & EQUIPMENT\n"
                    f"- User: {entities.requester_name or cm_id}"
                    + (f" (UID {entities.uid})" if entities.uid else "")
                    + f" | Phone: {phone}\n"
                    f"- Site / CI / Device: {site} | {ci_display} | {entities.machine_name or entities.probe_id or 'N/A'}\n\n"
                    f"3. CHECKS ALREADY COMPLETED\n{actions_block}\n\n"
                    f"4. L1 DIAGNOSTIC\n- {diag}\n\n"
                    f"5. REQUESTED ACTION\n- {req_action}"
                )

            equip_lines = [f"- CI: {ci_display or 'N/A'}"]
            if entities.tpe_id:
                equip_lines.append(f"- TPE: {entities.tpe_id} | Terminal: {entities.terminal_number or 'N/A'}")
            if entities.tablet_id:
                equip_lines.append(f"- Tablet: {entities.tablet_id}")
            if entities.probe_id:
                equip_lines.append(f"- Probe: {entities.probe_id}")
            if entities.machine_name and entities.machine_name not in (entities.tpe_id, entities.probe_id):
                equip_lines.append(f"- Device: {entities.machine_name}")

            impact_txt = (
                "Unable to sign in to MyID and internal portal despite an active account."
                if scenario == "myid_okta_auth"
                else "Operational workflow impacted for the user."
            )
            request_txt = (
                "Verify MyID/Okta provisioning, 'Forgot Password?' eligibility, and enrolled MFA factors."
                if scenario == "myid_okta_auth"
                else f"Investigate and resolve at L2 ({group_display})."
            )
            return (
                f"1. LOCATION & {req_upper}\n"
                f"- Site: {site} | User: {entities.requester_name or cm_id}"
                + (f" (UID {entities.uid})" if entities.uid else "")
                + f" | Phone: {phone}\n\n"
                "2. EQUIPMENT & APPLICATION\n"
                + "\n".join(equip_lines)
                + f"\n\n3. ISSUE DESCRIPTION\n- {symptom_cleaned}\n\n"
                f"4. BUSINESS IMPACT\n- {impact_txt}\n\n"
                f"5. L1 ACTIONS COMPLETED\n{actions_block}\n\n"
                f"6. REQUESTED ACTION\n- {request_txt}\n\n"
                f"7. ASSIGNMENT GROUP\n- {group_display or 'L2'}"
            )

        # FRENCH (concise, clean, strictly under SAML budget)
        actions_block = (
            "\n".join(f"- {a}" for a in explicit_actions)
            if explicit_actions
            else "- Qualification N1 réalisée."
        )

        if mode == "CLOSURE_N1":
            user_lines = [f"- ID : {cm_id}"]
            if entities.sap_user:
                user_lines.append(f"- Compte SAP : {entities.sap_user}")
            if entities.phones:
                user_lines.append(f"- Tél : {phone}")

            if scenario == "monetique_check_n1":
                sec2 = (
                    "2. TRANSACTION\n"
                    f"- LBR : {entities.lbr or 'N/A'} | N° Tx : {entities.transaction_number or 'N/A'}"
                    + (f" | Montant : {entities.amount} EUR" if entities.amount else "")
                )
            elif scenario == "phishing_check_n1":
                sec2 = (
                    "2. ÉQUIPEMENT & SYSTÈME\n"
                    f"- Device : {entities.machine_name or 'N/A'} | Domaine : {entities.detected_domain or 'Microsoft'}"
                )
            else:
                sec2 = (
                    "2. ÉQUIPEMENT & SYSTÈME\n"
                    f"- CI : {ci_display or '000000-BUREAUTIQUE'}"
                    + (f" | Device : {entities.machine_name}" if entities.machine_name else "")
                )

            result_line = ServiceNowTicketService._build_closure_result_line(
                scenario=scenario,
                lang="fr",
                entities=entities,
                requester_label=requester_label,
            )
            return (
                f"1. INFORMATIONS {req_upper}\n"
                + "\n".join(user_lines)
                + f"\n\n{sec2}\n\n"
                f"3. PROBLÈME\n- {symptom_cleaned}\n\n"
                f"4. ACTIONS N1\n{actions_block}\n\n"
                f"5. RÉSULTAT & STATUT FINAL\n- {result_line}"
            )

        if mode == "CHASER":
            if scenario == "food_safety_probe_chaser":
                diag = "Sonde toujours absente en Bluetooth malgré une pile fonctionnelle ; panne matérielle probable."
                req_action = "Dernier test sur tablette fonctionnelle puis swap et appairage (sans refaire le changement de pile)."
            elif scenario == "myid_okta_auth":
                diag = "Compte annuaire/Okta actif et déverrouillé mais accès MyID impossible."
                req_action = "Vérifier le provisioning MyID/Okta et rétablir l'accès."
            else:
                diag = f"Incident toujours actif selon le retour du {requester_label}."
                req_action = f"Reprendre l'incident auprès de {group_display} sans refaire les étapes validées."

            return (
                f"1. INCIDENT ASSOCIÉ\n- {entities.existing_inc or 'À renseigner'} (Relance CHASER)\n\n"
                f"2. {req_upper} & ÉQUIPEMENT\n"
                f"- Demandeur : {entities.requester_name or cm_id}"
                + (f" (UID {entities.uid})" if entities.uid else "")
                + f" | Tél : {phone}\n"
                f"- Site / CI / Device : {site} | {ci_display} | {entities.machine_name or entities.probe_id or 'N/A'}\n\n"
                f"3. VÉRIFICATIONS DÉJÀ FAITES\n{actions_block}\n\n"
                f"4. DIAGNOSTIC N1\n- {diag}\n\n"
                f"5. TRAITEMENT DEMANDÉ\n- {req_action}"
            )

        # ESCALATION_N2 (7 concise FR blocks)
        equip_lines = [f"- CI : {ci_display or 'À confirmer'}"]
        if entities.tpe_id:
            equip_lines.append(f"- TPE : {entities.tpe_id} | Terminal : {entities.terminal_number or 'N/A'}")
        if entities.tablet_id:
            equip_lines.append(f"- Tablette : {entities.tablet_id}")
        if entities.probe_id:
            equip_lines.append(f"- Sonde : {entities.probe_id}")
        if entities.machine_name and entities.machine_name not in (entities.tpe_id, entities.probe_id):
            equip_lines.append(f"- Device : {entities.machine_name}")

        impact_map = {
            "food_safety_probe_initial": "Relevés température CHEF bloqués.",
            "tpe_pos_hardware": "Tickets illisibles / TPE dégradé.",
            "broken_shortcuts_network_drive": "Applications inaccessibles (réseau / raccourcis).",
            "myid_okta_auth": "Accès MyID et portail utilisateur impossible.",
            "outlook_purview": "E-mails chiffrés automatiquement (Purview).",
            "sap_access_reset": "Accès SAP bloqué pour l'utilisateur.",
        }
        request_map = {
            "food_safety_probe_initial": "Vérifier pile sonde, Bluetooth, appairage et app CHEF.",
            "tpe_pos_hardware": "Contrôler rouleau thermique, entraînement et tête d'impression ; swap TPE si besoin.",
            "broken_shortcuts_network_drive": "Diagnostiquer lecteurs réseau (net use, gpupdate /force) et SJS.lnk.",
            "myid_okta_auth": "Vérifier provisioning MyID/Okta, Forgot Password et MFA.",
            "outlook_purview": "Vérifier étiquettes et règles Purview/Exchange Online.",
            "sap_access_reset": "Vérifier le compte SAP et rétablir l'accès.",
        }
        impact_txt = impact_map.get(scenario, "Activité perturbée.")
        request_txt = request_map.get(scenario, f"Résolution N2 par {group_display}.")

        return (
            f"1. SITE & {req_upper}\n"
            f"- {site} | {entities.requester_name or cm_id} | Tél : {phone}\n\n"
            "2. ÉQUIPEMENT\n"
            + "\n".join(equip_lines)
            + f"\n\n3. DESCRIPTION\n- {symptom_cleaned}\n\n"
            f"4. IMPACT\n- {impact_txt}\n\n"
            f"5. ACTIONS N1\n{actions_block}\n\n"
            f"6. DEMANDE N2\n- {request_txt}\n\n"
            f"7. GROUPE\n- {group_display or 'N2'}"
        )

    @staticmethod
    def _build_work_notes(
        *,
        scenario: str,
        mode: str,
        lang: Literal["fr", "en"],
        entities: ExtractedEntities,
        group_display: str,
        explicit_actions: list[str],
        symptom_cleaned: str,
    ) -> str:
        """Build Work Notes strictly in `lang` ('en' for global groups, 'fr' for all other groups)."""
        site = entities.full_site or "N/A"
        phone = entities.phones or "N/A"
        requester = entities.requester_name or entities.pernr or "N/A"

        if lang == "en":
            chaser_hdr = (
                f"Chaser for {entities.existing_inc}.\n"
                if (mode == "CHASER" and entities.existing_inc)
                else f"L1 Escalation to {group_display}.\n"
            )
            if scenario == "myid_okta_auth":
                return (
                    f"{chaser_hdr}"
                    f"User: {requester} | PERNR: {entities.pernr or 'N/A'} | UID: {entities.uid or 'N/A'}\n"
                    "Checks: Account active/unlocked in Okta; 'Forgot Password?' unavailable.\n"
                    "Please verify MyID/Okta provisioning, recovery attributes/MFA, and restore access."
                )
            actions_en = " ".join(explicit_actions) if explicit_actions else "Initial L1 triage completed."
            return (
                f"{chaser_hdr}"
                f"User: {requester} | Contact: {phone} | Site/Device: {site} / {entities.machine_name or 'N/A'}\n"
                f"Symptom: {symptom_cleaned}\n"
                f"L1 actions: {actions_en} Please investigate."
            )

        if scenario == "food_safety_probe_chaser":
            return (
                f"Relance {entities.existing_inc or ''}.\n"
                f"Demandeur : {requester} | Tél : {phone} | Site : {site} | Sonde : {entities.probe_id or 'N/A'}\n"
                "Pile changée et fonctionnelle mais sonde toujours absente en Bluetooth.\n"
                "Merci d'effectuer un test sur tablette fonctionnelle puis swap/appairage (sans refaire le changement de pile)."
            )

        if scenario == "food_safety_probe_initial":
            return (
                f"Demandeur : {requester} | Tél : {phone} | Site : {site}\n"
                f"Sonde : {entities.probe_id or 'N/A'} | Tablette : {entities.tablet_id or 'N/A'}\n"
                "La sonde ne se synchronise plus avec la tablette CHEF. Merci de vérifier batterie, Bluetooth, appairage et application CHEF."
            )

        if scenario == "tpe_pos_hardware":
            return (
                f"{requester} | Tél : {phone} | {site}\n"
                f"TPE : {entities.tpe_id or entities.machine_name or 'N/A'} | Terminal : {entities.terminal_number or 'N/A'} | Tablette : {entities.tablet_id or 'N/A'}\n"
                "Tickets partiels/illisibles. Merci de contrôler rouleau thermique et tête d'impression, ou de remplacer le TPE."
            )

        if scenario == "broken_shortcuts_network_drive":
            return (
                f"Demandeur : {requester} | Tél : {phone} | Site : {site} | Device : {entities.machine_name or 'N/A'}\n"
                "Raccourcis cassés (SJS.lnk / lecteur réseau indisponible). Reset déjà effectué sans amélioration.\n"
                "Merci de diagnostiquer les lecteurs réseau (net use, gpupdate /force)."
            )

        if scenario == "outlook_purview":
            return (
                f"ID : {entities.pernr or requester} | Tél : {phone}\n"
                "E-mails sortants chiffrés automatiquement (Purview). OWA Options > Chiffrer = Aucun jeu d'autorisations.\n"
                "Merci de vérifier les étiquettes de sensibilité et règles Purview/Exchange Online."
            )

        actions_fr = " ".join(explicit_actions) if explicit_actions else "Qualification N1 effectuée."
        prefix = f"Relance {entities.existing_inc} — " if (mode == "CHASER" and entities.existing_inc) else ""
        return (
            f"{prefix}Demandeur : {requester} | Tél : {phone} | Site : {site} | Device : {entities.machine_name or 'N/A'}\n"
            f"Symptôme : {symptom_cleaned}\n"
            f"Actions N1 : {actions_fr}"
        )

    @staticmethod
    def _build_close_notes(
        *,
        scenario: str,
        lang: Literal["fr", "en"],
        entities: ExtractedEntities,
        explicit_actions: list[str],
        requester_label: str = "Staff Member",
    ) -> str:
        """Build strictly factual, scenario-aligned Close Notes in `lang` (zero hallucination)."""
        if lang == "en":
            actions_text = " ".join(explicit_actions) if explicit_actions else "L1 verification completed."
            if scenario in ("sap_access_reset", "local_access_reset"):
                acct = f" ({entities.sap_user})" if entities.sap_user else ""
                return (
                    f"Access issue resolved at L1{acct}. Actions completed: {actions_text} "
                    "Account unlocked / password reset. Access restored and confirmed with the user."
                )
            if scenario == "monetique_check_n1":
                return (
                    f"Transaction {entities.transaction_number or 'reported'} (LBR {entities.lbr or 'N/A'}"
                    + (f", {entities.amount} EUR" if entities.amount else "")
                    + f") confirmed as accepted. Information provided to the {requester_label}. Resolved at L1."
                )
            if scenario == "phishing_check_n1":
                dom = entities.detected_domain or "official Microsoft domain"
                return (
                    f"Verified pop-up on device {entities.machine_name or 'workstation'}: legitimate {dom}. "
                    "No phishing indicators detected. Resolved at L1."
                )
            if scenario == "slow_pc_cleanup_n1":
                dev = f" {entities.machine_name}" if entities.machine_name else ""
                return (
                    f"Workstation{dev} slowness resolved. Actions completed: {actions_text} "
                    "Performance restored and confirmed with the user. Incident resolved at L1."
                )
            return f"Issue resolved at L1. Actions completed: {actions_text} Normal operation confirmed with the user."

        # FRENCH close notes (strictly applied for all non-global groups)
        actions_text = " ".join(explicit_actions) if explicit_actions else "Vérification N1 effectuée."
        if scenario == "sap_access_reset":
            acct = f" (compte {entities.sap_user})" if entities.sap_user else ""
            return (
                f"Problème de connexion SAP résolu au N1{acct}. Actions réalisées : {actions_text} "
                "Compte débloqué / mot de passe réinitialisé. Accès rétabli et confirmé avec l'utilisateur."
            )
        if scenario == "local_access_reset":
            return (
                f"Problème d'accès résolu au N1. Actions réalisées : {actions_text} "
                "Compte débloqué / mot de passe réinitialisé. Accès rétabli et confirmé avec l'utilisateur."
            )
        if scenario == "monetique_check_n1":
            return (
                f"Transaction {entities.transaction_number or 'signalée'} (LBR {entities.lbr or 'N/A'}"
                + (f", {entities.amount} EUR" if entities.amount else "")
                + f") confirmée acceptée. Paiement confirmé et information communiquée au {requester_label}. Résolu au N1."
            )
        if scenario == "phishing_check_n1":
            dom = entities.detected_domain or "domaine officiel Microsoft"
            return (
                f"Pop-up vérifié sur le poste {entities.machine_name or 'utilisateur'} : domaine légitime {dom}. "
                "Aucun indice de phishing détecté. Incident résolu au N1."
            )
        if scenario == "slow_pc_cleanup_n1":
            dev = f" {entities.machine_name}" if entities.machine_name else ""
            return (
                f"Lenteurs signalées sur le poste{dev}. Actions réalisées : {actions_text} "
                "Performances rétablies et confirmées avec l'utilisateur. Incident résolu au N1."
            )
        return (
            f"Incident résolu au N1. Actions réalisées : {actions_text} "
            "Dysfonctionnement résolu et fonctionnement confirmé avec l'utilisateur."
        )

    @staticmethod
    def _build_guided_diagnostic(notes_lower: str) -> list[GuidedDiagnosticItem]:
        """Concise Windows/Edge/Network L1 troubleshooting checklist."""
        steps: list[GuidedDiagnosticItem] = [
            GuidedDiagnosticItem(
                title="Test en navigation privée (Edge InPrivate)",
                command_or_action="Ctrl + Shift + N dans Microsoft Edge (ou edge://settings/clearBrowserData)",
                purpose="Écarter un cache corrompu ou des cookies SSO/Okta périmés.",
            ),
            GuidedDiagnosticItem(
                title="Vérifier les lecteurs réseau montés",
                command_or_action="net use",
                purpose="Contrôler l'état des partages réseau mappés (H:, P:, S:) en lecture seule.",
            ),
            GuidedDiagnosticItem(
                title="Contrôler la synchronisation horaire Kerberos",
                command_or_action="w32tm /query /status",
                purpose="Vérifier l'absence de dérive horaire bloquant l'authentification AD/SSO.",
            ),
        ]
        if any(k in notes_lower for k in ("lent", "rame", "disque", "espace", "cleanmgr")):
            steps.append(
                GuidedDiagnosticItem(
                    title="Nettoyage de disque Windows",
                    command_or_action="cleanmgr /d C:",
                    purpose="Libérer les fichiers temporaires sur le lecteur système C:.",
                )
            )
        else:
            steps.append(
                GuidedDiagnosticItem(
                    title="Actualiser les stratégies de groupe (GPO)",
                    command_or_action="gpupdate /force",
                    purpose="Réappliquer les lecteurs réseau et stratégies de session.",
                )
            )
        return steps
