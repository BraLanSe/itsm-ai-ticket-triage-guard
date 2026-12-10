"""Regression and API tests for ServiceNow direct incident.do/nav_to.do URLs, SAP access routing, and FR/EN rules."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import unquote

import httpx

from app.application.servicenow_service import (
    MAX_POLARIS_URL_LENGTH,
    ServiceNowTicketService,
    build_nav_to_url,
    build_polaris_url,
    clean_and_normalize_text,
    escape_sysparm_value,
    resolve_ticket_language,
)
from app.core.config import Settings
from app.domain.servicenow_models import (
    MappingEntryUpdateRequest,
    MappingMergeRequest,
    ServiceNowDraftRequest,
    SubcategoryChoice,
)
from app.infrastructure.servicenow_mapping_store import ServiceNowMappingStore
from app.main import create_app


def _make_store(tmp_path: Path) -> ServiceNowMappingStore:
    example = tmp_path / "servicenow_mapping.example.json"
    local = tmp_path / "servicenow_mapping.json"
    example.write_text(
        json.dumps(
            {
                "instance_url": "https://itsm.resortops.local",
                "defaults": {
                    "u_region": "EMEA",
                    "u_segment": "ResortOps Parks & Experiences",
                    "u_support_level": "Level 1",
                    "contact_type": "phone",
                },
                "assignment_groups": {
                    "csc-site-fo": "11111111111111111111111111111111",
                    "csc-site-bo": "22222222222222222222222222222222",
                    "euc-field-ops": "33333333333333333333333333333333",
                    "euc-workstation-l2": "44444444444444444444444444444444",
                    "app-site-food-safety": "55555555555555555555555555555555",
                    "app-site-support-pos": "66666666666666666666666666666666",
                    "app-global-portal": "77777777777777777777777777777777",
                    "sec-global-auth": "88888888888888888888888888888888",
                },
                "cmdb_cis": {
                    "000000-POS": "99999999999999999999999999999999",
                    "000000-BUREAUTIQUE": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    "MyID": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                    "Okta - DSS": "cccccccccccccccccccccccccccccccc",
                    "Outlook 365 Automation": "dddddddddddddddddddddddddddddddd",
                    "SAP BRIM": "edededededededededededededededed",
                    "sw-site-900001": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                },
                "locations": {
                    "R_GH0001": "ffffffffffffffffffffffffffffffff",
                    "P_SITE03": "1234567890abcdef1234567890abcdef",
                },
                "location_aliases": {
                    "grand hotel": "R_GH0001",
                },
                "subcategories_by_category": {
                    "access": [
                        {"value": "security_authentication_login", "label": "Security Authentication / Login"},
                        {"value": "network_connectivity", "label": "Network Connectivity"},
                    ],
                    "performance": [
                        {"value": "function_not_working", "label": "Function Not Working"},
                        {"value": "degraded", "label": "Degraded"},
                    ],
                    "check": [
                        {"value": "functionality", "label": "Functionality"},
                        {"value": "data", "label": "Data"},
                    ],
                    "repair": [
                        {"value": "hardware", "label": "Hardware"},
                        {"value": "peripheral", "label": "Peripheral"},
                        {"value": "application", "label": "Application"},
                        {"value": "software", "label": "Software"},
                        {"value": "authenication", "label": "Authentication"},
                    ],
                    "errormessage": [
                        {"value": "software", "label": "Software"},
                        {"value": "network_connectivity", "label": "Network Connectivity"},
                    ],
                    "security": [
                        {"value": "alert", "label": "Alert"},
                        {"value": "authenication", "label": "Authentication"},
                    ],
                    # Parasitic categories that MUST be ignored on load
                    "VZ eBonding": [{"value": "HARDWARE", "label": "HARDWARE"}],
                    "Service-now IT": [{"value": "Performance", "label": "Performance"}],
                    "SFDC Case": [{"value": "Performance", "label": "Performance"}],
                },
            }
        ),
        encoding="utf-8",
    )
    return ServiceNowMappingStore(local_path=local, example_path=example)


def test_resolve_ticket_language_and_typo_normalization() -> None:
    """Strict language rule ('global' -> EN else FR) & shorthand/typo dictionary."""
    assert resolve_ticket_language("sec-global-auth") == "en"
    assert resolve_ticket_language("app-global-portal") == "en"
    assert resolve_ticket_language("OPS-GLOBAL-IAM") == "en"
    assert resolve_ticket_language("csc-site-fo") == "fr"
    assert resolve_ticket_language("euc-field-ops") == "fr"
    assert resolve_ticket_language("app-site-food-safety") == "fr"
    assert resolve_ticket_language("") == "fr"

    cleaned = clean_and_normalize_text(
        "pb con sap reset mdp compte debloque GARITE DE SECURITE PAYEMENT TERMIANL FISHING APLICATION SJS.INK"
    )
    assert "problème de connexion sap" in cleaned.lower()
    assert "réinitialisation du mot de passe" in cleaned.lower()
    assert "compte débloqué" in cleaned.lower()
    assert "guérite de sécurité" in cleaned.lower()
    assert "paiement" in cleaned.lower()
    assert "terminal" in cleaned.lower()
    assert "phishing" in cleaned.lower()
    assert "application" in cleaned.lower()
    assert "SJS.lnk" in cleaned


def test_case1_local_group_slow_pc_is_100_percent_french_and_direct_url(tmp_path: Path) -> None:
    """Case 1: Local group (csc-site-fo) WKST-PARK-042 -> FR prose + single-encoded incident.do URL."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = (
        "Poste WKST-PARK-042 très lent signalé par utilisateur au 4-55-12. "
        "Actions réalisées : nettoyage disque via cleanmgr et vérification intégrité image Windows via DISM. "
        "Redémarrage effectué, performances revenues à la normale, confirmé avec l'utilisateur. Résolu N1."
    )
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "CLOSURE_N1"
    assert draft.ticket_language == "fr"
    assert draft.work_notes_language == "FR"
    assert draft.fields.assignment_group == "csc-site-fo"
    assert draft.fields.cmdb_ci == "000000-BUREAUTIQUE"
    assert draft.fields.u_machine_name == "WKST-PARK-042"
    assert draft.fields.u_alternatecontactinfo == "4-55-12"
    assert draft.fields.category == "performance"
    assert draft.fields.subcategory == "degraded"
    assert draft.fields.close_code == "Solved Remotely (Permanently)"
    assert draft.fields.u_code_area == "software"
    assert draft.fields.u_support_level == "Level 1"

    assert (
        draft.fields.short_description
        == "PC lent - Nettoyage disque effectué - Poste WKST-PARK-042 - Résolu"
    )
    assert "Slow PC" not in draft.fields.short_description
    assert "Workstation was running slowly" not in draft.fields.close_notes
    assert "Lenteurs signalées sur le poste WKST-PARK-042" in draft.fields.close_notes
    assert "Incident résolu au N1" in draft.fields.close_notes
    assert "3. PROBLÈME" in draft.fields.description

    assert "cleanmgr" in draft.fields.close_notes.lower()
    assert "dism" in draft.fields.close_notes.lower()
    assert "hibernation" not in draft.fields.close_notes.lower()
    assert "gpupdate" not in draft.fields.close_notes.lower()

    # Direct incident.do URL (single encoding, <= 2000 chars, no /params/target/)
    assert draft.url_truncated_long_fields is False
    assert draft.url_length <= MAX_POLARIS_URL_LENGTH
    assert draft.polaris_url.startswith(
        "https://itsm.resortops.local/incident.do?sys_id=-1&sysparm_query="
    )
    assert "/params/target/" not in draft.polaris_url
    query_part = draft.polaris_url.split("sysparm_query=", 1)[1]
    assert "&" not in query_part
    decoded_once = unquote(query_part)
    assert "assignment_group=11111111111111111111111111111111" in decoded_once
    assert "cmdb_ci=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in decoded_once
    assert "short_description=PC lent - Nettoyage disque effectué - Poste WKST-PARK-042 - Résolu" in decoded_once
    assert "description=" in decoded_once
    assert "close_notes=" in decoded_once
    assert "close_code=Solved Remotely (Permanently)" in decoded_once

    # Secondary nav_to.do wrapper strictly encodes internal & as %26
    assert draft.nav_to_url.startswith(
        "https://itsm.resortops.local/nav_to.do?uri=%2Fincident.do%3Fsys_id%3D-1%26sysparm_query%3D"
    )


