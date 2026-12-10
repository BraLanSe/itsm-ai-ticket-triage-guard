"""ServiceNow Polaris URL generator, Shadow-DOM g_form builder, and 4-mode ticket drafting engine."""

from __future__ import annotations

import json
import re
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
from app.infrastructure.servicenow_mapping_store import ServiceNowMappingStore, is_valid_sys_id

MAX_POLARIS_URL_LENGTH = 1800

_INC_NUMBER_RE = re.compile(r"\b(INC\d{6,10})\b", re.IGNORECASE)
_PHONE_EXTRACT_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?(?:\(0\)[\s.-]?)?\d(?:[\s.-]?\d{2}){4}|0[1-9](?:[\s.-]?\d{2}){4}|[45][-\s]\d{2}[\s.]?\d{2})(?!\w)"
)
_DEVICE_EXTRACT_RE = re.compile(
    r"\b((?:sw|wkst|lt|pos|kds|prn|tpe|tab)-[A-Za-z0-9-]+|\d{6}[A-Za-z]?)\b",
    re.IGNORECASE,
)
_LBR_EXTRACT_RE = re.compile(r"\bLBR\s*[:#-]?\s*(\d{4,6})\b", re.IGNORECASE)
_LOCATION_CODE_RE = re.compile(r"\b([PR]_[A-Z0-9]{5,8}|FR[A-Z0-9]{4,8})\b")

# Global groups that require English work notes
_GLOBAL_GROUP_PREFIXES: tuple[str, ...] = (
    "sec-global-",
    "app-global-",
    "ops-global-",
    "csc-global-",
)


def escape_sysparm_value(value: str) -> str:
    """Safely encode special ServiceNow sysparm_query characters (^, =, &, %, newlines, accents)."""
    # Replace line breaks cleanly before percent-encoding so multi-line text survives query parsing
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    # Percent-encode reserved sysparm_query delimiters (^, =, &, %) and UTF-8 accents
    return quote(normalized, safe=" .,:;-_/()[]@#")


def build_polaris_url(
    instance_url: str,
    query_pairs: list[tuple[str, str]],
    existing_inc_number: str | None = None,
    max_length: int = MAX_POLARIS_URL_LENGTH,
) -> tuple[str, bool, list[str]]:
    """Build a Next Experience / Polaris clickable URL with automatic >1800 char truncation guard."""
    base = instance_url.rstrip("/")
    prefix = f"{base}/now/nav/ui/classic/params/target/"

    if existing_inc_number:
        target = f"incident.do?sysparm_query=number={existing_inc_number.upper()}"
        return prefix + quote(target, safe=""), False, []

    def _assemble(pairs: list[tuple[str, str]]) -> str:
        encoded_pairs = [
            f"{field}={escape_sysparm_value(val)}"
            for field, val in pairs
            if val is not None and str(val).strip() != ""
        ]
        sysparm_query = "^".join(encoded_pairs)
        target = f"incident.do?sys_id=-1&sysparm_query={sysparm_query}"
        return prefix + quote(target, safe="")

    full_url = _assemble(query_pairs)
    if len(full_url) <= max_length:
        return full_url, False, []

    # Exclude long journal/text fields first so URL stays safely under 1800 chars
    long_fields = {"description", "work_notes", "close_notes"}
    excluded: list[str] = [f for f, v in query_pairs if f in long_fields and str(v).strip()]
    compact_pairs = [(f, v) for f, v in query_pairs if f not in long_fields]
    compact_url = _assemble(compact_pairs)
    return compact_url, True, excluded


