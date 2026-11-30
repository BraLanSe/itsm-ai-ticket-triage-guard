"""Markdown ITSM runbook & canonical escalation group loader."""

from __future__ import annotations

import json
from pathlib import Path

from app.domain.models import KnowledgeDocument, PriorityLevel


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    """Parse simple YAML-style frontmatter bounded by '---' lines."""
    lines = raw_text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        return {}, raw_text.strip()

    meta: dict[str, str] = {}
    end_idx = -1
    for idx in range(1, len(lines)):
        line = lines[idx].strip()
        if line == "---":
            end_idx = idx
            break
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip().lower()] = val.strip().strip('"').strip("'")

    if end_idx == -1:
        return {}, raw_text.strip()

    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


def load_canonical_escalation_groups(directory: Path) -> dict[str, str]:
    """Load lowercase->canonical escalation group map to enforce strict ServiceNow casing."""
    groups_file = directory / "escalation_groups.json"
    if not groups_file.exists():
        return {}
    raw = json.loads(groups_file.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return {}
    return {
        str(item["group_code"]).strip().lower(): str(item["group_code"]).strip()
        for item in raw
        if isinstance(item, dict) and item.get("group_code")
    }


def load_markdown_knowledge_base(directory: Path) -> list[KnowledgeDocument]:
    """Load all .md ITSM decision-tree runbooks from the target knowledge base directory."""
    if not directory.exists() or not directory.is_dir():
        return []

    canonical_groups = load_canonical_escalation_groups(directory)
    documents: list[KnowledgeDocument] = []

    for md_file in sorted(directory.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(raw)

        priority_raw = meta.get("priority", "P3").upper()
        priority: PriorityLevel = (
            priority_raw if priority_raw in {"P1", "P2", "P3", "P4"} else "P3"  # type: ignore[assignment]
        )

        raw_tags = meta.get("tags", "")
        tags = [t.strip() for t in raw_tags.strip("[]").split(",") if t.strip()]

        raw_prereqs = meta.get("escalation_prerequisites", "")
        prerequisites = [p.strip() for p in raw_prereqs.split(";") if p.strip()]

        raw_group = meta.get("escalation_group", "euc-servicedesk-n1").strip()
        normalized_group = canonical_groups.get(raw_group.lower(), raw_group.lower())

        doc_id = meta.get("id", md_file.stem)
        documents.append(
            KnowledgeDocument(
                doc_id=doc_id,
                kb_reference=meta.get("kb_reference", doc_id),
                title=meta.get("title", md_file.stem.replace("_", " ").title()),
                domain=meta.get("domain", "Support IT N1"),
                category=meta.get("category", "General IT Support"),
                default_priority=priority,
                ci_to_use=meta.get("ci_to_use", "Device ID du poste"),
                escalation_group=normalized_group,
                escalation_prerequisites=prerequisites,
                script_reference=meta.get("script_reference") or None,
                tags=tags,
                content=body,
            )
        )

    return documents