def test_case2_messy_allcaps_tpe_sorted_cleaned_and_100_percent_french(tmp_path: Path) -> None:
    """Case 2: Messy single-line ALL-CAPS TPE note with typos -> sorted, spell-checked, 100% FR."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = (
        "NORTH PAVILION TPE BLANC AVEC LES TABLETTE DE PAYEMENT LES TICKET SORTE A MOITIE "
        "ET TOUTES LES ECRITURES QUI SONT EFFACES ID CLAIRE DUPONT NUM TEL 0612345678 / 50099 "
        "ID TPE 900297 NUM TERMIANL 9628 ID DEVICE TABLETTE 900607"
    )
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "ESCALATION_N2"
    assert draft.ticket_language == "fr"
    assert draft.work_notes_language == "FR"
    assert draft.fields.assignment_group == "euc-field-ops"
    assert draft.fields.cmdb_ci == "000000-POS"
    assert draft.fields.category == "repair"
    assert draft.fields.subcategory == "hardware"

    assert draft.fields.u_machine_name == "900297"
    assert draft.fields.u_alternatecontactinfo == "06 12 34 56 78 / 50099"
    assert draft.parsed_fields.caller_name == "Claire Dupont"
    assert draft.parsed_fields.site == "North Pavilion"
    assert draft.parsed_fields.tpe_id == "900297"
    assert draft.parsed_fields.terminal_number == "#9628"
    assert draft.parsed_fields.tablet_id == "900607"

    combined = (
        draft.fields.short_description
        + "\n"
        + draft.fields.description
        + "\n"
        + draft.fields.work_notes
    )
    for bad_token in ("PAYEMENT", "TERMIANL", "SORTE A MOITIE", "EFFACES", "LES TABLETTE"):
        assert bad_token not in combined

    assert (
        draft.fields.short_description
        == "North Pavilion - TPE 900297 imprime des tickets partiels et illisibles"
    )
    assert "imprime des tickets partiels/illisibles" in draft.fields.description
    assert "#9628" in draft.fields.work_notes
    assert "900607" in draft.fields.work_notes
    assert "Merci de contrôler" in draft.fields.work_notes
    assert draft.url_truncated_long_fields is False
    assert draft.url_length <= MAX_POLARIS_URL_LENGTH


def test_case3_global_groups_are_100_percent_english_and_manual_switch_flips_language(
    tmp_path: Path,
) -> None:
    """Case 3: Global groups (sec-global-auth & app-global-portal) -> 100% EN; manual switch flips FR<->EN."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    auth_notes = (
        "Staff Portal arrive pas a se connecter\n"
        "INC0100002\n"
        "Pas acces a MyID\n"
        "Name\tMARTIN, ALEX\n"
        "PERNR\t80000103\n"
        "UID\tALEXM001\n"
        "Okta Account Status\nACTIVE\nOkta Lock Status\tUnlocked\n"
        'Eligible for Password Reset with "Forgot Password?" link\tNo'
    )
    auth_draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=auth_notes, mode="AUTO"))

    assert auth_draft.detected_mode == "CHASER"
    assert auth_draft.ticket_language == "en"
    assert auth_draft.work_notes_language == "EN"
    assert auth_draft.existing_incident_number == "INC0100002"
    assert auth_draft.fields.assignment_group == "sec-global-auth"
    assert auth_draft.fields.cmdb_ci == "MyID"
    assert auth_draft.fields.category == "access"
    assert auth_draft.fields.subcategory == "security_authentication_login"
    assert (
        auth_draft.fields.short_description
        == "CHASER INC0100002 - MyID unavailable despite active and unlocked Okta account"
    )
    assert "1. RELATED INCIDENT" in auth_draft.fields.description
    assert "5. REQUESTED ACTION" in auth_draft.fields.description
    assert "ALEXM001" in auth_draft.fields.work_notes
    assert "80000103" in auth_draft.fields.work_notes
    assert "Please verify" in auth_draft.fields.work_notes
    assert auth_draft.polaris_url == "https://itsm.resortops.local/incident.do?sysparm_query=number%3DINC0100002"

    portal_draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Staff Portal affiche une erreur applicative bloquante pour PERNR 80000109.",
            mode="AUTO",
        )
    )
    assert portal_draft.ticket_language == "en"
    assert portal_draft.fields.assignment_group == "app-global-portal"
    assert portal_draft.fields.short_description == "Staff Portal application issue"
    assert "3. ISSUE DESCRIPTION" in portal_draft.fields.description
    assert "Please investigate" in portal_draft.fields.work_notes

    switched = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "Poste WKST-PARK-042 très lent au 4-55-12. Nettoyage disque cleanmgr "
                "et DISM effectués, confirmé avec l'utilisateur. Résolu N1."
            ),
            mode="AUTO",
            assignment_group="sec-global-auth",
        )
    )
    assert switched.ticket_language == "en"
    assert switched.fields.short_description.startswith("Slow PC - Disk cleanup completed")
    assert "4. L1 ACTIONS COMPLETED" in switched.fields.description
    assert "Incident resolved at L1" in switched.fields.close_notes


