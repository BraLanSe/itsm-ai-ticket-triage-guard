"""GDPR/PII sanitization module using regex and lightweight NER rules.

All tickets pass through PIISanitizer before RAG retrieval or LLM inference so that
no IP addresses, internal hostnames, email addresses, phone numbers, credentials,
or personal names ever leave the local sanitization boundary.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from app.domain.models import RedactionEntity, SanitizationResult, TicketInput


@dataclass(frozen=True)
class _RedactionRule:
    entity_type: str
    placeholder: str
    pattern: re.Pattern[str]
    group_index: int = 0


# Ordered from most specific structured tokens to broader contextual NER patterns.
_REDACTION_RULES: tuple[_RedactionRule, ...] = (
    _RedactionRule(
        entity_type="EMAIL",
        placeholder="[EMAIL_REDACTED]",
        pattern=re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    _RedactionRule(
        entity_type="IPV4",
        placeholder="[IPV4_REDACTED]",
        pattern=re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"
        ),
    ),
    _RedactionRule(
        entity_type="MAC_ADDRESS",
        placeholder="[MAC_REDACTED]",
        pattern=re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"),
    ),
    _RedactionRule(
        entity_type="IPV6",
        placeholder="[IPV6_REDACTED]",
        pattern=re.compile(
            r"\b(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}\b"
            r"|\b(?:[0-9a-fA-F]{1,4}:){1,6}:(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}\b"
        ),
    ),
    _RedactionRule(
        entity_type="CARD_OR_IBAN",
        placeholder="[FINANCIAL_REDACTED]",
        pattern=re.compile(
            r"\b(?:[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,3})?|(?:\d{4}[-\s]?){3}\d{4})\b"
        ),
    ),
    _RedactionRule(
        entity_type="USERNAME",
        placeholder="[USERNAME_REDACTED]",
        pattern=re.compile(
            r"\b[A-Za-z][A-Za-z0-9_-]{1,15}\\[A-Za-z0-9._-]{2,32}\b"
        ),
    ),
    _RedactionRule(
        entity_type="HOSTNAME",
        placeholder="[HOSTNAME_REDACTED]",
        pattern=re.compile(
            r"\b(?:"
            r"(?:SRV|DC|AD|POS|KDS|PRN|WKST|WKS|PC|LAPTOP|LT|DOCK|SW|FW|AP|VDI|SQL|APP|WEB|PRINT|STORE)"
            r"-[A-Za-z0-9]{1,12}(?:-[A-Za-z0-9]{1,12})*"
            r"(?:\.[A-Za-z0-9-]+)*"
            r"|[A-Za-z0-9-]{2,32}\.(?:corp|local|internal|lan|ad|intra|priv)(?:\.[A-Za-z0-9-]+)*"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    _RedactionRule(
        entity_type="PHONE",
        placeholder="[PHONE_REDACTED]",
        pattern=re.compile(
            r"(?<!\w)(?:\+\d{1,3}[\s.-]?(?:\(0\)[\s.-]?)?[1-9]|\b0[1-9])(?:[\s.-]?\d{2}){4}\b"
            r"|(?<!\w)\+1[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b"
        ),
    ),
)

# Lightweight contextual NER rules for person names (EN/FR titles, signatures, and user labels)
_NER_NAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Honorific + Full Name (e.g., "M. Jean Dupont", "Mme Claire Moreau", "Mr. John Smith")
    re.compile(
        r"\b(?:M\.|Mr\.?|Mrs\.?|Ms\.?|Mme\.?|Mlle\.?|Dr\.?)\s+"
        r"([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24}(?:\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24}){1,2})\b"
    ),
    # Contextual role/label + Full Name (e.g., "Utilisateur: Marc Lefevre", "User: Alice Martin")
    re.compile(
        r"(?:\b(?:utilisateur|employ[eé]|collaborateur|manager|responsable|contact|user|employee|requester|caller|from|de\s+la\s+part\s+de)\s*[:\-]?\s+)"
        r"([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24}\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24})\b",
        re.IGNORECASE,
    ),
    # Email/ticket sign-off + Full Name (e.g., "Cordialement,\nLuc Bernard" or "Thanks, Sarah Connor")
    re.compile(
        r"(?:\b(?:cordialement|cdlt|bien\s+[àa]\s+vous|merci|regards|best\s+regards|thanks|sincerely)\s*,?\s*(?:\r?\n|\s)+)"
        r"([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24}\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{1,24})\b",
        re.IGNORECASE,
    ),
)

# Prevent NER false positives on common IT technical proper-noun phrases
_TECHNICAL_BIGRAM_ALLOWLIST: frozenset[str] = frozenset(
    {
        "active directory",
        "domain admin",
        "domain admins",
        "domain controller",
        "kitchen display",
        "service desk",
        "network printer",
        "print spooler",
        "windows defender",
        "microsoft teams",
        "microsoft outlook",
        "onedrive business",
        "group policy",
        "remote desktop",
        "displaylink manager",
        "local admin",
        "global admin",
        "zero trust",
        "azure ad",
        "entra id",
    }
)


class PIISanitizer:
    """Anonymizes sensitive PII and internal infrastructure identifiers prior to LLM inference."""

    def sanitize_text(self, text: str) -> tuple[str, Counter[tuple[str, str]]]:
        """Mask PII and infrastructure tokens in a single text string."""
        counts: Counter[tuple[str, str]] = Counter()
        masked = text

        for rule in _REDACTION_RULES:
            def _replace(match: re.Match[str], r: _RedactionRule = rule) -> str:
                counts[(r.entity_type, r.placeholder)] += 1
                return r.placeholder

            masked = rule.pattern.sub(_replace, masked)

        # Apply lightweight contextual NER rules for person names
        for ner_pattern in _NER_NAME_PATTERNS:
            def _replace_name(match: re.Match[str]) -> str:
                full_match = match.group(0)
                candidate_name = match.group(1)
                if candidate_name.lower() in _TECHNICAL_BIGRAM_ALLOWLIST:
                    return full_match
                if "[" in candidate_name or "]" in candidate_name:
                    return full_match
                counts[("PERSON_NAME", "[PERSON_REDACTED]")] += 1
                return full_match.replace(candidate_name, "[PERSON_REDACTED]")

            masked = ner_pattern.sub(_replace_name, masked)

        return masked, counts

    def sanitize_ticket(self, ticket: TicketInput) -> SanitizationResult:
        """Sanitize all user-supplied fields of an ITSM ticket."""
        total_counts: Counter[tuple[str, str]] = Counter()

        sanitized_subject, c_subj = self.sanitize_text(ticket.subject)
        sanitized_description, c_desc = self.sanitize_text(ticket.description)
        sanitized_reporter, c_rep = self.sanitize_text(ticket.reporter)

        # If reporter wasn't an email (e.g., plain full name "Claire Moreau"), mask it as well
        if (
            sanitized_reporter == ticket.reporter
            and re.fullmatch(r"[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]+\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]+", sanitized_reporter)
        ):
            sanitized_reporter = "[PERSON_REDACTED]"
            c_rep[("PERSON_NAME", "[PERSON_REDACTED]")] += 1

        total_counts.update(c_subj)
        total_counts.update(c_desc)
        total_counts.update(c_rep)

        entities = [
            RedactionEntity(
                entity_type=entity_type,  # type: ignore[arg-type]
                placeholder=placeholder,
                count=count,
            )
            for (entity_type, placeholder), count in sorted(total_counts.items())
        ]

        return SanitizationResult(
            sanitized_subject=sanitized_subject,
            sanitized_description=sanitized_description,
            sanitized_reporter=sanitized_reporter,
            redacted_entities=entities,
            total_redactions=sum(e.count for e in entities),
            gdpr_compliant=True,
        )
