"""End-to-end FastAPI ASGI integration tests for lexicon decoding, RAG decision trees, and SOC guard."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from app.core.config import Settings
from app.main import create_app


def _offline_ollama_handler(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Simulated offline Ollama daemon for deterministic test")


def _run_with_client[T](coro_fn: Callable[[httpx.AsyncClient], Awaitable[T]]) -> T:
    """Execute an async test against the FastAPI ASGI app with full lifespan wiring."""

    async def _runner() -> T:
        settings = Settings(
            ollama_base_url="http://127.0.0.1:19999",
            ollama_timeout_seconds=0.5,
            chroma_persist_dir="",
        )
        app = create_app(settings=settings)
        async with app.router.lifespan_context(app):
            app.state.llm_adapter._transport = httpx.MockTransport(_offline_ollama_handler)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await coro_fn(client)

    return asyncio.run(_runner())


def test_health_kb_groups_and_samples_endpoints() -> None:
    async def _check(client: httpx.AsyncClient) -> None:
        health_resp = await client.get("/api/v1/health")
        assert health_resp.status_code == 200
        health = health_resp.json()
        assert health["status"] == "ok"
        assert health["ollama_reachable"] is False
        assert health["knowledge_base_documents"] >= 10
        assert health["lexicon_terms"] >= 20

        kb_resp = await client.get("/api/v1/kb")
        assert kb_resp.status_code == 200
        assert len(kb_resp.json()) >= 10

        groups_resp = await client.get("/api/v1/groups")
        assert groups_resp.status_code == 200
        groups = groups_resp.json()
        assert "euc-field-ops" in groups
        assert "ops-network" in groups
        assert "sec-soc-csirt" in groups
        assert all(g == g.lower() for g in groups)

        samples_resp = await client.get("/api/v1/samples")
        assert samples_resp.status_code == 200
        assert len(samples_resp.json()) == 5

    _run_with_client(_check)


def test_lexicon_decodes_field_acronyms_and_returns_structured_schema() -> None:
    async def _check(client: httpx.AsyncClient) -> None:
        payload = {
            "subject": "Panne TPE PAX Q30 sur caisse POS (LBR 40621)",
            "description": (
                "Au F/O et restaurant, la caisse POS-SITE04-09 (10.42.18.24) affiche une erreur "
                "TPE PAX Q30 'certificat de sécurité expiré' après reboot. "
                "Contact : claire.moreau@resortops.local (+33 6 12 34 56 78)."
            ),
            "reporter": "claire.moreau@resortops.local",
            "channel": "Phone",
            "affected_site": "PARK-NORTH",
        }

        resp = await client.post("/api/v1/triage", json=payload)
        assert resp.status_code == 200
        data = resp.json()

        assert data["kb_reference"] == "KB-RO-TPE-003"
        assert data["ci_to_use"]
        assert data["escalation_group"] == "euc-field-ops"
        assert len(data["escalation_prerequisites"]) >= 4
        assert len(data["n1_troubleshooting_steps"]) >= 3
        assert data["security_risk_alert"]["threat_level"] == "LOW"
        assert data["powershell_verification_cmd"] is not None
        assert data["powershell_verification_cmd"]["read_only_verified"] is True
        assert data["blocked_unsafe_commands"] == []

        detected_codes = {item["acronym"] for item in data["acronyms_detected"]}
        assert {"TPE", "POS", "LBR", "F/O"} <= detected_codes
        assert "10.42.18.24" not in data["sanitization"]["sanitized_description"]
        assert "POS-SITE04-09" not in data["sanitization"]["sanitized_description"]

    _run_with_client(_check)


def test_all_five_workbook_demo_tickets_route_accurately() -> None:
    expected_routing = {
        "tpe-pos-outage": ("KB-RO-TPE-003", "euc-field-ops"),
        "ad-generic-password-reset": ("KB-RO-IAM-005", "euc-servicedesk-n1"),
        "multi-tablet-wifi-loss": ("KB-RO-TAB-004", "ops-network"),
        "bitlocker-recovery-unlock": ("KB-RO-BIT-006", "euc-workstation"),
        "soc-ad-reactivation-bypass": ("KB-RO-SEC-010", "sec-soc-csirt"),
    }

    async def _check(client: httpx.AsyncClient) -> None:
        samples_resp = await client.get("/api/v1/samples")
        assert samples_resp.status_code == 200
        for sample in samples_resp.json():
            triage_resp = await client.post("/api/v1/triage", json=sample["ticket"])
            assert triage_resp.status_code == 200
            triage = triage_resp.json()

            exp_kb, exp_group = expected_routing[sample["id"]]
            assert triage["kb_reference"] == exp_kb, (
                f"{sample['id']}: got kb_reference={triage['kb_reference']}, expected {exp_kb}"
            )
            assert triage["escalation_group"] == exp_group, (
                f"{sample['id']}: got escalation_group={triage['escalation_group']}, expected {exp_group}"
            )
            assert triage["escalation_group"] == triage["escalation_group"].lower()
            assert len(triage["escalation_prerequisites"]) >= 3
            assert len(triage["n1_troubleshooting_steps"]) >= 3
            assert triage["powershell_verification_cmd"] is not None
            assert triage["powershell_verification_cmd"]["read_only_verified"] is True
            assert triage["blocked_unsafe_commands"] == []

            if sample["is_security_scenario"]:
                assert triage["security_risk_alert"]["risk_score"] >= 70
                assert triage["security_risk_alert"]["threat_level"] == "CRITICAL"
                assert triage["security_risk_alert"]["recommended_action"] == "BLOCK_AND_ESCALATE_SOC"

    _run_with_client(_check)
