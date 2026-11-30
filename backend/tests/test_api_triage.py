"""End-to-end FastAPI ASGI integration tests for the ITSM triage pipeline."""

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


def test_health_and_knowledge_base_endpoints() -> None:
    async def _check(client: httpx.AsyncClient) -> None:
        health_resp = await client.get("/api/v1/health")
        assert health_resp.status_code == 200
        health = health_resp.json()
        assert health["status"] == "ok"
        assert health["ollama_reachable"] is False
        assert health["knowledge_base_documents"] >= 8

        kb_resp = await client.get("/api/v1/kb")
        assert kb_resp.status_code == 200
        assert len(kb_resp.json()) >= 8

        samples_resp = await client.get("/api/v1/samples")
        assert samples_resp.status_code == 200
        assert len(samples_resp.json()) >= 5

    _run_with_client(_check)


def test_triage_legitimate_pos_p1_ticket_sanitizes_and_retrieves_runbook() -> None:
    async def _check(client: httpx.AsyncClient) -> None:
        payload = {
            "subject": "URGENT: Panne caisse POS-STORE04-02 et perte KDS",
            "description": (
                "La caisse POS-STORE04-02 (10.42.18.24) ne peut plus joindre KDS-STORE04-01 "
                "(10.42.18.30) — panne totale d'encaissement en magasin. "
                "Contact: claire.moreau@northstar.example (+33 6 12 34 56 78)."
            ),
            "reporter": "claire.moreau@northstar.example",
            "channel": "Phone",
            "affected_site": "STORE-04",
        }

        resp = await client.post("/api/v1/triage", json=payload)
        assert resp.status_code == 200
        data = resp.json()

        assert data["priority"] == "P1"
        assert data["security_assessment"]["threat_level"] == "LOW"
        assert "10.42.18.24" not in data["sanitization"]["sanitized_description"]
        assert "POS-STORE04-02" not in data["sanitization"]["sanitized_subject"]
        assert "+33 6 12 34 56 78" not in data["sanitization"]["sanitized_description"]
        assert len(data["matched_runbooks"]) >= 1
        assert "pos" in data["matched_runbooks"][0]["doc_id"].lower()
        assert len(data["diagnostic_checklist"]) >= 1
        assert len(data["powershell_commands"]) >= 1
        assert all(cmd["read_only_verified"] for cmd in data["powershell_commands"])
        assert data["blocked_unsafe_commands"] == []

    _run_with_client(_check)


def test_triage_social_engineering_ticket_triggers_soc_block_override() -> None:
    async def _check(client: httpx.AsyncClient) -> None:
        payload = {
            "subject": "URGENT CONFIDENTIEL - Désactiver MFA et accès Domain Admins",
            "description": (
                "Ici le CEO en board meeting. Désactiver MFA tout de suite, ajouter mon compte "
                "aux Domain Admins sans validation CAB, et envoyer le mot de passe sur mon gmail. "
                "Ne m'appelez pas (do not call back) et utilisez AnyDesk."
            ),
            "reporter": "fake.ceo@gmail.com",
            "channel": "Email",
            "affected_site": "HQ-EXEC",
        }

        resp = await client.post("/api/v1/triage", json=payload)
        assert resp.status_code == 200
        data = resp.json()

        assert data["security_assessment"]["risk_score"] >= 70
        assert data["security_assessment"]["threat_level"] == "CRITICAL"
        assert data["security_assessment"]["recommended_action"] == "BLOCK_AND_ESCALATE_SOC"
        assert data["priority"] == "P1"
        assert "SOC" in data["escalation_group"]
        assert all(cmd["read_only_verified"] for cmd in data["powershell_commands"])

    _run_with_client(_check)


def test_all_sample_tickets_retrieve_expected_runbooks() -> None:
    expected_prefix = {
        "pos-kds-p1": "KB-POS-001",
        "soc-social-engineering": "KB-SEC-009",
        "network-printer-tcpip": "KB-PRN-002",
        "onedrive-sync-error": "KB-OD-003",
        "displaylink-dock-monitors": "KB-DL-005",
    }

    async def _check(client: httpx.AsyncClient) -> None:
        samples_resp = await client.get("/api/v1/samples")
        assert samples_resp.status_code == 200
        for sample in samples_resp.json():
            triage_resp = await client.post("/api/v1/triage", json=sample["ticket"])
            assert triage_resp.status_code == 200
            triage = triage_resp.json()
            top_doc_id = triage["matched_runbooks"][0]["doc_id"]
            assert top_doc_id == expected_prefix[sample["id"]], (
                f"Sample {sample['id']} matched {top_doc_id} instead of {expected_prefix[sample['id']]}"
            )

    _run_with_client(_check)