def test_case4_chef_probe_initial_and_chaser_stay_french(tmp_path: Path) -> None:
    """Case 4: Local CHEF probe (app-site-food-safety -> euc-field-ops on CHASER) -> 100% FR + incident.do."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    initial_notes = (
        "Sonde de la Tablette chef ne se synchronise plus\n"
        "Device du thermométre: 900358\n"
        "Device ID de la tablette: pas de Device\n"
        "ALEX MARTIN\n"
        "Tél: +33 1 00 00 00 00 / 4 27 91\n"
        "Location: Bistro Central / cuisine"
    )
    initial = service.generate_draft(ServiceNowDraftRequest(raw_notes=initial_notes, mode="AUTO"))
    assert initial.detected_mode == "ESCALATION_N2"
    assert initial.ticket_language == "fr"
    assert initial.fields.assignment_group == "app-site-food-safety"
    assert initial.fields.cmdb_ci == "000000-POS"
    assert initial.fields.category == "repair"
    assert initial.fields.subcategory == "application"
    assert initial.parsed_fields.site == "Bistro Central"
    assert initial.parsed_fields.zone == "Cuisine"
    assert "42791" in initial.fields.u_alternatecontactinfo
    assert (
        initial.fields.short_description
        == "Bistro Central - Sonde température 900358 ne se synchronise plus avec la tablette CHEF"
    )
    assert initial.url_truncated_long_fields is False
    assert initial.url_length <= MAX_POLARIS_URL_LENGTH

    chaser_notes = (
        "Sonde de la Tablette chef ne se synchronise plus\n"
        "Device du thermométre: 900358\n"
        "ALEX MARTIN\n"
        "Tél: +33 1 00 00 00 00 / 4 27 91\n"
        "Location: Bistro Central / cuisine\n"
        "L'incident INC0100001 : la pile a été changée et fonctionne parfaitement "
        "mais le problème est toujours présent et la sonde reste absente Bluetooth."
    )
    chaser = service.generate_draft(ServiceNowDraftRequest(raw_notes=chaser_notes, mode="AUTO"))
    assert chaser.detected_mode == "CHASER"
    assert chaser.ticket_language == "fr"
    assert chaser.existing_incident_number == "INC0100001"
    assert chaser.fields.assignment_group == "euc-field-ops"
    assert chaser.fields.subcategory == "peripheral"
    assert chaser.fields.short_description.startswith("RELANCE INC0100001 - ")
    assert "sans refaire le changement de pile" in chaser.fields.work_notes.lower()
    assert chaser.polaris_url == "https://itsm.resortops.local/incident.do?sysparm_query=number%3DINC0100001"
    assert chaser.nav_to_url == (
        "https://itsm.resortops.local/nav_to.do?uri=%2Fincident.do%3Fsysparm_query%3Dnumber%253DINC0100001"
    )


def test_case5_saml_single_encoding_nav_to_wrapper_and_zero_console_secrets(tmp_path: Path) -> None:
    """Case 5: Verify strict single encoding on incident.do, %26 in nav_to.do, and safe truncation <= 2000."""
    assert escape_sysparm_value("a^b\r\nc") == "a^^b\nc"

    url, truncated, excluded = build_polaris_url(
        instance_url="https://itsm.resortops.local",
        query_pairs=[
            ("assignment_group", "11111111111111111111111111111111"),
            ("short_description", "Check ^ special = value & 100%"),
            ("description", "Ligne 1 éàèç\nLigne 2 ^ test"),
        ],
    )
    assert truncated is False
    assert excluded == []
    assert url.startswith("https://itsm.resortops.local/incident.do?sys_id=-1&sysparm_query=")
    assert "/params/target/" not in url
    query_val = url.split("sysparm_query=", 1)[1]
    assert "&" not in query_val  # critical: never unencoded '&' after sys_id=-1&sysparm_query=
    assert "%3D" in query_val
    assert "%5E" in query_val
    assert "%0A" in query_val
    assert "%5E%5E" in query_val

    nav_url = build_nav_to_url("https://itsm.resortops.local", url)
    assert nav_url.startswith(
        "https://itsm.resortops.local/nav_to.do?uri=%2Fincident.do%3Fsys_id%3D-1%26sysparm_query%3D"
    )

    huge_desc = "Détail incident très long avec accents éàèçù. " * 200
    trimmed_url, was_trimmed, trimmed_fields = build_polaris_url(
        instance_url="https://itsm.resortops.local",
        query_pairs=[
            ("assignment_group", "11111111111111111111111111111111"),
            ("short_description", "Long description stress test"),
            ("description", huge_desc),
            ("close_code", "Solved Remotely (Permanently)"),
            ("close_notes", "Resolved at L1."),
        ],
    )
    assert was_trimmed is True
    assert len(trimmed_url) <= MAX_POLARIS_URL_LENGTH
    assert trimmed_fields == ["description (raccourcie)"]
    decoded_trimmed = unquote(trimmed_url.split("sysparm_query=", 1)[1])
    assert "close_code=Solved Remotely (Permanently)" in decoded_trimmed
    assert "close_notes=Resolved at L1." in decoded_trimmed

    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)
    draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Poste WKST-PARK-042 lent, nettoyage cleanmgr effectué au 4-55-12, résolu N1.",
            mode="AUTO",
        )
    )
    serialized = draft.model_dump_json()
    assert "g_ck" not in serialized
    assert "g_form.save" not in serialized
    assert "g_form.submit" not in serialized
    assert draft.gform_script == ""


def test_case6_sap_shorthand_access_reset_n1_french(tmp_path: Path) -> None:
    """Case 6: Real SAP shorthand note -> access/security_authentication_login, SAP BRIM, dynamic FR conclusion."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = "Problème con sap reset mdp compte debloque USER SAP S900152 80000153 900213"
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "CLOSURE_N1"
    assert draft.ticket_language == "fr"
    assert draft.work_notes_language == "FR"
    assert draft.fields.assignment_group == "csc-site-fo"
    assert draft.fields.cmdb_ci == "SAP BRIM"
    assert draft.fields.category == "access"
    assert draft.fields.subcategory == "security_authentication_login"
    assert draft.fields.u_code_area == "software"
    assert draft.parsed_fields.sap_user == "S900152"
    assert draft.parsed_fields.cm_id == "80000153"
    assert draft.fields.u_machine_name == "900213"

    # Real N1 actions extracted (never generic Qualification N1)
    assert "Réinitialisation du mot de passe effectuée." in draft.parsed_fields.actions_done
    assert "Déblocage du compte effectué." in draft.parsed_fields.actions_done
    assert "Réinitialisation du mot de passe effectuée." in draft.fields.description
    assert "Déblocage du compte effectué." in draft.fields.description

    # Never leaks 'con sap' or hardcoded 'Performances rétablies'
    combined = (
        draft.fields.short_description
        + "\n"
        + draft.fields.description
        + "\n"
        + draft.fields.close_notes
    )
    assert "con sap" not in combined.lower()
    assert "Performances rétablies" not in combined
    assert "Compte débloqué / mot de passe réinitialisé" in draft.fields.description
    assert "Compte débloqué / mot de passe réinitialisé" in draft.fields.close_notes
    assert "S900152" in draft.fields.short_description
    assert "S900152" in draft.fields.description

    assert draft.url_truncated_long_fields is False
    assert draft.url_length <= MAX_POLARIS_URL_LENGTH
    assert draft.polaris_url.startswith(
        "https://itsm.resortops.local/incident.do?sys_id=-1&sysparm_query="
    )
    assert "/params/target/" not in draft.polaris_url


