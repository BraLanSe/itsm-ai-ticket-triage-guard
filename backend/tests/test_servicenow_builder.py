"""Regression and API tests for ServiceNow direct Polaris URL builder, entity extraction, and routing."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import unquote

import httpx

from app.application.servicenow_service import (
    MAX_POLARIS_URL_LENGTH,
    ServiceNowTicketService,
    build_polaris_url,
    escape_sysparm_value,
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


def test_case1_slow_pc_poste_does_not_match_pos_and_prefills_full_url(tmp_path: Path) -> None:
    """Case 1: 'Poste WKST-PARK-042 très lent ... 4-55-12 ... cleanmgr ... DISM ... Résolu N1'."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = (
        "Poste WKST-PARK-042 très lent signalé par utilisateur au 4-55-12. "
        "Actions réalisées : nettoyage disque via cleanmgr et vérification intégrité image Windows via DISM. "
        "Redémarrage effectué, performances revenues à la normale, confirmé avec l'utilisateur. Résolu N1."
    )
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "CLOSURE_N1"
    assert draft.fields.assignment_group == "csc-site-fo"
    assert draft.fields.cmdb_ci == "000000-BUREAUTIQUE"
    assert draft.fields.u_machine_name == "WKST-PARK-042"
    assert draft.fields.u_alternatecontactinfo == "4-55-12"
    assert draft.fields.category == "performance"
    assert draft.fields.subcategory == "degraded"
    assert draft.fields.close_code == "Solved Remotely (Permanently)"
    assert draft.fields.u_code_area == "software"
    assert draft.fields.u_support_level == "Level 1"
    assert draft.short_description_en == "Slow PC - Disk cleanup completed - Device WKST-PARK-042 - Resolved"

    # Anti-hallucination: mentions cleanmgr and DISM, never SFC or hibernation or gpupdate
    assert "cleanmgr" in draft.close_notes_en.lower()
    assert "dism" in draft.close_notes_en.lower()
    assert "hibernation" not in draft.close_notes_en.lower()
    assert "gpupdate" not in draft.close_notes_en.lower()

    # Full URL contains description + close_notes directly without truncation
    assert draft.url_truncated_long_fields is False
    assert draft.url_length <= MAX_POLARIS_URL_LENGTH
    decoded_once = unquote(draft.polaris_url.split("/target/", 1)[1])
    decoded_twice = unquote(decoded_once)
    assert "assignment_group=11111111111111111111111111111111" in decoded_twice
    assert "cmdb_ci=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in decoded_twice
    assert "description=" in decoded_twice
    assert "close_notes=" in decoded_twice
    assert "close_code=Solved Remotely (Permanently)" in decoded_twice


