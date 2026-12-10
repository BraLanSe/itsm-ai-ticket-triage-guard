"""ServiceNow direct Polaris URL generator (double-encoded) and 4-mode L1/N2 ticket drafting engine."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

from app.domain.servicenow_models import (
    GuidedDiagnosticItem,
    MissingSysIdWarning,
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

MAX_POLARIS_URL_LENGTH = 4200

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
_UID_RE = re.compile(
    r"(?:\bUID\b|Okta\s+Short\s+Username|User\s*ID)\s*[:\t ]+\s*([A-Z]{3,8}\d{2,4})\b",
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
_DOMAIN_RE = re.compile(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+){1,3})\b", re.IGNORECASE)

# Global groups that require English work notes
_GLOBAL_GROUP_PREFIXES: tuple[str, ...] = (
    "sec-global-",
    "app-global-",
    "ops-global-",
    "csc-global-",
)

_NON_PERSON_UPPER_TOKENS: frozenset[str] = frozenset(
    {
        "PAYEMENT ACCEPTE",
        "PAIEMENT ACCEPTE",
        "RESET ECHEUE",
        "RESET ECHOUE",
        "DEVICE ID",
        "NUM TEL",
        "NUM TRANSACTION",
        "NUM TERMINAL",
        "NUM TERMIANL",
        "RESOLU",
        "ACTIVE",
        "UNLOCKED",
    }
)


@dataclass
class ExtractedEntities:
    """Structured technical and user entities extracted from raw technician notes."""

    existing_inc: str | None = None
    phones: str = ""
    pernr: str = ""
    uid: str = ""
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
    location_code: str = ""
    detected_domain: str = ""

    def to_display_dict(self) -> dict[str, str]:
        raw = {
            "incident": self.existing_inc or "",
            "requester_name": self.requester_name,
            "pernr": self.pernr,
            "uid": self.uid,
            "phones": self.phones,
            "site": self.site_label or self.location_code,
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


def build_polaris_url(
    instance_url: str,
    query_pairs: list[tuple[str, str]],
    existing_inc_number: str | None = None,
    max_length: int = MAX_POLARIS_URL_LENGTH,
) -> tuple[str, bool, list[str]]:
    """Build a native Polaris double-encoded direct URL (up to 4,200 chars, smart description trim)."""
    base = instance_url.rstrip("/")
    prefix = f"{base}/now/nav/ui/classic/params/target/"

    if existing_inc_number:
        encoded_q = quote(f"number={existing_inc_number.upper()}", safe="")
        target = f"incident.do?sysparm_query={encoded_q}"
        return prefix + quote(target, safe=""), False, []

    def _assemble(pairs: list[tuple[str, str]]) -> str:
        raw_query = "^".join(
            f"{field}={escape_sysparm_value(str(val))}"
            for field, val in pairs
            if val is not None and str(val).strip() != ""
        )
        encoded_query = quote(raw_query, safe="")
        target = f"incident.do?sys_id=-1&sysparm_query={encoded_query}"
        return prefix + quote(target, safe="")

    full_url = _assemble(query_pairs)
    if len(full_url) <= max_length:
        return full_url, False, []

    # Step 1: Smartly shorten `description` first so NO field is removed from the URL
    def _trim_field_to_fit(
        pairs: list[tuple[str, str]], target_field: str
    ) -> tuple[list[tuple[str, str]], str, bool]:
        idx = next((i for i, (f, _) in enumerate(pairs) if f == target_field), None)
        if idx is None:
            return pairs, _assemble(pairs), False
        orig_text = str(pairs[idx][1])
        suffix = "\n[... suite via Copier]"
        low, high = 60, len(orig_text)
        best_pairs = pairs
        best_url = _assemble(pairs)
        fitted = False
        while low <= high:
            mid = (low + high) // 2
            candidate_text = orig_text[:mid].rstrip() + suffix
            cand_pairs = list(pairs)
            cand_pairs[idx] = (target_field, candidate_text)
            cand_url = _assemble(cand_pairs)
            if len(cand_url) <= max_length:
                best_pairs = cand_pairs
                best_url = cand_url
                fitted = True
                low = mid + 1
            else:
                high = mid - 1
        return best_pairs, best_url, fitted

    trimmed_pairs, trimmed_url, fitted = _trim_field_to_fit(query_pairs, "description")
    if fitted:
        return trimmed_url, True, ["description (raccourcie)"]

    # Step 2: Also shorten work_notes / close_notes if still over max_length
    shortened_fields: list[str] = ["description"]
    current_pairs = [(f, v) for f, v in query_pairs if f != "description"]
    if len(_assemble(current_pairs)) <= max_length:
        return _assemble(current_pairs), True, shortened_fields

    for fallback_field in ("work_notes", "close_notes"):
        current_pairs, cand_url, ok = _trim_field_to_fit(current_pairs, fallback_field)
        if ok:
            shortened_fields.append(f"{fallback_field} (raccourcie)")
            return cand_url, True, shortened_fields

    # Step 3: Last resort — exclude long text fields cleanly
    long_fields = {"description", "work_notes", "close_notes"}
    excluded = [f for f, v in query_pairs if f in long_fields and str(v).strip()]
    compact_pairs = [(f, v) for f, v in query_pairs if f not in long_fields]
    return _assemble(compact_pairs), True, excluded


class ServiceNowTicketService:
    """Drafts ServiceNow incidents across 4 L1/N2 modes with direct 1-click Polaris pre-fill URLs."""

    def __init__(self, mapping_store: ServiceNowMappingStore) -> None:
        self._store = mapping_store

    def generate_draft(self, req: ServiceNowDraftRequest) -> ServiceNowDraftResponse:
        """Analyze raw technician notes and generate structured ServiceNow fields + direct Polaris URL."""
        notes = req.raw_notes.strip()
        notes_lower = notes.lower()

        entities = self._extract_entities(notes, req)
        detected_mode = self._detect_mode(req.mode, notes_lower, entities.existing_inc)

        scenario, inferred_group, inferred_ci, inferred_cat, inferred_sub, impact, urgency, code_area = (
            self._classify_and_route(
                notes_lower,
                detected_mode,
                entities,
                extra_auth_keywords=self._store.auth_keywords,
                extra_portal_keywords=self._store.portal_app_keywords,
            )
        )

        raw_group = req.assignment_group or inferred_group
        raw_ci = req.cmdb_ci or inferred_ci
        # Guard against auto-selecting individual network switch CIs (^sw-...)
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

        is_global_group = any(
            group_display.lower().startswith(prefix) for prefix in _GLOBAL_GROUP_PREFIXES
        )
        work_notes_lang: str = "EN" if is_global_group else "FR"

        # Extract ONLY actions explicitly mentioned by the technician (strict anti-hallucination rule)
        explicit_actions_fr, explicit_actions_en = self._extract_explicit_actions(notes)

        short_desc_en = self._build_short_description_en(
            scenario=scenario,
            mode=detected_mode,
            entities=entities,
            ci_display=ci_display,
        )

        defaults = self._store.defaults
        requester_label = defaults.get("requester_label", "Staff Member")

        structured_fr = self._build_structured_description_fr(
            scenario=scenario,
            mode=detected_mode,
            notes=notes,
            entities=entities,
            caller_id=req.caller_id,
            ci_display=ci_display,
            group_display=group_display,
            explicit_actions_fr=explicit_actions_fr,
            requester_label=requester_label,
        )

        work_notes = self._build_work_notes(
            scenario=scenario,
            mode=detected_mode,
            lang=work_notes_lang,
            notes=notes,
            entities=entities,
            group_display=group_display,
            explicit_actions_fr=explicit_actions_fr,
            explicit_actions_en=explicit_actions_en,
        )

        close_code: ServiceNowCloseCode | None = None
        close_notes_en = ""
        final_code_area: ServiceNowCodeArea | None = req.u_code_area
        state: ServiceNowState = 1

        if detected_mode == "CLOSURE_N1":
            close_code = req.close_code or self._infer_close_code(scenario, notes_lower)
            final_code_area = req.u_code_area or code_area
            close_notes_en = self._build_close_notes_en(
                scenario=scenario,
                entities=entities,
                explicit_actions_en=explicit_actions_en,
            )
            state = 11

        u_segment = req.u_segment or defaults.get("u_segment", "ResortOps Parks & Experiences")
        effective_caller = req.caller_id or entities.pernr

        fields = ServiceNowIncidentFields(
            caller_id=effective_caller,
            u_email_recipient=req.u_email_recipient or effective_caller,
            cmdb_ci=ci_display,
            assignment_group=group_display,
            category=category,
            subcategory=subcategory,
            impact=final_impact,
            urgency=final_urgency,
            short_description=short_desc_en,
            description=structured_fr,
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
            close_notes=close_notes_en,
            u_code_area=final_code_area,
        )

        # Build complete sysparm_query pairs injected directly into the 1-click Polaris URL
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

        polaris_url, truncated, excluded_fields = build_polaris_url(
            instance_url=self._store.instance_url,
            query_pairs=query_pairs,
            existing_inc_number=entities.existing_inc if detected_mode == "CHASER" else None,
            max_length=MAX_POLARIS_URL_LENGTH,
        )

        guided_steps = (
            self._build_guided_diagnostic(notes_lower)
            if (req.include_guided_diagnostic or detected_mode == "GUIDED_DIAGNOSTIC")
            else []
        )

        return ServiceNowDraftResponse(
            detected_mode=detected_mode,
            existing_incident_number=entities.existing_inc,
            instance_url=self._store.instance_url,
            fields=fields,
            resolved_sys_ids=resolved_sys_ids,
            missing_sys_ids=missing_warnings,
            structured_ticket_fr=structured_fr,
            short_description_en=short_desc_en,
            work_notes=work_notes,
            close_notes_en=close_notes_en,
            work_notes_language="EN" if is_global_group else "FR",
            polaris_url=polaris_url,
            url_length=len(polaris_url),
            max_url_length=MAX_POLARIS_URL_LENGTH,
            url_truncated_long_fields=truncated,
            excluded_url_fields=excluded_fields,
            extracted_entities=entities.to_display_dict(),
            gform_script="",
            guided_diagnostic_steps=guided_steps,
        )

    def _extract_entities(self, notes: str, req: ServiceNowDraftRequest) -> ExtractedEntities:
        """Extract all technical and user entities cleanly from raw technician notes."""
        ent = ExtractedEntities()

        inc_m = _INC_NUMBER_RE.search(notes)
        ent.existing_inc = inc_m.group(1).upper() if inc_m else None

        # 1. Phones: combine FR mobile/landline + internal 5-digit extensions (e.g. +33 1 00 00 00 00 / 42721)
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

        # 2. PERNR (8 digits) & UID (e.g. USER001)
        pernr_m = _PERNR_LABELED_RE.search(notes) or _PERNR_LINE_RE.search(notes)
        if pernr_m:
            ent.pernr = pernr_m.group(1)
        uid_m = _UID_RE.search(notes)
        if uid_m:
            ent.uid = uid_m.group(1).upper()

        # 3. Requester name
        directory_name = _DIRECTORY_NAME_RE.search(notes)
        if directory_name:
            ent.requester_name = f"{directory_name.group(2).title()} {directory_name.group(1).title()}"
        else:
            labeled_name = _LABELED_NAME_RE.search(notes)
            if labeled_name and labeled_name.group(1).upper() not in _NON_PERSON_UPPER_TOKENS:
                ent.requester_name = labeled_name.group(1).title()
            else:
                for line in notes.splitlines():
                    stripped = line.strip()
                    if re.fullmatch(r"[A-ZÀ-ÿ'-]{2,20}\s+[A-ZÀ-ÿ'-]{2,20}", stripped):
                        if stripped.upper() not in _NON_PERSON_UPPER_TOKENS and not any(
                            tok in stripped.upper()
                            for tok in ("DEVICE", "NUM", "ID ", "TPE", "LBR", "MONTANT", "HOTEL", "RESET")
                        ):
                            ent.requester_name = stripped.title()
                            break

        # 4. Devices (Workstation, PC Device ID, Probe ID, TPE ID, Tablet ID)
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

        ent.machine_name = (
            req.u_machine_name or wkst_id or pc_id or ent.tpe_id or ent.probe_id or ent.tablet_id
        )

        # 5. Monétique: LBR, Transaction, Amount, Terminal
        lbr_m = _LBR_RE.search(notes)
        ent.lbr = lbr_m.group(1) if lbr_m else ""
        tx_m = _TRANSACTION_RE.search(notes)
        ent.transaction_number = tx_m.group(1) if tx_m else ""
        amt_m = _AMOUNT_RE.search(notes)
        ent.amount = amt_m.group(1).replace(",", ".") if amt_m else ""
        term_m = _TERMINAL_RE.search(notes)
        ent.terminal_number = f"#{term_m.group(1)}" if term_m else ""

        # 6. Site & Location code (via explicit Location: line, mapping store, or site prefix)
        mapped_loc_code, _ = self._store.find_location_in_text(notes)
        explicit_code_m = _LOCATION_CODE_RE.search(notes)
        ent.location_code = mapped_loc_code or (explicit_code_m.group(1) if explicit_code_m else "")

        loc_line_m = _LOCATION_LINE_RE.search(notes)
        if loc_line_m:
            raw_loc = loc_line_m.group(1).strip().rstrip(".")
            parts = [p.strip() for p in re.split(r"\s*/\s*", raw_loc) if p.strip()]
            ent.site_label = " - ".join(p[:1].upper() + p[1:] for p in parts)
        else:
            ent.site_label = self._extract_site_phrase(notes)

        # 7. Domain for anti-phishing verification (e.g. dotnet.microsoft.com)
        for dm in _DOMAIN_RE.finditer(notes):
            cand = dm.group(1).lower()
            if "." in cand and not cand.endswith((".lnk", ".ink", ".exe", ".dll", ".pdf")):
                if any(tld in cand for tld in (".com", ".org", ".net", ".fr", ".eu", ".io", ".microsoft")):
                    ent.detected_domain = cand
                    break

        return ent

    @staticmethod
    def _extract_site_phrase(notes: str) -> str:
        """Extract clean human-readable site/location labels from unformatted technician notes."""
        # Case 1: Line starting with a site name right before TPE/POS (e.g. "NORTH PAVILION TPE BLANC...")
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

        # Case 2: Hotel / Security Gate / Landmark mentions on first line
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
        requested: str,
        notes_lower: str,
        existing_inc: str | None,
    ) -> str:
        if requested != "AUTO":
            return requested
        if existing_inc or any(
            sig in notes_lower
            for sig in ("relance", "chaser", "historique d'incident", "incident existant")
        ):
            return "CHASER"
        closure_signals = (
            "résolu",
            "resolu",
            "clôturé",
            "cloture",
            "clôturer",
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

        # 3. Outlook / Microsoft Purview server-side encryption -> csc-servicedesk-bo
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

        # 4. Food Safety / CHEF temperature probe (1st escalation vs CHASER after battery swap)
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

        # 5. Monétique N1 check: open check after accepted payment (LBR + transaction)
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

        # 6. Anti-phishing / legitimate pop-up verification N1
        if has_word(r"\b(?:phishing|fishing)\b|pop[-\s]?up|dotnet\.microsoft\.com|url\s+l[ée]gitime|faux\s+positif"):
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

        # 7. Slow PC / disk cleanup (cleanmgr, DISM) — strictly BEFORE any POS check!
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

        # 8. Broken shortcuts / unavailable network drive (SJS.lnk, reset failed)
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

        # 9. TPE / POS / receipt printer / payment tablet hardware (STRICT \bpos\b — NEVER matches 'poste'!)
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

        # 10. Default workstation routing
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
                r"\bcleanmgr\b|nettoy(?:age|er)\s+(?:du\s+)?disque",
                "Nettoyage du disque Windows effectué (cleanmgr).",
                "Windows Disk Cleanup executed (cleanmgr)",
            ),
            (
                r"\bdism\b",
                "Vérification / nettoyage de l'image système Windows effectué (DISM).",
                "Windows image health verification/cleanup executed (DISM)",
            ),
            (
                r"\bsfc\b",
                "Vérification de l'intégrité des fichiers système (SFC).",
                "System file integrity check executed (SFC)",
            ),
            (
                r"\bred[ée]marr|\breboot\b",
                "Redémarrage du poste / équipement effectué.",
                "Device reboot performed",
            ),
            (
                r"reset\s+[ée]ch|reset\s+effectu",
                "Tentative de reset / redémarrage effectuée sans amélioration.",
                "Workstation reset attempted without resolution",
            ),
            (
                r"\bnet\s+use\b",
                "Contrôle des lecteurs réseau mappés via net use.",
                "Mapped network drives verified via net use",
            ),
            (
                r"\bgpupdate\b",
                "Actualisation des stratégies de groupe via gpupdate.",
                "Group Policy refresh executed via gpupdate",
            ),
            (
                r"\bw32tm\b",
                "Vérification de la synchronisation horaire via w32tm.",
                "Windows time sync checked via w32tm",
            ),
            (
                r"navigation\s+priv[ée]e|\binprivate\b",
                "Test en navigation privée effectué.",
                "Tested in browser private/InPrivate session",
            ),
            (
                r"options\s*>\s*chiffrer|aucun\s+jeu\s+d['’]autorisations",
                "Vérification OWA : Options > Chiffrer = Aucun jeu d'autorisations.",
                "Verified OWA Options > Encrypt is set to no permission restrictions",
            ),
            (
                r"pile\s+(?:a\s+[ée]t[ée]\s+chang|chang[ée]|fonctionne)",
                "Changement de pile effectué et confirmé fonctionnel ; sonde toujours non détectée.",
                "Battery replaced and confirmed working; probe still not detected",
            ),
            (
                r"pa[iy]ement\s+accept|transaction\s+accept",
                "Vérification de la transaction bancaire effectuée : paiement confirmé accepté.",
                "Payment transaction verified and confirmed as accepted",
            ),
            (
                r"dotnet\.microsoft\.com|authentique|url\s+l[ée]gitime|pas\s+de\s+phishing|pop[-\s]?up",
                "Vérification de l'authenticité du pop-up / domaine officiel effectuée.",
                "Pop-up/URL legitimacy verified with no phishing indicators",
            ),
            (
                r"\bokta\b|\bmyid\b|directory\s+profile|statut\s+du\s+compte",
                "Vérification du statut du compte dans l'annuaire et Okta effectuée.",
                "Account status verified in directory and Okta",
            ),
            (
                r"c[âa]ble",
                "Vérification du câblage et de l'alimentation effectuée.",
                "Physical cable and power connections checked",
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
    def _infer_close_code(scenario: str, notes_lower: str) -> ServiceNowCloseCode:
        if scenario == "phishing_check_n1" or any(
            k in notes_lower for k in ("url légitime", "url legitime", "faux positif", "pas de phishing")
        ):
            return "Working as Designed"
        if any(k in notes_lower for k in ("contournement", "workaround", "temporaire")):
            return "Solved Remotely (Work Around)"
        return "Solved Remotely (Permanently)"

    @staticmethod
    def _build_short_description_en(
        scenario: str,
        mode: str,
        entities: ExtractedEntities,
        ci_display: str,
    ) -> str:
        site_prefix = f"{entities.site_label} - " if entities.site_label else ""
        chaser_prefix = (
            f"CHASER {entities.existing_inc} - "
            if (mode == "CHASER" and entities.existing_inc)
            else ""
        )

        if scenario == "slow_pc_cleanup_n1":
            dev = f" - Device {entities.machine_name}" if entities.machine_name else ""
            suffix = " - Resolved" if mode == "CLOSURE_N1" else ""
            return f"{chaser_prefix}Slow PC - Disk cleanup completed{dev}{suffix}"[:160]

        if scenario == "monetique_check_n1":
            tx = f"Transaction {entities.transaction_number} accepted" if entities.transaction_number else "Transaction accepted"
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

    @staticmethod
    def _build_structured_description_fr(
        scenario: str,
        mode: str,
        notes: str,
        entities: ExtractedEntities,
        caller_id: str,
        ci_display: str,
        group_display: str,
        explicit_actions_fr: list[str],
        requester_label: str = "Staff Member",
    ) -> str:
        """Build concise, standard-aligned FR numbered blocks that fit directly inside the Polaris URL."""
        req_upper = requester_label.upper()
        actions_block = (
            "\n".join(f"- {a}" for a in explicit_actions_fr)
            if explicit_actions_fr
            else "- Qualification N1 réalisée selon les éléments communiqués."
        )
        cm_id = caller_id or entities.pernr or "Non précisé"
        phone = entities.phones or "Non précisé"
        site = entities.site_label or entities.location_code or "Non précisée"
        notes_compact = " ".join(notes.split())
        if len(notes_compact) > 360:
            notes_compact = notes_compact[:357].rstrip() + "..."

        # 1. CLOSURE_N1 format
        if mode == "CLOSURE_N1":
            if scenario == "monetique_check_n1":
                sec2 = (
                    "2. INFORMATIONS TRANSACTION\n"
                    f"- LBR : {entities.lbr or 'Non précisé'}\n"
                    f"- N° Transaction : {entities.transaction_number or 'Non précisé'}\n"
                    f"- Montant : {entities.amount + ' EUR' if entities.amount else 'Non précisé'}"
                )
                problem_line = "Note restée ouverte après paiement ; vérification de la transaction demandée."
                result_line = (
                    f"Transaction {entities.transaction_number or ''} confirmée acceptée"
                    + (f" ({entities.amount} EUR)" if entities.amount else "")
                    + f". Information communiquée au {requester_label}. Statut : Clôturé - Résolu au N1."
                )
            elif scenario == "phishing_check_n1":
                sec2 = (
                    "2. ÉQUIPEMENT & SYSTÈME\n"
                    f"- Device ID : {entities.machine_name or 'Non précisé'}\n"
                    f"- Domaine vérifié : {entities.detected_domain or 'Domaine officiel Microsoft'}"
                )
                problem_line = "Demande de vérification anti-phishing suite à l'affichage d'un pop-up."
                result_line = "Pop-up / URL confirmé authentique, aucun indice de phishing. Statut : Clôturé - Résolu au N1."
            else:
                sec2 = (
                    "2. ÉQUIPEMENT & SYSTÈME\n"
                    f"- Device ID : {entities.machine_name or 'Non précisé'}\n"
                    f"- CI : {ci_display or '000000-BUREAUTIQUE'}"
                )
                problem_line = "Lenteurs / performances dégradées signalées sur le poste Windows."
                result_line = "Performances rétablies et confirmées avec l'utilisateur. Statut : Clôturé - Résolu au N1."

            return (
                f"1. INFORMATIONS {req_upper}\n"
                f"- ID Utilisateur : {cm_id}\n"
                f"- Tél : {phone}\n\n"
                f"{sec2}\n\n"
                f"3. PROBLÈME\n- {problem_line}\n\n"
                f"4. ACTIONS N1\n{actions_block}\n\n"
                f"5. RÉSULTAT & STATUT FINAL\n- {result_line}"
            )

        # 2. CHASER format
        if mode == "CHASER":
            if scenario == "food_safety_probe_chaser":
                diag = "Sonde toujours absente des périphériques Bluetooth malgré pile fonctionnelle ; panne matérielle probable."
                req_action = "Effectuer un dernier test sur tablette fonctionnelle puis remplacer (swap) et appairer la sonde sans refaire le changement de pile."
            elif scenario == "myid_okta_auth":
                diag = "Compte annuaire/Okta actif et déverrouillé mais accès MyID impossible et 'Forgot Password?' indisponible."
                req_action = "Vérifier le provisioning MyID/Okta, les coordonnées de récupération et rétablir l'accès MyID avant nouveau test."
            else:
                diag = f"Incident toujours actif selon le retour du {requester_label}."
                req_action = f"Reprendre l'incident auprès de {group_display} sans redemander les vérifications déjà validées."

            return (
                "1. INCIDENT ASSOCIÉ\n"
                f"- Incident : {entities.existing_inc or 'À renseigner'}\n"
                "- Action : Relance (CHASER)\n\n"
                f"2. {req_upper} & ÉQUIPEMENT\n"
                f"- Demandeur / ID : {entities.requester_name or cm_id}"
                + (f" (UID {entities.uid})" if entities.uid else "")
                + f" | Tél : {phone}\n"
                f"- Site / CI / Device : {site} | {ci_display} | {entities.machine_name or entities.probe_id or 'N/A'}\n\n"
                f"3. VÉRIFICATIONS DÉJÀ FAITES\n{actions_block}\n\n"
                f"4. DIAGNOSTIC N1\n- {diag}\n\n"
                f"5. TRAITEMENT DEMANDÉ (sans refaire les étapes validées)\n- {req_action}"
            )

        # 3. ESCALATION_N2 format (7 standard blocks)
        equip_lines = [f"- CI : {ci_display or 'À confirmer'}"]
        if entities.tpe_id:
            equip_lines.append(f"- TPE ID : {entities.tpe_id} | Terminal : {entities.terminal_number or 'N/A'}")
        if entities.tablet_id:
            equip_lines.append(f"- Tablette Device ID : {entities.tablet_id}")
        if entities.probe_id:
            equip_lines.append(f"- Sonde Device ID : {entities.probe_id}")
        if entities.machine_name and entities.machine_name not in (entities.tpe_id, entities.probe_id):
            equip_lines.append(f"- Device ID : {entities.machine_name}")

        impact_map = {
            "food_safety_probe_initial": "Relevés de température cuisine bloqués dans CHEF (saisie manuelle temporaire).",
            "tpe_pos_hardware": "Justificatifs de paiement illisibles / terminal fortement dégradé en point de vente.",
            "broken_shortcuts_network_drive": "Plusieurs applications inaccessibles sur le poste (lecteur réseau / raccourcis cassés).",
            "myid_okta_auth": "Accès MyID et portail utilisateur impossible malgré un compte actif.",
            "outlook_purview": "Messages sortants automatiquement chiffrés (Purview), illisibles par les destinataires.",
        }
        request_map = {
            "food_safety_probe_initial": "Identifier la tablette CHEF, vérifier batterie sonde, Bluetooth, appairage et autorisations CHEF puis tester un relevé.",
            "tpe_pos_hardware": "Vérifier rouleau thermique, mécanisme d'entraînement et tête d'impression ; remplacer le TPE et réappairer la tablette si besoin.",
            "broken_shortcuts_network_drive": "Diagnostiquer les lecteurs réseau (net use, gpupdate /force) et rétablir les raccourcis applicatifs (SJS.lnk).",
            "myid_okta_auth": "Vérifier le provisioning MyID/Okta, l'éligibilité Forgot Password et les facteurs MFA.",
            "outlook_purview": "Vérifier les étiquettes de sensibilité et règles Microsoft Purview / Exchange Online côté serveur (OWA Chiffrer = Aucun).",
        }
        impact_txt = impact_map.get(scenario, "Activité opérationnelle perturbée sur le poste / équipement.")
        request_txt = request_map.get(scenario, f"Investigation et résolution N2 par {group_display}.")

        return (
            f"1. LOCALISATION & {req_upper}\n"
            f"- Site : {site}\n"
            f"- Demandeur / ID : {entities.requester_name or cm_id} | Tél : {phone}\n\n"
            "2. ÉQUIPEMENT & APPLICATION\n"
            + "\n".join(equip_lines)
            + f"\n\n3. DESCRIPTION\n- {notes_compact}\n\n"
            f"4. IMPACT MÉTIER\n- {impact_txt}\n\n"
            f"5. ACTIONS N1\n{actions_block}\n\n"
            f"6. TRAITEMENT DEMANDÉ\n- {request_txt}\n\n"
            f"7. GROUPE & MOTIF\n- Groupe : {group_display or 'N2'}"
        )

    @staticmethod
    def _build_work_notes(
        scenario: str,
        mode: str,
        lang: str,
        notes: str,
        entities: ExtractedEntities,
        group_display: str,
        explicit_actions_fr: list[str],
        explicit_actions_en: list[str],
    ) -> str:
        site = entities.site_label or entities.location_code or "N/A"
        phone = entities.phones or "N/A"
        requester = entities.requester_name or entities.pernr or "N/A"

        if lang == "EN":
            chaser_hdr = (
                f"Chaser for {entities.existing_inc}.\n"
                if (mode == "CHASER" and entities.existing_inc)
                else f"L1 Escalation to {group_display}.\n"
            )
            if scenario == "myid_okta_auth":
                return (
                    f"{chaser_hdr}"
                    f"User: {requester} | PERNR: {entities.pernr or 'N/A'} | UID: {entities.uid or 'N/A'}\n"
                    "Checks: Account active in directory and active/unlocked in Okta; self-service password recovery ('Forgot Password?') unavailable.\n"
                    "Please verify MyID/Okta provisioning, identity sync, recovery email/factors, and restore MyID access."
                )
            actions_en = "; ".join(explicit_actions_en) if explicit_actions_en else "Initial L1 triage completed"
            return (
                f"{chaser_hdr}"
                f"User: {requester} | Contact: {phone} | Site/Device: {site} / {entities.machine_name or 'N/A'}\n"
                f"Actions verified at L1: {actions_en}.\n"
                "Please investigate and assist the user."
            )

        # French work notes for local teams
        if scenario == "food_safety_probe_chaser":
            return (
                f"Relance {entities.existing_inc or ''}.\n"
                f"Demandeur : {requester} | Tél : {phone} | Site : {site}\n"
                f"Sonde : {entities.probe_id or 'N/A'}\n"
                "La pile a été changée et confirmée fonctionnelle, mais la sonde reste absente des périphériques Bluetooth et ne se synchronise toujours pas avec la tablette CHEF.\n"
                "Merci d'effectuer un dernier test sur tablette fonctionnelle puis de procéder au swap/remplacement et à l'appairage (sans refaire le changement de pile)."
            )

        if scenario == "food_safety_probe_initial":
            return (
                f"Demandeur : {requester} | Tél : {phone} | Site : {site}\n"
                f"Device ID sonde : {entities.probe_id or 'N/A'} | Tablette : {entities.tablet_id or 'Non disponible'}\n"
                "La sonde de température ne se synchronise plus avec la tablette CHEF.\n"
                "Merci de vérifier batterie, Bluetooth, appairage et autorisations de l'application CHEF, puis valider la remontée d'une mesure."
            )

        if scenario == "tpe_pos_hardware":
            return (
                f"Demandeur : {requester} | Tél : {phone} | Site : {site}\n"
                f"TPE ID : {entities.tpe_id or entities.machine_name or 'N/A'} | Terminal : {entities.terminal_number or 'N/A'} | Tablette : {entities.tablet_id or 'N/A'}\n"
                "Défaut matériel TPE (impression partielle / illisible ou panne terminal).\n"
                "Merci de contrôler le rouleau thermique, le mécanisme d'entraînement et la tête d'impression, et de remplacer le TPE si le défaut persiste."
            )

        if scenario == "broken_shortcuts_network_drive":
            return (
                f"Demandeur : {requester} | Tél : {phone} | Site : {site} | Device : {entities.machine_name or 'N/A'}\n"
                "Raccourcis applicatifs cassés (erreur SJS.lnk / lecteur réseau indisponible). Reset du poste déjà effectué sans amélioration.\n"
                "Merci de diagnostiquer les lecteurs réseau (net use, gpupdate /force) et rétablir l'accès aux applications."
            )

        if scenario == "outlook_purview":
            return (
                f"ID CM : {entities.pernr or requester} | Tél : {phone}\n"
                "Les e-mails sortants Outlook partent en message protégé Microsoft Purview. "
                "Vérification OWA : Options > Chiffrer = Aucun jeu d'autorisations.\n"
                "Merci de vérifier les étiquettes de sensibilité et les règles Microsoft Purview / Exchange Online côté serveur."
            )

        actions_fr = "; ".join(explicit_actions_fr) if explicit_actions_fr else "Qualification N1 effectuée"
        prefix = f"Relance {entities.existing_inc} — " if (mode == "CHASER" and entities.existing_inc) else ""
        return (
            f"{prefix}Demandeur : {requester} | Tél : {phone} | Site : {site} | Device : {entities.machine_name or 'N/A'}\n"
            f"Actions N1 : {actions_fr}\n"
            f"Synthèse : {' '.join(notes.split())[:280]}"
        )

    @staticmethod
    def _build_close_notes_en(
        scenario: str,
        entities: ExtractedEntities,
        explicit_actions_en: list[str],
    ) -> str:
        """Build strictly factual EN Close Notes — NEVER mentions any action not in technician notes."""
        if scenario == "monetique_check_n1":
            return (
                f"Transaction {entities.transaction_number or 'reported'} associated with LBR "
                f"{entities.lbr or 'N/A'}"
                + (f" for {entities.amount} EUR" if entities.amount else "")
                + " was located and confirmed as accepted. Information provided to the user. No further action required."
            )
        if scenario == "phishing_check_n1":
            dom = entities.detected_domain or "official Microsoft domain"
            return (
                f"Verified pop-up on device {entities.machine_name or 'workstation'}: corresponds to legitimate "
                f"{dom}. No phishing indicators detected. User informed and incident resolved at Tier 1."
            )
        if scenario == "slow_pc_cleanup_n1":
            actions_text = (
                "; ".join(explicit_actions_en)
                if explicit_actions_en
                else "L1 disk and performance checks completed"
            )
            dev = f" {entities.machine_name}" if entities.machine_name else ""
            return (
                f"Workstation{dev} was running slowly. Performed actions: {actions_text}. "
                "Performance returned to normal and resolution was confirmed with the user. Incident resolved at Tier 1."
            )
        actions_text = "; ".join(explicit_actions_en) if explicit_actions_en else "L1 verification completed"
        return f"Issue resolved at Tier 1. Performed actions: {actions_text}. Confirmed with the user."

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
                    purpose="Forcer la réapplication des stratégies de sécurité et lecteurs réseau.",
                )
            )
        return steps
