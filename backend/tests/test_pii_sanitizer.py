"""Unit tests for GDPR/PII sanitization (regex + lightweight NER rules)."""

from __future__ import annotations

from app.application.pii_sanitizer import PIISanitizer
from app.domain.models import TicketInput


def test_sanitizes_ips_hostnames_emails_and_usernames() -> None:
    sanitizer = PIISanitizer()
    ticket = TicketInput(
        subject="Outage on POS-STORE04-02 (10.42.18.24)",
        description=(
            "Terminal POS-STORE04-02 cannot reach SRV-AD-01.corp.local at 10.42.18.30 "
            "or IPv6 2001:db8:85a3::8a2e:370:7334. MAC AA:BB:CC:11:22:33. "
            "Account RETAIL\\c.moreau reported via claire.moreau@northstar.example "
            "and phone +33 6 12 34 56 78."
        ),
        reporter="claire.moreau@northstar.example",
        channel="Phone",
        affected_site="STORE-04",
    )

    result = sanitizer.sanitize_ticket(ticket)

    assert "10.42.18.24" not in result.sanitized_subject
    assert "POS-STORE04-02" not in result.sanitized_subject
    assert "SRV-AD-01.corp.local" not in result.sanitized_description
    assert "10.42.18.30" not in result.sanitized_description
    assert "2001:db8:85a3::8a2e:370:7334" not in result.sanitized_description
    assert "AA:BB:CC:11:22:33" not in result.sanitized_description
    assert "RETAIL\\c.moreau" not in result.sanitized_description
    assert "claire.moreau@northstar.example" not in result.sanitized_description
    assert "+33 6 12 34 56 78" not in result.sanitized_description
    assert result.sanitized_reporter == "[EMAIL_REDACTED]"
    assert result.gdpr_compliant is True
    assert result.total_redactions >= 9

    entity_types = {entity.entity_type for entity in result.redacted_entities}
    assert {"EMAIL", "IPV4", "IPV6", "MAC_ADDRESS", "HOSTNAME", "USERNAME", "PHONE"} <= entity_types


def test_lightweight_ner_masks_person_names_without_mangling_it_terms() -> None:
    sanitizer = PIISanitizer()
    ticket = TicketInput(
        subject="Active Directory lockout for M. Jean Dupont",
        description=(
            "Utilisateur: Marc Lefevre cannot sign in to Active Directory or Microsoft Outlook.\n"
            "Contact: Mme Claire Moreau.\n"
            "Cordialement,\nSophie Bernard"
        ),
        reporter="Claire Moreau",
        channel="Portal",
        affected_site="HQ-PARIS",
    )

    result = sanitizer.sanitize_ticket(ticket)

    assert "Jean Dupont" not in result.sanitized_subject
    assert "Marc Lefevre" not in result.sanitized_description
    assert "Claire Moreau" not in result.sanitized_description
    assert "Sophie Bernard" not in result.sanitized_description
    assert result.sanitized_reporter == "[PERSON_REDACTED]"

    # Technical proper nouns must remain intact so RAG search stays accurate
    assert "Active Directory" in result.sanitized_subject
    assert "Active Directory" in result.sanitized_description
    assert "Microsoft Outlook" in result.sanitized_description


def test_sanitizes_financial_identifiers() -> None:
    sanitizer = PIISanitizer()
    ticket = TicketInput(
        subject="POS payment terminal log",
        description="Test card 4532-1111-2222-3333 and IBAN FR7630006000011234567890189 appeared in receipt log.",
        reporter="ops@northstar.example",
    )

    result = sanitizer.sanitize_ticket(ticket)

    assert "4532-1111-2222-3333" not in result.sanitized_description
    assert "FR7630006000011234567890189" not in result.sanitized_description
    assert "[FINANCIAL_REDACTED]" in result.sanitized_description