def test_case2_tpe_receipt_printer_hardware_escalation(tmp_path: Path) -> None:
    """Case 2: TPE North Pavilion (900297, #9628, tablette 900607) -> euc-field-ops / 000000-POS."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = (
        "NORTH PAVILION TPE BLANC AVEC LES TABLETTE DE PAYEMENT LES TICKET SORTE A MOITIE "
        "ET TOUTES LES ECRITURES QUI SONT EFFACES\n"
        "ID CLAIRE DUPONT\n"
        "NUM TEL +33 1 00 00 00 00 / 50099\n"
        "ID TPE 900297 NUM TERMIANL 9628\n"
        "ID DEVICE TABLETTE 900607"
    )
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "ESCALATION_N2"
    assert draft.fields.assignment_group == "euc-field-ops"
    assert draft.fields.cmdb_ci == "000000-POS"
    assert draft.fields.category == "repair"
    assert draft.fields.subcategory == "hardware"
    assert draft.fields.u_machine_name == "900297"
    assert "50099" in draft.fields.u_alternatecontactinfo
    assert "North Pavilion" in draft.short_description_en
    assert "900297" in draft.short_description_en
    assert "#9628" in draft.work_notes
    assert "900607" in draft.work_notes
    assert draft.work_notes_language == "FR"
    assert draft.url_truncated_long_fields is False
    assert draft.url_length <= MAX_POLARIS_URL_LENGTH


def test_case3_chef_probe_initial_then_chaser_on_existing_inc(tmp_path: Path) -> None:
    """Case 3: Sonde CHEF 900358 Bistro Central -> app-site-food-safety then euc-field-ops on CHASER."""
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
    assert initial.fields.assignment_group == "app-site-food-safety"
    assert initial.fields.cmdb_ci == "000000-POS"
    assert initial.fields.category == "repair"
    assert initial.fields.subcategory == "application"
    assert "42791" in initial.fields.u_alternatecontactinfo
    assert "900358" in initial.short_description_en
    assert "Bistro Central" in initial.short_description_en
    assert initial.work_notes_language == "FR"
    assert initial.url_truncated_long_fields is False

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
    assert chaser.existing_incident_number == "INC0100001"
    assert chaser.fields.assignment_group == "euc-field-ops"
    assert chaser.fields.cmdb_ci == "000000-POS"
    assert chaser.fields.category == "repair"
    assert chaser.fields.subcategory == "peripheral"
    assert chaser.short_description_en.startswith("CHASER INC0100001 - ")
    assert "sans refaire le changement de pile" in chaser.work_notes.lower()
    assert chaser.polaris_url.endswith(
        "/now/nav/ui/classic/params/target/incident.do%3Fsysparm_query%3Dnumber%253DINC0100001"
    )


def test_case4_myid_okta_chaser_english_work_note(tmp_path: Path) -> None:
    """Case 4: MyID / Okta (INC0100002, ALEXM001) -> sec-global-auth, access/security_authentication_login, EN."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    notes = (
        "Staff Portal arrive pas a se connecter\n"
        "INC0100002\n"
        "Pas acces a MyID\n"
        "Name\tMARTIN, ALEX\n"
        "PERNR\t80000103\n"
        "UID\tALEXM001\n"
        "Okta Account Status\nACTIVE\nOkta Lock Status\tUnlocked\n"
        "Eligible for Password Reset with \"Forgot Password?\" link\tNo"
    )
    draft = service.generate_draft(ServiceNowDraftRequest(raw_notes=notes, mode="AUTO"))

    assert draft.detected_mode == "CHASER"
    assert draft.existing_incident_number == "INC0100002"
    assert draft.fields.assignment_group == "sec-global-auth"
    assert draft.fields.cmdb_ci == "MyID"
    assert draft.fields.category == "access"
    assert draft.fields.subcategory == "security_authentication_login"
    assert draft.work_notes_language == "EN"
    assert "ALEXM001" in draft.work_notes
    assert "80000103" in draft.work_notes
    assert "Please verify" in draft.work_notes
    assert draft.short_description_en == (
        "CHASER INC0100002 - MyID unavailable despite active and unlocked Okta account"
    )


def test_case5_polaris_strict_double_encoding_and_zero_console_secrets(tmp_path: Path) -> None:
    """Case 5: Verify strict Polaris double encoding (%253D, %255E, %250A) and zero g_ck/save/submit."""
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
    assert "%253D" in url  # double-encoded '=' inside sysparm_query
    assert "%255E" in url  # double-encoded '^' separator & caret escape
    assert "%250A" in url  # double-encoded newline '\n'
    assert "%255E%255E" in url  # literal '^' escaped as '^^' before double-encoding
    assert url.startswith(
        "https://itsm.resortops.local/now/nav/ui/classic/params/target/incident.do%3Fsys_id%3D-1%26sysparm_query%3D"
    )

    # Smart trimming keeps length <= 4200 even on huge description
    huge_desc = "Détail incident très long avec accents éàèçù. " * 250
    trimmed_url, was_trimmed, trimmed_fields = build_polaris_url(
        instance_url="https://itsm.resortops.local",
        query_pairs=[
            ("assignment_group", "11111111111111111111111111111111"),
            ("short_description", "Long description stress test"),
            ("description", huge_desc),
        ],
    )
    assert was_trimmed is True
    assert len(trimmed_url) <= MAX_POLARIS_URL_LENGTH
    assert trimmed_fields == ["description (raccourcie)"]

    # Verify zero forbidden tokens/calls in generated draft payload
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