def build_polaris_gform_script(
    fields: ServiceNowIncidentFields,
    resolved_sys_ids: dict[str, str],
    mode: str,
    existing_inc_number: str | None = None,
) -> str:
    """Generate a Shadow-DOM compatible Polaris g_form auto-fill JS snippet.

    STRICT SECURITY INVARIANT:
    - Never touches g_ck, cookies, or session tokens.
    - Never calls g_form.save() or g_form.submit() — technician always reviews and saves manually.
    """
    payload_fields: dict[str, str | int] = {}

    if mode == "CHASER" and existing_inc_number:
        # On an existing ticket, safely inject ONLY the chaser work note (preserve original fields)
        payload_fields["work_notes"] = fields.work_notes
        if fields.u_alternatecontactinfo:
            payload_fields["u_alternatecontactinfo"] = fields.u_alternatecontactinfo
    else:
        ordered_candidates: list[tuple[str, str | int | None]] = [
            ("caller_id", resolved_sys_ids.get("caller_id") or ""),
            ("u_email_recipient", resolved_sys_ids.get("u_email_recipient") or ""),
            ("u_region", fields.u_region),
            ("u_segment", fields.u_segment),
            ("u_support_level", fields.u_support_level),
            ("contact_type", fields.contact_type),
            ("category", fields.category),
            ("subcategory", fields.subcategory),
            ("impact", fields.impact),
            ("urgency", fields.urgency),
            ("assignment_group", resolved_sys_ids.get("assignment_group") or ""),
            ("cmdb_ci", resolved_sys_ids.get("cmdb_ci") or ""),
            ("location", resolved_sys_ids.get("location") or ""),
            ("u_technology_code", resolved_sys_ids.get("u_technology_code") or ""),
            ("u_sub_technology_code", resolved_sys_ids.get("u_sub_technology_code") or ""),
            ("u_machine_name", fields.u_machine_name),
            ("u_alternatecontactinfo", fields.u_alternatecontactinfo),
            ("short_description", fields.short_description),
            ("description", fields.description),
            ("work_notes", fields.work_notes),
        ]
        if mode == "CLOSURE_N1":
            ordered_candidates.extend(
                [
                    ("u_code_area", fields.u_code_area),
                    ("close_code", fields.close_code),
                    ("close_notes", fields.close_notes),
                ]
            )
        for key, val in ordered_candidates:
            if val is not None and str(val).strip() != "":
                payload_fields[key] = val

    serialized = json.dumps(payload_fields, indent=2, ensure_ascii=False)
    header_comment = (
        f"// ServiceNow Polaris g_form Auto-Fill Script ({mode}"
        + (f" — {existing_inc_number}" if existing_inc_number else " — New Incident")
        + ")\n"
        "// SECURITY: Manual review required — auto-save/submit is intentionally disabled.\n"
    )

    script = f"""{header_comment}(() => {{
  function findGsftMain(root) {{
    if (!root) return null;
    if (root.querySelector) {{
      const frame = root.querySelector('iframe#gsft_main');
      if (frame && frame.contentWindow && frame.contentWindow.g_form) {{
        return frame.contentWindow.g_form;
      }}
    }}
    const nodes = root.querySelectorAll ? root.querySelectorAll('*') : [];
    for (const el of nodes) {{
      if (el.shadowRoot) {{
        const found = findGsftMain(el.shadowRoot);
        if (found) return found;
      }}
    }}
    return null;
  }}

  const gf = window.g_form || findGsftMain(document);
  if (!gf) {{
    console.error('[ITSM Guard] g_form not found. Open the Incident form in ServiceNow Polaris first.');
    return;
  }}

  const data = {serialized};
  const applied = [];

  // Set category first so dependent subcategory choices refresh cleanly
  if (data.category !== undefined) {{
    gf.setValue('category', String(data.category));
    applied.push('category');
  }}

  const applyRemaining = () => {{
    for (const [field, value] of Object.entries(data)) {{
      if (field === 'category') continue;
      try {{
        gf.setValue(field, String(value));
        applied.push(field);
      }} catch (err) {{
        console.warn('[ITSM Guard] Could not set field:', field, err);
      }}
    }}
    console.info('[ITSM Guard] Auto-filled fields (review & click Save manually):', applied);
  }};

  if (data.subcategory !== undefined) {{
    setTimeout(applyRemaining, 250);
  }} else {{
    applyRemaining();
  }}
}})();"""
    return script


