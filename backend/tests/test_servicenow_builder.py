"""Unit and API tests for ServiceNow Polaris URL builder, Shadow-DOM g_form script, and sys_id mapping."""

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
                    "euc-field-ops": "11111111111111111111111111111111",
                    "sec-global-auth": "22222222222222222222222222222222",
                    "app-food-safety": "",
                },
                "cmdb_cis": {
                    "000000-POS": "33333333333333333333333333333333",
                    "000000-BUREAUTIQUE": "44444444444444444444444444444444",
                    "MyID": "55555555555555555555555555555555",
                },
                "locations": {
                    "P_01402": "66666666666666666666666666666666",
                },
                "group_aliases": {
                    "field-team-alias": "euc-field-ops",
                },
                "subcategories_by_category": {
                    "access": [
                        {"value": "authenication", "label": "Authentication"},
                        {"value": "reset", "label": "Reset"},
                    ],
                    "hardware": [
                        {"value": "peripheral", "label": "Peripheral"},
                    ],
                    "performance": [
                        {"value": "performance", "label": "Performance"},
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    return ServiceNowMappingStore(local_path=local, example_path=example)


def test_escape_sysparm_value_encodes_reserved_chars_and_accents() -> None:
    raw = "Échec TPE^caisse=1 & taux=100% à l'entrée"
    escaped = escape_sysparm_value(raw)
    assert "^" not in escaped
    assert "=" not in escaped
    assert "&" not in escaped
    assert "%25" in escaped  # literal '%' double-protected before target encoding
    assert "%5E" in escaped
    assert "%3D" in escaped
    assert "%26" in escaped
    assert "É" not in escaped
    assert "à" not in escaped
    assert unquote(escaped) == raw


def test_polaris_url_format_and_over_1800_truncation_guard() -> None:
    short_url, truncated, excluded = build_polaris_url(
        instance_url="https://itsm.resortops.local",
        query_pairs=[
            ("assignment_group", "11111111111111111111111111111111"),
            ("short_description", "POS terminal issue ^ check=1 & 100%"),
            ("description", "Courte description avec accents éàèç."),
        ],
    )
    assert short_url.startswith(
        "https://itsm.resortops.local/now/nav/ui/classic/params/target/incident.do%3Fsys_id%3D-1%26sysparm_query%3D"
    )
    assert truncated is False
    assert excluded == []
    assert len(short_url) <= MAX_POLARIS_URL_LENGTH

    # Now exceed 1800 characters with long description + work_notes
    long_text = "Ligne détaillée avec accents éàèçù et caractères ^ = & %. " * 60
    compact_url, was_truncated, excluded_fields = build_polaris_url(
        instance_url="https://itsm.resortops.local",
        query_pairs=[
            ("assignment_group", "11111111111111111111111111111111"),
            ("cmdb_ci", "33333333333333333333333333333333"),
            ("short_description", "Long POS outage report"),
            ("description", long_text),
            ("work_notes", long_text),
        ],
    )
    assert was_truncated is True
    assert set(excluded_fields) == {"description", "work_notes"}
    assert len(compact_url) <= MAX_POLARIS_URL_LENGTH
    decoded_target = unquote(compact_url.split("/target/", 1)[1])
    assert "^description=" not in decoded_target
    assert "^work_notes=" not in decoded_target
    assert "^short_description=Long POS outage report" in decoded_target
    assert "assignment_group=11111111111111111111111111111111" in decoded_target


def test_mapping_sys_id_lookup_aliases_missing_warning_and_typo_subcategory(tmp_path: Path) -> None:
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    # Alias resolves to euc-field-ops and its sys_id
    name, sys_id = store.lookup_sys_id("assignment_groups", "field-team-alias")
    assert name == "euc-field-ops"
    assert sys_id == "11111111111111111111111111111111"

    # Instance typo "authenication" matches "authentication"
    assert store.resolve_subcategory_value("access", "authentication") == "authenication"

    # Missing sys_id on app-food-safety triggers structured UI warning
    draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Problème synchronisation application Food Safety CHEF sur tablette cuisine LBR 1402.",
            mode="ESCALATION_N2",
        )
    )
    assert draft.fields.assignment_group == "app-food-safety"
    assert any(w.field == "assignment_group" and w.name == "app-food-safety" for w in draft.missing_sys_ids)
    assert draft.resolved_sys_ids["cmdb_ci"] == "33333333333333333333333333333333"

    # Upsert sys_id fixes warning immediately and persists local file
    store.upsert_entry(
        MappingEntryUpdateRequest(
            section="assignment_groups",
            name="app-food-safety",
            sys_id="77777777777777777777777777777777",
        )
    )
    draft_after = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Problème synchronisation application Food Safety CHEF sur tablette cuisine LBR 1402.",
            mode="ESCALATION_N2",
        )
    )
    assert draft_after.resolved_sys_ids["assignment_group"] == "77777777777777777777777777777777"
    assert not any(w.field == "assignment_group" for w in draft_after.missing_sys_ids)