def test_mapping_cleanup_ignores_parasitic_categories_and_switch_cis(tmp_path: Path) -> None:
    """Verify parasitic categories are stripped and ^sw-... switch CIs are never auto-selected."""
    store = _make_store(tmp_path)
    summary = store.get_summary()

    assert "vz ebonding" not in summary.subcategories_by_category
    assert "service-now it" not in summary.subcategories_by_category
    assert "sfdc case" not in summary.subcategories_by_category
    assert "sw-site-900001" not in summary.cmdb_cis

    assert store.resolve_subcategory_value("repair", "authentication") == "authenication"
    assert store.resolve_subcategory_value("security", "authentication") == "authenication"

    merged = store.merge_import(
        MappingMergeRequest(
            assignment_groups={"csc-site-fo": "", "ops-network": "88888888888888888888888888888888"},
            subcategories_by_category={
                "SFDC Case": [SubcategoryChoice(value="Performance", label="Performance")],
            },
        )
    )
    assert merged.assignment_groups["csc-site-fo"] == "11111111111111111111111111111111"
    assert merged.assignment_groups["ops-network"] == "88888888888888888888888888888888"
    assert "sfdc case" not in merged.subcategories_by_category

    patched = store.upsert_entry(
        MappingEntryUpdateRequest(
            section="locations",
            name="P_TEST01",
            sys_id="12121212121212121212121212121212",
        )
    )
    assert patched.locations["P_TEST01"] == "12121212121212121212121212121212"


