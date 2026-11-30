"""Business lexicon resolver: detects & decodes field ITSM acronyms prior to RAG search."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.domain.models import DetectedAcronym

# Short acronyms that must match exact uppercase/slash form to avoid French stopword collisions
_CASE_SENSITIVE_SHORT_KEYS: frozenset[str] = frozenset(
    {"CI", "OT", "IG", "IM", "F/O", "R/C", "AD", "TPE", "POS", "TPV", "LBR", "TFD", "NOD", "MSR", "CNC", "DPA", "PMS", "CUA", "SDC", "SCO", "VMB", "VIP"}
)


class LexiconResolver:
    """Loads anonymized ITSM lexicon entries and translates field acronyms before vector search."""

    def __init__(self, lexicon_path: Path) -> None:
        self._entries: dict[str, dict[str, str]] = {}
        self._compiled_patterns: list[tuple[str, re.Pattern[str]]] = []
        self._load(lexicon_path)

    def _load(self, lexicon_path: Path) -> None:
        if not lexicon_path.exists():
            return
        raw = json.loads(lexicon_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return

        self._entries = raw
        for key in sorted(raw.keys(), key=len, reverse=True):
            escaped = re.escape(key)
            # Use non-word lookarounds so keys like "F/O" and "BIG-IP" match reliably
            flags = 0 if key in _CASE_SENSITIVE_SHORT_KEYS else re.IGNORECASE
            pattern = re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", flags)
            self._compiled_patterns.append((key, pattern))

    @property
    def term_count(self) -> int:
        return len(self._entries)

    def detect_acronyms(self, text: str) -> list[DetectedAcronym]:
        """Extract all known field acronyms present in the sanitized ticket text."""
        detected: list[DetectedAcronym] = []
        seen: set[str] = set()
        for key, pattern in self._compiled_patterns:
            if key in seen:
                continue
            if pattern.search(text):
                entry = self._entries[key]
                detected.append(
                    DetectedAcronym(
                        acronym=key,
                        term=entry.get("term", key),
                        definition=entry.get("definition", ""),
                    )
                )
                seen.add(key)
        return detected

    def enrich_query_with_lexicon(self, text: str, detected: list[DetectedAcronym]) -> str:
        """Append concise decoded acronym expansions to boost RAG recall without diluting primary symptoms."""
        if not detected:
            return text
        gloss = " | ".join(f"{item.acronym} {item.term}" for item in detected)
        return f"{text}\n\n[LEXICON_EXPANSION]\n{gloss}"