def test_merge_import_preserves_existing_valid_sys_ids(tmp_path: Path) -> None:
    store = _make_store(tmp_path)
    summary = store.merge_import(
        MappingMergeRequest(
            assignment_groups={
                "euc-field-ops": "",  # Must NOT wipe existing valid sys_id
                "ops-network": "88888888888888888888888888888888",
            },
            subcategories_by_category={
                "hardware": [SubcategoryChoice(value="printer", label="Printer")],
            },
        )
    )
    assert summary.assignment_groups["euc-field-ops"] == "11111111111111111111111111111111"
    assert summary.assignment_groups["ops-network"] == "88888888888888888888888888888888"
    assert len(summary.subcategories_by_category["hardware"]) == 2


def test_chaser_mode_and_gform_security_invariants(tmp_path: Path) -> None:
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes=(
                "Relance sur INC0987654 : l'utilisateur rappelle au 4-55-12 car le TPE POS-1402-01 "
                "est toujours bloqué. Redémarrage déjà effectué."
            ),
            mode="AUTO",
            include_guided_diagnostic=True,
        )
    )
    assert draft.detected_mode == "CHASER"
    assert draft.existing_incident_number == "INC0987654"
    assert draft.short_description_en.startswith("CHASER INC0987654 - ")
    decoded_target = unquote(draft.polaris_url.split("/target/", 1)[1])
    assert decoded_target == "incident.do?sysparm_query=number=INC0987654"

    # Security & Shadow-DOM checks on g_form script
    assert "iframe#gsft_main" in draft.gform_script
    assert "shadowRoot" in draft.gform_script
    assert "g_form.save" not in draft.gform_script
    assert "g_form.submit" not in draft.gform_script
    assert "g_ck" not in draft.gform_script
    assert "work_notes" in draft.gform_script
    # Guided diagnostic included
    assert len(draft.guided_diagnostic_steps) >= 4


def test_closure_n1_never_hallucinates_unmentioned_actions(tmp_path: Path) -> None:
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Poste WKST-PARK-042 lent. Nettoyage disque via cleanmgr effectué, résolu N1.",
            mode="CLOSURE_N1",
        )
    )
    assert draft.detected_mode == "CLOSURE_N1"
    assert draft.fields.u_support_level == "Level 1"
    assert draft.fields.close_code == "Solved Remotely (Permanently)"
    assert "cleanmgr" in draft.close_notes_en.lower()
    # Must NOT hallucinate DISM, SFC, or gpupdate since they were NOT in raw_notes
    assert "dism" not in draft.close_notes_en.lower()
    assert "gpupdate" not in draft.close_notes_en.lower()
    assert "sfc" not in draft.close_notes_en.lower()


def test_global_group_uses_english_work_notes(tmp_path: Path) -> None:
    store = _make_store(tmp_path)
    service = ServiceNowTicketService(store)

    draft = service.generate_draft(
        ServiceNowDraftRequest(
            raw_notes="Utilisateur bloqué sur MyID / Okta MFA après test en navigation privée.",
            mode="ESCALATION_N2",
        )
    )
    assert draft.fields.assignment_group == "sec-global-auth"
    assert draft.fields.category == "access"
    assert draft.fields.subcategory == "authenication"
    assert draft.work_notes_language == "EN"
    assert "Please investigate" in draft.work_notes


def test_servicenow_api_routes_end_to_end(tmp_path: Path) -> None:
    example = tmp_path / "example.json"
    local = tmp_path / "local.json"
    example.write_text(
        json.dumps(
            {
                "instance_url": "https://itsm.resortops.local",
                "assignment_groups": {"euc-field-ops": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
                "cmdb_cis": {"000000-POS": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},
                "locations": {},
                "subcategories_by_category": {"hardware": [{"value": "peripheral", "label": "Peripheral"}]},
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
                assert r_map.json()["counts"]["assignment_groups"] == 1

                r_script = await client.get("/api/v1/servicenow/extractor-script")
                assert r_script.status_code == 200
                assert "iframe#gsft_main" in r_script.json()["script"]

                r_merge = await client.post(
                    "/api/v1/servicenow/mapping/merge",
                    json={"locations": {"P_01402": "cccccccccccccccccccccccccccccccc"}},
                )
                assert r_merge.status_code == 200
                assert r_merge.json()["locations"]["P_01402"] == "cccccccccccccccccccccccccccccccc"

                r_patch = await client.patch(
                    "/api/v1/servicenow/mapping/entry",
                    json={
                        "section": "assignment_groups",
                        "name": "sec-global-auth",
                        "sys_id": "dddddddddddddddddddddddddddddddd",
                    },
                )
                assert r_patch.status_code == 200
                assert r_patch.json()["assignment_groups"]["sec-global-auth"] == "dddddddddddddddddddddddddddddddd"

                r_draft = await client.post(
                    "/api/v1/servicenow/draft",
                    json={
                        "raw_notes": "TPE HS sur caisse POS-1402-01 site P_01402 après redémarrage.",
                        "mode": "ESCALATION_N2",
                    },
                )
                assert r_draft.status_code == 200
                body = r_draft.json()
                assert body["resolved_sys_ids"]["assignment_group"] == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                assert body["resolved_sys_ids"]["cmdb_ci"] == "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
                assert body["resolved_sys_ids"]["location"] == "cccccccccccccccccccccccccccccccc"
                assert body["url_length"] <= MAX_POLARIS_URL_LENGTH
                assert "g_form.save" not in body["gform_script"]

    asyncio.run(_run())