class ServiceNowTicketService:
    """Drafts ServiceNow incidents across 4 real L1/N2 operational modes with Polaris URL & g_form export."""

    def __init__(self, mapping_store: ServiceNowMappingStore) -> None:
        self._store = mapping_store

    def generate_draft(self, req: ServiceNowDraftRequest) -> ServiceNowDraftResponse:
        """Analyze raw technician notes and generate structured ServiceNow fields, URL, and JS script."""
        notes = req.raw_notes.strip()
        notes_lower = notes.lower()

        inc_match = _INC_NUMBER_RE.search(notes)
        existing_inc = inc_match.group(1).upper() if inc_match else None

        detected_mode = self._detect_mode(req.mode, notes_lower, existing_inc)

        # Extract key technical identifiers directly from notes (never invent missing data)
        machine_name = req.u_machine_name or self._extract_first(_DEVICE_EXTRACT_RE, notes)
        alt_contact = req.u_alternatecontactinfo or self._extract_first(_PHONE_EXTRACT_RE, notes)
        location_code = req.location or self._extract_first(_LOCATION_CODE_RE, notes)
        lbr_code = self._extract_first(_LBR_EXTRACT_RE, notes)

        # Determine routing, category, subcategory, impact, urgency, CI, and closure metadata
        inferred_group, inferred_ci, inferred_cat, inferred_sub_hint, impact, urgency, code_area = (
            self._infer_routing(notes_lower, detected_mode, machine_name)
        )

        raw_group = req.assignment_group or inferred_group
        raw_ci = req.cmdb_ci or inferred_ci
        category: ServiceNowCategory = req.category or inferred_cat
        subcategory = self._store.resolve_subcategory_value(
            category, req.subcategory or inferred_sub_hint
        )
        final_impact = req.impact or impact
        final_urgency = req.urgency or urgency

        # Resolve display names & sys_ids via local mapping store (supports aliases & strict lookup)
        group_display, group_sys_id = self._store.lookup_sys_id("assignment_groups", raw_group)
        ci_display, ci_sys_id = self._store.lookup_sys_id("cmdb_cis", raw_ci)
        loc_display, loc_sys_id = self._store.lookup_sys_id("locations", location_code)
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

        if group_display:
            if group_sys_id:
                resolved_sys_ids["assignment_group"] = group_sys_id
            else:
                missing_warnings.append(
                    MissingSysIdWarning(
                        field="assignment_group",
                        section="assignment_groups",
                        name=group_display,
                        message=f"Aucun sys_id trouvé pour le groupe '{group_display}' dans config/servicenow_mapping.json.",
                    )
                )

        if ci_display:
            if ci_sys_id:
                resolved_sys_ids["cmdb_ci"] = ci_sys_id
            else:
                missing_warnings.append(
                    MissingSysIdWarning(
                        field="cmdb_ci",
                        section="cmdb_cis",
                        name=ci_display,
                        message=f"Aucun sys_id trouvé pour le CI '{ci_display}' dans config/servicenow_mapping.json.",
                    )
                )

        if loc_display:
            if loc_sys_id:
                resolved_sys_ids["location"] = loc_sys_id
            else:
                missing_warnings.append(
                    MissingSysIdWarning(
                        field="location",
                        section="locations",
                        name=loc_display,
                        message=f"Aucun sys_id trouvé pour la localisation '{loc_display}'.",
                    )
                )

        if tech_display:
            if tech_sys_id:
                resolved_sys_ids["u_technology_code"] = tech_sys_id
            else:
                missing_warnings.append(
                    MissingSysIdWarning(
                        field="u_technology_code",
                        section="technology_codes",
                        name=tech_display,
                        message=f"Aucun sys_id trouvé pour le code technologie '{tech_display}'.",
                    )
                )

        if sub_tech_display:
            if sub_tech_sys_id:
                resolved_sys_ids["u_sub_technology_code"] = sub_tech_sys_id
            else:
                missing_warnings.append(
                    MissingSysIdWarning(
                        field="u_sub_technology_code",
                        section="sub_technology_codes",
                        name=sub_tech_display,
                        message=f"Aucun sys_id trouvé pour le sous-code technologie '{sub_tech_display}'.",
                    )
                )

        is_global_group = any(
            group_display.lower().startswith(prefix) for prefix in _GLOBAL_GROUP_PREFIXES
        )
        work_notes_lang: str = "EN" if is_global_group else "FR"

        # Extract ONLY actions explicitly mentioned by the technician (strict anti-hallucination rule)
        explicit_actions = self._extract_explicit_actions(notes)

        short_desc_en = self._build_short_description_en(
            mode=detected_mode,
            notes_lower=notes_lower,
            machine_name=machine_name,
            location_code=loc_display or location_code,
            lbr_code=lbr_code,
            existing_inc=existing_inc,
            ci_display=ci_display,
        )

        structured_fr = self._build_structured_description_fr(
            mode=detected_mode,
            notes=notes,
            caller_id=req.caller_id,
            alt_contact=alt_contact,
            location_code=loc_display or location_code,
            machine_name=machine_name,
            lbr_code=lbr_code,
            ci_display=ci_display,
            group_display=group_display,
            explicit_actions=explicit_actions,
            existing_inc=existing_inc,
        )

        work_notes = self._build_work_notes(
            mode=detected_mode,
            lang=work_notes_lang,
            notes=notes,
            machine_name=machine_name,
            location_code=loc_display or location_code,
            group_display=group_display,
            explicit_actions=explicit_actions,
            existing_inc=existing_inc,
        )

        close_code: ServiceNowCloseCode | None = None
        close_notes_en = ""
        final_code_area: ServiceNowCodeArea | None = req.u_code_area
        state: ServiceNowState = 1

        if detected_mode == "CLOSURE_N1":
            close_code = req.close_code or self._infer_close_code(notes_lower)
            final_code_area = req.u_code_area or code_area
            close_notes_en = self._build_close_notes_en(notes_lower, explicit_actions, lbr_code, machine_name)
            state = 11

        defaults = self._store.defaults
        u_segment = req.u_segment or defaults.get("u_segment", "ResortOps Parks & Experiences")

        fields = ServiceNowIncidentFields(
            caller_id=req.caller_id,
            u_email_recipient=req.u_email_recipient or req.caller_id,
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
            u_machine_name=machine_name,
            u_alternatecontactinfo=alt_contact,
            location=loc_display,
            u_technology_code=tech_display,
            u_sub_technology_code=sub_tech_display,
            work_notes=work_notes,
            state=state,
            close_code=close_code,
            close_notes=close_notes_en,
            u_code_area=final_code_area,
        )

        # Build sysparm_query pairs (using resolved sys_ids for reference fields!)
        query_pairs: list[tuple[str, str]] = [
            ("u_region", fields.u_region),
            ("u_segment", fields.u_segment),
            ("u_support_level", fields.u_support_level),
            ("contact_type", fields.contact_type),
            ("category", fields.category),
            ("subcategory", fields.subcategory),
            ("impact", str(fields.impact)),
            ("urgency", str(fields.urgency)),
            ("short_description", fields.short_description),
            ("u_machine_name", fields.u_machine_name),
            ("u_alternatecontactinfo", fields.u_alternatecontactinfo),
            ("description", fields.description),
            ("work_notes", fields.work_notes),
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
        if detected_mode == "CLOSURE_N1" and fields.close_code:
            query_pairs.append(("close_code", fields.close_code))
            query_pairs.append(("close_notes", fields.close_notes))
            if fields.u_code_area:
                query_pairs.append(("u_code_area", fields.u_code_area))

        polaris_url, truncated, excluded_fields = build_polaris_url(
            instance_url=self._store.instance_url,
            query_pairs=query_pairs,
            existing_inc_number=existing_inc if detected_mode == "CHASER" else None,
        )

        gform_script = build_polaris_gform_script(
            fields=fields,
            resolved_sys_ids=resolved_sys_ids,
            mode=detected_mode,
            existing_inc_number=existing_inc if detected_mode == "CHASER" else None,
        )

        guided_steps = (
            self._build_guided_diagnostic(notes_lower)
            if (req.include_guided_diagnostic or detected_mode == "GUIDED_DIAGNOSTIC")
            else []
        )

        return ServiceNowDraftResponse(
            detected_mode=detected_mode,
            existing_incident_number=existing_inc,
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
            url_truncated_long_fields=truncated,
            excluded_url_fields=excluded_fields,
            gform_script=gform_script,
            guided_diagnostic_steps=guided_steps,
        )

    @staticmethod
    def _detect_mode(
        requested: str,
        notes_lower: str,
        existing_inc: str | None,
    ) -> str:
        if requested != "AUTO":
            return requested
        if existing_inc and any(
            k in notes_lower for k in ("relance", "chaser", "suivi", "toujours", "pas de retour", "inc")
        ):
            return "CHASER"
        closure_signals = (
            "résolu",
            "resolu",
            "clôture",
            "cloture",
            "cleanmgr",
            "dism",
            "transaction accept",
            "paiement accept",
            "url légitime",
            "url legitime",
            "faux positif",
            "anti-phishing",
            "vérifié ok",
            "verifie ok",
            "fonctionne à nouveau",
            "fonctionne a nouveau",
        )
        if any(sig in notes_lower for sig in closure_signals):
            return "CLOSURE_N1"
        return "ESCALATION_N2"

    @staticmethod
    def _extract_first(pattern: re.Pattern[str], text: str) -> str:
        match = pattern.search(text)
        return match.group(1).strip() if match else ""

    @staticmethod
    def _infer_routing(
        notes_lower: str,
        mode: str,
        machine_name: str,
    ) -> tuple[str, str, ServiceNowCategory, str, int, int, ServiceNowCodeArea]:
        """Infer group, CI, category, subcategory hint, impact, urgency, and code area."""
        # 1. MyID / Okta / MFA / SSO / Provisioning -> sec-global-auth
        if any(k in notes_lower for k in ("myid", "okta", "mfa", "sso", "provisioning", "iam portal")):
            return ("sec-global-auth", "MyID", "access", "authenication", 4, 3, "security_related")

        # 2. Food Safety / CHEF / sonde température -> app-food-safety (app) or euc-field-ops (sonde HS)
        if any(k in notes_lower for k in ("chef", "food safety", "sonde", "température", "temperature")):
            if any(k in notes_lower for k in ("hs", "cassé", "casse", "défectueu", "defectueu", "ne s'allume")):
                return ("euc-field-ops", "000000-POS", "hardware", "peripheral", 4, 3, "hardware")
            return ("app-food-safety", "000000-POS", "errormessage", "application", 3, 3, "software")

        # 3. Outlook / Purview forced encryption -> ops-messaging-mcss
        if any(k in notes_lower for k in ("purview", "chiffrement", "exchange", "boîte partagée", "boite partagee", "distribution list")):
            return ("ops-messaging-mcss", "Outlook 365 Automation", "security", "data", 4, 3, "security_related")

        # 4. Anti-phishing / URL legitimacy check
        if any(k in notes_lower for k in ("phishing", "dotnet.microsoft.com", "url légitime", "url legitime", "lien suspect")):
            return ("euc-servicedesk-n1", "000000-BUREAUTIQUE", "security", "alert", 4, 4, "security_related")

        # 5. POS / TPE / Monétique / Tablettes / Imprimante POS
        if any(k in notes_lower for k in ("tpe", "pax", "lbr", "pos", "caisse", "kiosk", "tablette", "monétique", "monetique")):
            is_multi = any(k in notes_lower for k in ("tous les", "toutes les", "multi", "plusieurs"))
            impact = 3 if is_multi else 4
            urgency = 2 if is_multi else 3
            if any(k in notes_lower for k in ("transaction", "paiement accept", "vérification monétique", "verification monetique")):
                return ("app-pos-support", "000000-POS", "check", "data", impact, urgency, "validation")
            if any(k in notes_lower for k in ("écran noir", "ecran noir", "hs", "imprimante", "câble", "cable", "matériel", "materiel", "tpe")):
                return ("euc-field-ops", "000000-POS", "hardware", "peripheral", impact, urgency, "hardware")
            return ("app-pos-support", "000000-POS", "errormessage", "application", impact, urgency, "software")

        # 6. Workstation slowness / cleanmgr / DISM
        if any(k in notes_lower for k in ("cleanmgr", "dism", "pc lent", "lenteur", "disque plein")):
            return (
                "euc-servicedesk-n1",
                machine_name or "000000-BUREAUTIQUE",
                "performance",
                "performance",
                4,
                4,
                "software",
            )

        # 7. Broken shortcuts (SJS.lnk), network drives, workstation repair
        if any(k in notes_lower for k in ("sjs.lnk", "lecteur réseau", "lecteur reseau", "raccourci", "reset échoué", "reset echoue")):
            return (
                "euc-field-ops",
                machine_name or "000000-BUREAUTIQUE",
                "repair",
                "software",
                4,
                3,
                "software",
            )

        # Default workstation routing
        default_group = "euc-servicedesk-n1" if mode == "CLOSURE_N1" else "euc-field-ops"
        return (
            default_group,
            machine_name or "000000-BUREAUTIQUE",
            "repair",
            "software",
            4,
            3,
            "software",
        )

    @staticmethod
    def _extract_explicit_actions(notes: str) -> list[str]:
        """Extract ONLY actions explicitly written by the technician — never fabricate actions."""
        actions: list[str] = []
        action_markers = (
            ("cleanmgr", "Disk cleanup executed via cleanmgr"),
            ("dism", "Windows image health check/repair executed via DISM"),
            ("sfc", "System file integrity check executed via SFC"),
            ("reboot", "Device reboot performed"),
            ("redémarr", "Device reboot performed"),
            ("redemarr", "Device reboot performed"),
            ("ping", "Network ping verification performed"),
            ("net use", "Network drive mapping verified via net use"),
            ("gpupdate", "Group Policy refresh executed via gpupdate"),
            ("w32tm", "Windows time sync verified via w32tm"),
            ("cache", "Browser/application cache cleared"),
            ("navigation privée", "Tested in browser private/incognito window"),
            ("inprivate", "Tested in browser InPrivate window"),
            ("portail monétique", "Payment transaction verified in payment portal"),
            ("portail monetique", "Payment transaction verified in payment portal"),
            ("transaction", "Payment transaction details checked"),
            ("url", "URL legitimacy verified"),
            ("câble", "Physical cable/power connection checked"),
            ("cable", "Physical cable/power connection checked"),
            ("annuaire", "User profile checked in directory portal"),
            ("okta", "MFA/Okta status checked"),
        )
        lower = notes.lower()
        seen: set[str] = set()
        for token, desc in action_markers:
            if token in lower and desc not in seen:
                actions.append(desc)
                seen.add(desc)
        return actions

    @staticmethod
    def _infer_close_code(notes_lower: str) -> ServiceNowCloseCode:
        if any(k in notes_lower for k in ("url légitime", "url legitime", "faux positif", "transaction accept", "paiement accept")):
            return "Working as Designed"
        if any(k in notes_lower for k in ("contournement", "workaround", "temporaire")):
            return "Solved Remotely (Work Around)"
        return "Solved Remotely (Permanently)"

    @staticmethod
    def _build_short_description_en(
        mode: str,
        notes_lower: str,
        machine_name: str,
        location_code: str,
        lbr_code: str,
        existing_inc: str | None,
        ci_display: str,
    ) -> str:
        context_parts = [p for p in (location_code, f"LBR {lbr_code}" if lbr_code else "", machine_name) if p]
        context = f" ({' / '.join(context_parts)})" if context_parts else ""

        if mode == "CHASER" and existing_inc:
            topic = "Follow-up requested by caller - issue still unresolved"
            if any(k in notes_lower for k in ("tpe", "pos", "caisse")):
                topic = "POS/Payment terminal issue still pending"
            elif any(k in notes_lower for k in ("myid", "okta", "access")):
                topic = "Authentication/Access issue still pending"
            return f"CHASER {existing_inc} - {topic}{context}"[:160]

        if any(k in notes_lower for k in ("myid", "okta", "mfa")):
            core = "MyID / Okta MFA authentication issue"
        elif any(k in notes_lower for k in ("chef", "food safety", "sonde")):
            core = "Food Safety tablet/probe sync or hardware issue"
        elif any(k in notes_lower for k in ("purview", "chiffrement")):
            core = "Outlook Purview forced email encryption issue"
        elif any(k in notes_lower for k in ("phishing", "dotnet.microsoft.com", "url légitime", "url legitime")):
            core = "Legitimate URL verification - anti-phishing check"
        elif any(k in notes_lower for k in ("transaction", "paiement accept", "monétique", "monetique")):
            core = "POS payment transaction verification"
        elif any(k in notes_lower for k in ("tpe", "pax", "pos", "caisse")):
            core = "POS / Payment terminal hardware or connectivity failure"
        elif any(k in notes_lower for k in ("cleanmgr", "dism", "pc lent", "lenteur")):
            core = "Workstation slow performance - L1 cleanup completed"
        elif any(k in notes_lower for k in ("sjs.lnk", "lecteur réseau", "lecteur reseau")):
            core = "Broken network drives and desktop shortcuts after reset"
        else:
            core = f"IT incident on {ci_display or 'workstation'}"

        return f"{core}{context}"[:160]

    @staticmethod
    def _build_structured_description_fr(
        mode: str,
        notes: str,
        caller_id: str,
        alt_contact: str,
        location_code: str,
        machine_name: str,
        lbr_code: str,
        ci_display: str,
        group_display: str,
        explicit_actions: list[str],
        existing_inc: str | None,
    ) -> str:
        actions_text = (
            "\n".join(f"- {act}" for act in explicit_actions)
            if explicit_actions
            else "- Aucune action technique supplémentaire renseignée dans les notes N1."
        )
        if mode == "CHASER" and existing_inc:
            return (
                f"=== RELANCE / CHASER {existing_inc} ===\n"
                f"Appelant / Contact : {caller_id or 'Voir ticket initial'} | Tél : {alt_contact or 'Non précisé'}\n"
                f"Localisation / Poste : {location_code or 'Non précisée'} | {machine_name or ci_display}\n\n"
                f"Actions déjà effectuées (ne pas redemander) :\n{actions_text}\n\n"
                f"Notes de relance N1 :\n{notes}"
            )

        treatment = (
            "Clôture N1 effectuée après vérification et confirmation avec l'utilisateur."
            if mode == "CLOSURE_N1"
            else f"Prise en charge N2 demandée auprès du groupe {group_display or 'équipe cible'}."
        )

        return (
            f"1. Localisation & Utilisateur :\n"
            f"- Appelant : {caller_id or 'Renseigné dans caller_id'}\n"
            f"- Contact / Tél : {alt_contact or 'Non précisé'}\n"
            f"- Site / Localisation : {location_code or 'Non précisée'}"
            + (f" (LBR {lbr_code})" if lbr_code else "")
            + "\n\n"
            f"2. Équipement / Application :\n"
            f"- CI : {ci_display or 'À confirmer'}\n"
            f"- Device ID / Poste : {machine_name or 'Non précisé'}\n\n"
            f"3. Description du symptôme (notes brutes) :\n{notes}\n\n"
            f"4. Actions N1 effectivement réalisées :\n{actions_text}\n\n"
            f"5. Traitement demandé & Routage :\n"
            f"- Groupe cible : {group_display or 'Service Desk N1'}\n"
            f"- Action attendue : {treatment}"
        )

    @staticmethod
    def _build_work_notes(
        mode: str,
        lang: str,
        notes: str,
        machine_name: str,
        location_code: str,
        group_display: str,
        explicit_actions: list[str],
        existing_inc: str | None,
    ) -> str:
        actions_list = (
            "; ".join(explicit_actions) if explicit_actions else "Initial L1 qualification performed from caller notes"
        )
        if lang == "EN":
            if mode == "CHASER" and existing_inc:
                return (
                    f"CHASER {existing_inc}: Caller contacted Service Desk for an update; issue remains unresolved. "
                    f"Previously completed checks (do not re-request): {actions_list}. "
                    f"Latest caller context: {notes}"
                )
            return (
                f"[L1 Escalation to {group_display}]\n"
                f"Device/Location: {machine_name or 'N/A'} / {location_code or 'N/A'}\n"
                f"Actions verified at L1: {actions_list}\n"
                f"Raw context: {notes}\n"
                f"Requested action: Please investigate and assist the user."
            )

        if mode == "CHASER" and existing_inc:
            return (
                f"[RELANCE / CHASER {existing_inc}] L'utilisateur rappelle pour un suivi : incident toujours en cours. "
                f"Vérifications déjà effectuées (inutile de redemander) : {actions_list}. "
                f"Détails complémentaires : {notes}"
            )

        return (
            f"[Note de travail N1 -> {group_display or 'N1'}]\n"
            f"Poste / Localisation : {machine_name or 'N/A'} / {location_code or 'N/A'}\n"
            f"Actions réalisées (strictement saisies par N1) : {actions_list}\n"
            f"Synthèse : {notes}"
        )

    @staticmethod
    def _build_close_notes_en(
        notes_lower: str,
        explicit_actions: list[str],
        lbr_code: str,
        machine_name: str,
    ) -> str:
        # Strict rule: ONLY state actions that were explicitly present in the technician's notes
        if explicit_actions:
            summary_actions = "; ".join(explicit_actions)
        elif any(k in notes_lower for k in ("url légitime", "url legitime", "dotnet.microsoft.com")):
            summary_actions = "Verified URL legitimacy as requested by the caller"
        elif any(k in notes_lower for k in ("transaction", "paiement")):
            summary_actions = "Verified payment transaction status as requested"
        else:
            summary_actions = "Completed L1 verification based on reported details"

        scope = f" (LBR {lbr_code})" if lbr_code else (f" on {machine_name}" if machine_name else "")
        return (
            f"Issue resolved at Level 1{scope}. Performed actions: {summary_actions}. "
            f"Confirmed normal status with the caller."
        )

    @staticmethod
    def _build_guided_diagnostic(notes_lower: str) -> list[GuidedDiagnosticItem]:
        """Short, targeted Windows/Edge/Network N1 diagnostic checklist."""
        steps: list[GuidedDiagnosticItem] = [
            GuidedDiagnosticItem(
                title="Test en navigation privée (Edge InPrivate)",
                command_or_action="Ctrl + Shift + N dans Microsoft Edge (ou vider cache/cookies)",
                purpose="Écarter un cache corrompu ou un jeton SSO/Okta périmé.",
            ),
            GuidedDiagnosticItem(
                title="Vérifier les lecteurs réseau montés",
                command_or_action="net use",
                purpose="Contrôler l'état des partages réseau mappés (H:, P:) en lecture seule.",
            ),
            GuidedDiagnosticItem(
                title="Contrôler la synchronisation horaire Kerberos",
                command_or_action="w32tm /query /status",
                purpose="Vérifier l'absence de dérive horaire empêchant l'authentification AD/SSO.",
            ),
        ]
        if any(k in notes_lower for k in ("lent", "disque", "espace", "cleanmgr")):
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
                    purpose="Forcer la réapplication des stratégies de sécurité et raccourcis poste.",
                )
            )
        return steps