def test_additional_scenarios_monetique_phishing_sjs_and_purview_in_french(tmp_path: Path) -> None:
    """Verify remaining local matrix rows stay 100% French: Monétique, Phishing, SJS.lnk, Purview."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    mon = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "Tél +33 1 00 00 00 00\nID 80000101\nNOTE PAS CLOTURE APRES PAYEMENT\n"
                "LBR 90520\nNUM TRANSACTION 99004579\nMONTANT 155\nPAYEMENT ACCEPTE\nRESOLU"
            )
        )
    )
    assert mon.detected_mode == "CLOSURE_N1"
    assert mon.ticket_language == "fr"
    assert mon.fields.assignment_group == "csc-site-fo"
    assert mon.fields.cmdb_ci == "000000-POS"
    assert mon.fields.category == "check"
    assert mon.fields.subcategory == "functionality"
    assert "Note ouverte après paiement" in mon.fields.short_description
    assert "99004579" in mon.fields.short_description
    assert "90520" in mon.fields.close_notes
    assert "Performances rétablies" not in mon.fields.description

    phish = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "ID 80000102 DEVICE ID 900663 verifier si pop up dotnet.microsoft.com "
                "est fishing ou authentique. Pas de phishing, authentique."
            )
        )
    )
    assert phish.detected_mode == "CLOSURE_N1"
    assert phish.ticket_language == "fr"
    assert phish.fields.close_code == "Working as Designed"
    assert "Vérification pop-up légitime" in phish.fields.short_description
    assert "Aucun indice de phishing" in phish.fields.close_notes

    sjs = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "GRAND HOTEL GARITE DE SECURITE\n"
                "PROBLEME DE SHORTCUT DRIVE SJS.INK UNAVAILABLE LOCATION\n"
                "ID 80000104\nRESET ECHEUE\nDEVICE ID 900285\nnum tel 42799"
            )
        )
    )
    assert sjs.detected_mode == "ESCALATION_N2"
    assert sjs.ticket_language == "fr"
    assert sjs.fields.assignment_group == "euc-field-ops"
    assert sjs.fields.category == "errormessage"
    assert sjs.fields.subcategory == "network_connectivity"
    assert sjs.fields.u_machine_name == "900285"
    assert sjs.fields.u_alternatecontactinfo == "42799"
    assert sjs.resolved_sys_ids["location"] == "ffffffffffffffffffffffffffffffff"
    assert "Applications indisponibles" in sjs.fields.short_description

    purview = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "PROBLEME AVEC OUTLOOK ID 80000105 : envoie les mails en messages protégés "
                "Microsoft Purview, Options > Chiffrer = Aucun jeu d'autorisations."
            )
        )
    )
    assert purview.detected_mode == "ESCALATION_N2"
    assert purview.ticket_language == "fr"
    assert purview.fields.assignment_group == "csc-site-bo"
    assert purview.fields.cmdb_ci == "Outlook 365 Automation"
    assert "E-mails sortants chiffrés automatiquement" in purview.fields.short_description


def test_servicenow_api_routes_end_to_end(tmp_path: Path) -> None:
    """Verify FastAPI ServiceNow endpoints end-to-end with isolated tmp_path config."""
    example = tmp_path / "example.json"
    local = tmp_path / "local.json"
    example.write_text(
        json.dumps(
            {
                "instance_url": "https://itsm.resortops.local",
                "assignment_groups": {
                    "csc-site-fo": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    "euc-field-ops": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                },
                "cmdb_cis": {
                    "000000-BUREAUTIQUE": "cccccccccccccccccccccccccccccccc",
                    "000000-POS": "dddddddddddddddddddddddddddddddd",
                },
                "locations": {},
                "subcategories_by_category": {
                    "performance": [{"value": "degraded", "label": "Degraded"}],
                    "repair": [{"value": "hardware", "label": "Hardware"}],
                },
            }
        ),
        encoding="utf-8",
    )

    repo_root = Path(__file__).resolve().parents[2]
    settings = Settings(
        knowledge_base_dir=repo_root / "knowledge_base",
        chroma_persist_dir=tmp_path / "chroma",
        servicenow_mapping_path=local,
        servicenow_example_path=example,
    )
    app = create_app(settings=settings)

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                r_map = await client.get("/api/v1/servicenow/mapping")
                assert r_map.status_code == 200
                assert r_map.json()["counts"]["assignment_groups"] == 2

                r_draft = await client.post(
                    "/api/v1/servicenow/draft",
                    json={
                        "raw_notes": (
                            "Poste WKST-PARK-042 très lent au 4-55-12. Nettoyage disque cleanmgr "
                            "et DISM effectués, redémarrage, confirmé avec l'utilisateur. Résolu N1."
                        ),
                        "mode": "AUTO",
                    },
                )
                assert r_draft.status_code == 200
                body = r_draft.json()
                assert body["detected_mode"] == "CLOSURE_N1"
                assert body["ticket_language"] == "fr"
                assert body["fields"]["assignment_group"] == "csc-site-fo"
                assert body["fields"]["cmdb_ci"] == "000000-BUREAUTIQUE"
                assert body["fields"]["subcategory"] == "degraded"
                assert "PC lent - Nettoyage disque effectué" in body["fields"]["short_description"]
                assert body["parsed_fields"]["device_id"] == "WKST-PARK-042"
                assert body["url_truncated_long_fields"] is False
                assert body["polaris_url"].startswith(
                    "https://itsm.resortops.local/incident.do?sys_id=-1&sysparm_query="
                )
                assert "/params/target/" not in body["polaris_url"]
                assert "%26sysparm_query%3D" in body["nav_to_url"]
                assert body["gform_script"] == ""

    asyncio.run(_run())
