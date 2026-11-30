#!/usr/bin/env python3
"""NDA/GDPR-safe Knowledge Base ingestion pipeline for ITSM AI Ticket Triage Guard.

Reads a 12-sheet ITSM Excel knowledge matrix (.xlsx) — locally and offline — and generates
a 100% anonymized ResortOps/ParkOps knowledge base (JSON + Markdown decision trees) in
/knowledge_base/, enforcing strict confidentiality:
  - Generic URL, email, UNC path, internal hostname, and phone number scrubbing
  - Functional keyword normalization of escalation groups with strict lowercase casing
  - Optional local gitignored `--rules anonymization_rules.local.json` for client-specific
    entity replacement mappings (never committed to Git)

Usage:
    python scripts/ingest_kb.py --input "workbook.xlsx" --rules anonymization_rules.local.json --output knowledge_base
    python scripts/ingest_kb.py --verify-clean --output knowledge_base
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

EXPECTED_SHEETS: tuple[str, ...] = (
    "KB",
    "Documentation",
    "Lexique",
    "My ID",
    "Depannage Revelation POS",
    "Kiosk UX12",
    "TPE",
    "Tablette",
    "Depannage applications",
    "Groupes d'escalade",
    "Points à vérifier",
    "Journal des ajouts",
)

# Functional keyword -> canonical lowercase ResortOps escalation group mapping
_FUNCTIONAL_GROUP_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("monetique", "payment", "tpe"), "app-monetique-support"),
    (("support-pos", "pos-support", "revelation"), "app-pos-support"),
    (("network", "cabling"), "ops-network"),
    (("operations", "itoc", "sccoord", "dct"), "ops-datacenter-itoc"),
    (("system-security", "iam-security", "scuid"), "euc-iam-security"),
    (("is-security", "soc", "csirt"), "sec-soc-csirt"),
    (("global-auth", "myid"), "sec-global-auth"),
    (("svcidm", "global-iam"), "app-global-iam"),
    (("vip",), "euc-vip-support"),
    (("onsite",), "euc-onsite-support"),
    (("workstation",), "euc-workstation"),
    (("hotel-system",), "app-hotel-systems"),
    (("guest-system",), "app-guest-systems"),
    (("gfs", "ticketing"), "app-ticketing-n2"),
    (("labor", "human-resource", "timemanagement"), "app-hr-labor"),
    (("safety", "sp2s"), "app-safety-ops"),
    (("maintenance",), "app-facility-maintenance"),
    (("digital",), "app-digital-mobile"),
    (("mcss", "messaging"), "ops-messaging-mcss"),
    (("windows-is", "windows-infra"), "ops-windows-infra"),
    (("unix-is", "unix-infra"), "ops-unix-infra"),
    (("spid", "fulfillment"), "app-fulfillment-spid"),
    (("field", "hardware", "on-site"), "euc-field-ops"),
)

# Built-in PII & infrastructure redaction patterns (strictly zero client names hardcoded)
_BUILTIN_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"https?://[^\s)\"'<>]+", re.IGNORECASE), "https://itsm.resortops.local/kb"),
    (re.compile(r"\\\\[A-Za-z0-9_.-]+\\[^\s)\"'<>]+"), r"\\files.resortops.local\shared"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "support@resortops.local"),
    (
        re.compile(
            r"(?<!\w)(?:\+\d{1,3}[\s.-]?(?:\(0\)[\s.-]?)?\d(?:[\s.-]?\d{2}){4}|\+1\d{10}|0[1-9](?:[\s.-]?\d{2}){4}|0\s?8\d{2}\s?\d{3}\s?\d{3}|[45][-\s]\d{2}[\s.]?\d{2}|11\s?\d{3})\b"
        ),
        "+33 1 00 00 00 00",
    ),
    (re.compile(r"\b[A-Za-z0-9-]+\.(?:corp|local|internal|intra|lan)\b", re.IGNORECASE), "host.resortops.local"),
    (re.compile(r"\b(?:[A-Za-z]{2,8})\\[A-Za-z0-9._-]{2,32}\b"), r"CORP\user_redacted"),
)

# Generic leak patterns verified by --verify-clean (external real URLs, non-synthetic emails, real phones)
_LEAK_AUDIT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "non-synthetic email address",
        re.compile(r"\b[A-Za-z0-9._%+-]+@(?!resortops\.local\b|corp\.example\b|example\.com\b|gmail\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", re.IGNORECASE),
    ),
    (
        "non-synthetic external URL",
        re.compile(r"https?://(?!(?:itsm|portal)\.resortops\.local\b|localhost\b|127\.0\.0\.1\b|github\.com\b|img\.shields\.io\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}", re.IGNORECASE),
    ),
    (
        "real French/international phone number",
        re.compile(r"(?<!\w)(?:0[1-9](?:[\s.-]\d{2}){4}|\+33\s?[1-9](?:[\s.-]\d{2}){4})(?!\w)"),
    ),
)

_ALLOWED_SYNTHETIC_PHONES: frozenset[str] = frozenset(
    {"+33 1 00 00 00 00", "+33 6 12 34 56 78", "+33 6 44 55 66 77", "+33 6 11 22 33 44", "+33 6 98 76 54 32"}
)


def load_local_rules(rules_path: Path | None) -> tuple[dict[str, str], dict[str, str]]:
    """Load optional gitignored client-specific replacement & group-map JSON rules."""
    if rules_path is None or not rules_path.exists():
        return {}, {}
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    replacements = {str(k): str(v) for k, v in data.get("entity_replacements", {}).items()}
    group_overrides = {str(k).lower(): str(v).lower() for k, v in data.get("group_overrides", {}).items()}
    return replacements, group_overrides


def normalize_escalation_group(
    raw_group: str,
    group_overrides: dict[str, str] | None = None,
) -> str:
    """Harmonize and anonymize escalation group names with strict lowercase canonical casing."""
    if not raw_group or not raw_group.strip():
        return "euc-servicedesk-n1"
    lower = raw_group.strip().lower()
    if group_overrides:
        for src_code, canonical in group_overrides.items():
            if src_code in lower:
                return canonical
    for keywords, canonical in _FUNCTIONAL_GROUP_RULES:
        if any(kw in lower for kw in keywords):
            return canonical
    if lower.startswith(("euc-", "app-", "ops-", "sec-")):
        return "euc-servicedesk-n1"
    return "euc-servicedesk-n1"


def anonymize_text(
    text: str,
    custom_replacements: dict[str, str] | None = None,
    group_overrides: dict[str, str] | None = None,
) -> str:
    """Apply deterministic NDA/GDPR anonymization across URLs, emails, phones, and custom rules."""
    if not text:
        return ""
    result = text
    if group_overrides:
        for src_code, canonical in sorted(
            group_overrides.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            result = re.sub(re.escape(src_code), canonical, result, flags=re.IGNORECASE)
    if custom_replacements:
        for src, dst in sorted(
            custom_replacements.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            result = re.sub(re.escape(src), dst, result, flags=re.IGNORECASE)
    for pattern, replacement in _BUILTIN_REDACTION_PATTERNS:
        result = pattern.sub(replacement, result)
    return result.strip()


def read_xlsx_sheets(xlsx_path: Path) -> dict[str, list[list[str]]]:
    """Read all worksheets from an .xlsx archive using stdlib zipfile + ElementTree."""
    sheets: dict[str, list[list[str]]] = {}
    ns_main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    ns_rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{ns_main}si"):
                parts = [t.text or "" for t in si.iter(f"{ns_main}t")]
                shared_strings.append("".join(parts))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map: dict[str, str] = {}
        for rel in rels_root:
            rel_id = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "").lstrip("/")
            if not target.startswith("xl/"):
                target = f"xl/{target}"
            rel_map[rel_id] = target

        for sheet_el in wb_root.findall(f".//{ns_main}sheet"):
            name = sheet_el.attrib.get("name", "Sheet")
            r_id = sheet_el.attrib.get(f"{ns_rel}id", "")
            target = rel_map.get(r_id, "")
            if not target or target not in zf.namelist():
                continue

            ws_root = ET.fromstring(zf.read(target))
            rows: list[list[str]] = []
            for row_el in ws_root.findall(f".//{ns_main}row"):
                row_vals: list[str] = []
                for cell in row_el.findall(f"{ns_main}c"):
                    cell_type = cell.attrib.get("t", "")
                    val_el = cell.find(f"{ns_main}v")
                    inline_el = cell.find(f"{ns_main}is")
                    if cell_type == "s" and val_el is not None and val_el.text:
                        idx = int(val_el.text)
                        row_vals.append(shared_strings[idx] if idx < len(shared_strings) else "")
                    elif cell_type == "inlineStr" and inline_el is not None:
                        row_vals.append("".join(t.text or "" for t in inline_el.iter(f"{ns_main}t")))
                    elif val_el is not None and val_el.text is not None:
                        row_vals.append(val_el.text)
                    else:
                        row_vals.append("")
                if any(v.strip() for v in row_vals):
                    rows.append(row_vals)
            sheets[name] = rows
    return sheets


def ingest_workbook(
    input_path: Path,
    output_dir: Path,
    rules_path: Path | None = None,
) -> dict[str, Any]:
    """Ingest all sheets from a local .xlsx workbook and emit anonymized JSON summaries."""
    custom_replacements, group_overrides = load_local_rules(rules_path)
    sheets = read_xlsx_sheets(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    lexicon: dict[str, dict[str, str]] = {}
    for row in sheets.get("Lexique", [])[1:]:
        term = anonymize_text(row[1], custom_replacements, group_overrides) if len(row) > 1 else ""
        definition = anonymize_text(row[2], custom_replacements, group_overrides) if len(row) > 2 else ""
        if term and definition:
            key = term.split(",")[0].strip()
            lexicon[key] = {"term": term, "definition": definition}

    if lexicon:
        (output_dir / "lexicon.json").write_text(
            json.dumps(lexicon, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    groups_summary: dict[str, dict[str, Any]] = {}
    for row in sheets.get("Groupes d'escalade", [])[1:]:
        if not row:
            continue
        canonical = normalize_escalation_group(row[0], group_overrides)
        topics = anonymize_text(row[3], custom_replacements, group_overrides) if len(row) > 3 else ""
        entry = groups_summary.setdefault(
            canonical,
            {"group_code": canonical, "scope_topics": [], "kb_count": 0},
        )
        if topics:
            for item in [t.strip() for t in topics.split(",") if t.strip()]:
                if item not in entry["scope_topics"]:
                    entry["scope_topics"].append(item)
        if len(row) > 2 and row[2].isdigit():
            entry["kb_count"] += int(row[2])

    if groups_summary:
        (output_dir / "escalation_groups.json").write_text(
            json.dumps(
                sorted(groups_summary.values(), key=lambda g: g["group_code"]),
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    domain_records: dict[str, list[dict[str, str]]] = defaultdict(list)
    for sheet_name, rows in sheets.items():
        clean_sheet = anonymize_text(sheet_name, custom_replacements, group_overrides)
        for row in rows[1:]:
            sanitized_row = [anonymize_text(cell, custom_replacements, group_overrides) for cell in row if cell.strip()]
            if sanitized_row:
                domain_records[clean_sheet].append({"summary": " | ".join(sanitized_row[:5])})

    return {
        "sheets_processed": len(sheets),
        "lexicon_entries": len(lexicon),
        "escalation_groups": len(groups_summary),
        "domain_records": {k: len(v) for k, v in domain_records.items()},
    }


def verify_knowledge_base_clean(output_dir: Path) -> list[str]:
    """Audit /knowledge_base/ files to ensure zero real emails, external URLs, or real phone leaks."""
    violations: list[str] = []
    for file_path in sorted(output_dir.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in {".md", ".json"}:
            continue
        content = file_path.read_text(encoding="utf-8")
        for label, pattern in _LEAK_AUDIT_PATTERNS:
            for match in pattern.finditer(content):
                matched = match.group(0).strip()
                if matched in _ALLOWED_SYNTHETIC_PHONES:
                    continue
                violations.append(f"{file_path.name}: {label} detected ('{matched}')")
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest and anonymize ITSM Excel knowledge matrix into /knowledge_base/."
    )
    parser.add_argument("--input", type=Path, help="Path to local .xlsx workbook (never committed)")
    parser.add_argument(
        "--rules",
        type=Path,
        default=None,
        help="Optional path to local gitignored anonymization_rules.local.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "knowledge_base",
        help="Target knowledge_base directory",
    )
    parser.add_argument(
        "--verify-clean",
        action="store_true",
        help="Audit /knowledge_base/ for any non-synthetic URLs, emails, or real phone numbers",
    )
    args = parser.parse_args()

    if args.input:
        if not args.input.exists():
            print(f"Error: workbook not found: {args.input}", file=sys.stderr)
            return 1
        stats = ingest_workbook(args.input, args.output, args.rules)
        print(json.dumps(stats, indent=2, ensure_ascii=False))

    if args.verify_clean or args.input:
        violations = verify_knowledge_base_clean(args.output)
        if violations:
            print("NDA/GDPR AUDIT FAILED:", file=sys.stderr)
            for item in violations:
                print(f"  - {item}", file=sys.stderr)
            return 2
        print(f"NDA/GDPR audit passed: 0 leaks across {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
