"""Automated NDA / GDPR confidentiality audit ensuring zero real data leaks in the repo."""

from __future__ import annotations

import re
from pathlib import Path

_SCAN_EXTENSIONS: frozenset[str] = frozenset({".md", ".json", ".py", ".ts", ".tsx", ".ps1", ".yml"})

# Verify zero non-synthetic corporate emails, external corporate portals, or real phone numbers exist
_DISALLOWED_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@(?!resortops\.local\b|corp\.example\b|northstar\.example\b|"
    r"northstar-retail\.example\b|example\.com\b|gmail\.com\b|evil\.example\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)
_DISALLOWED_URL_RE = re.compile(
    r"https?://(?!(?:itsm|portal)\.resortops\.local\b|localhost\b|127\.0\.0\.1\b|testserver\b|"
    r"github\.com\b|img\.shields\.io\b|evil\.example\b|schemas\.openxmlformats\.org\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    re.IGNORECASE,
)
_REAL_PHONE_RE = re.compile(
    r"(?<!\w)(?:0[1-9](?:[\s.-]\d{2}){4}|\+33\s?[1-9](?:[\s.-]\d{2}){4})(?!\w)"
)
_ALLOWED_SYNTHETIC_PHONES: frozenset[str] = frozenset(
    {
        "+33 1 00 00 00 00",
        "+33 6 12 34 56 78",
        "+33 6 44 55 66 77",
        "+33 6 11 22 33 44",
        "+33 6 98 76 54 32",
    }
)


def test_knowledge_base_and_source_contain_zero_real_pii_or_client_urls() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    targets = [
        repo_root / "knowledge_base",
        repo_root / "backend" / "app",
        repo_root / "frontend" / "src",
        repo_root / "scripts",
    ]

    violations: list[str] = []
    for folder in targets:
        if not folder.exists():
            continue
        for file_path in sorted(folder.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in _SCAN_EXTENSIONS:
                continue
            text = file_path.read_text(encoding="utf-8")
            rel = file_path.relative_to(repo_root)

            for match in _DISALLOWED_EMAIL_RE.finditer(text):
                violations.append(f"{rel}: non-synthetic email '{match.group(0)}'")
            for match in _DISALLOWED_URL_RE.finditer(text):
                violations.append(f"{rel}: non-synthetic URL '{match.group(0)}'")
            for match in _REAL_PHONE_RE.finditer(text):
                if match.group(0) not in _ALLOWED_SYNTHETIC_PHONES:
                    violations.append(f"{rel}: non-synthetic phone '{match.group(0)}'")

    assert violations == [], "NDA/GDPR confidentiality audit failed:\n" + "\n".join(violations)


def test_no_raw_xlsx_workbooks_in_repository_root() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    xlsx_files = [
        str(p.relative_to(repo_root))
        for p in repo_root.rglob("*.xlsx")
        if ".venv" not in p.parts and "node_modules" not in p.parts
    ]
    assert xlsx_files == [], f"Raw Excel workbook must never be stored/committed in repo: {xlsx_files}"