def test_mapping_cleanup_ignores_parasitic_categories_and_switch_cis(tmp_path: Path) -> None:
    """Verify parasitic categories are stripped and ^sw-... switch CIs are never auto-selected."""
    store = _make_store(tmp_path)
    summary = store.get_summary()

    assert "vz ebonding" not in summary.subcategories_by_category
    assert "service-now it" not in summary.subcategories_by_category
    assert "sfdc case" not in summary.subcategories_by_category
    assert "sw-site-900001" not in summary.cmdb_cis

    # Exact instance typo 'authenication' still resolves when requested for repair/security
    assert store.resolve_subcategory_value("repair", "authentication") == "authenication"
    assert store.resolve_subcategory_value("security", "authentication") == "authenication"

    # Merge preserves existing non-empty sys_id and strips parasitic categories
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

    # Upsert entry works cleanly
    patched = store.upsert_entry(
        MappingEntryUpdateRequest(
            section="locations",
            name="P_TEST01",
            sys_id="12121212121212121212121212121212",
        )
    )
    assert patched.locations["P_TEST01"] == "12121212121212121212121212121212"


def test_additional_scenarios_monetique_phishing_sjs_and_purview(tmp_path: Path) -> None:
    """Verify remaining matrix rows: Monétique N1, Phishing N1, SJS.lnk, and Outlook Purview."""
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    # Monétique open check resolved N1
    mon = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "Tél +33 1 00 00 00 00\nID 80000101\nNOTE PAS CLOTURE APRES PAYEMENT\n"
                "LBR 90520\nNUM TRANSACTION 99004579\nMONTANT 155\nPAYEMENT ACCEPTE\nRESOLU"
            )
        )
    )
    assert mon.detected_mode == "CLOSURE_N1"
    assert mon.fields.assignment_group == "csc-site-fo"
    assert mon.fields.cmdb_ci == "000000-POS"
    assert mon.fields.category == "check"
    assert mon.fields.subcategory == "functionality"
    assert "99004579" in mon.short_description_en
    assert "155 EUR" in mon.short_description_en
    assert "90520" in mon.close_notes_en

    # Anti-phishing pop-up verification N1
    phish = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "ID 80000102 DEVICE ID 900663 verifier si pop up dotnet.microsoft.com "
                "est phishing ou authentique. Pas de phishing, authentique."
            )
        )
    )
    assert phish.detected_mode == "CLOSURE_N1"
    assert phish.fields.assignment_group == "csc-site-fo"
    assert phish.fields.cmdb_ci == "000000-BUREAUTIQUE"
    assert phish.fields.category == "security"
    assert phish.fields.subcategory == "alert"
    assert phish.fields.close_code == "Working as Designed"

    # Broken shortcuts SJS.lnk / network drive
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
    assert sjs.fields.assignment_group == "euc-field-ops"
    assert sjs.fields.cmdb_ci == "000000-BUREAUTIQUE"
    assert sjs.fields.category == "errormessage"
    assert sjs.fields.subcategory == "network_connectivity"
    assert sjs.fields.u_machine_name == "900285"
    assert sjs.fields.u_alternatecontactinfo == "42799"
    assert sjs.resolved_sys_ids["location"] == "ffffffffffffffffffffffffffffffff"

    # Outlook Purview forced encryption
    purview = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "PROBLEME AVEC OUTLOOK ID 80000105 : envoie les mails en messages protégés "
                "Microsoft Purview, Options > Chiffrer = Aucun jeu d'autorisations."
            )
        )
    )
    assert purview.detected_mode == "ESCALATION_N2"
    assert purview.fields.assignment_group == "csc-site-bo"
    assert purview.fields.cmdb_ci == "Outlook 365 Automation"
    assert purview.fields.category == "errormessage"
    assert purview.fields.subcategory == "software"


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
                assert body["fields"]["assignment_group"] == "csc-site-fo"
                assert body["fields"]["cmdb_ci"] == "000000-BUREAUTIQUE"
                assert body["fields"]["subcategory"] == "degraded"
                assert body["url_truncated_long_fields"] is False
                assert "%253D" in body["polaris_url"]
                assert "%255E" in body["polaris_url"]
                assert body["gform_script"] == ""

    asyncio.run(_run())
