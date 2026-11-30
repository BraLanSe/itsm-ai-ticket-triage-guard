"""Markdown ITSM runbook loader with lightweight frontmatter parsing."""

from __future__ import annotations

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


def load_markdown_knowledge_base(directory: Path) -> list[KnowledgeDocument]:
    """Load all .md ITSM runbooks from the target knowledge base directory."""
    if not directory.exists() or not directory.is_dir():
        return []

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

        documents.append(
            KnowledgeDocument(
                doc_id=meta.get("id", md_file.stem),
                title=meta.get("title", md_file.stem.replace("_", " ").title()),
                category=meta.get("category", "General IT Support"),
                default_priority=priority,
                escalation_group=meta.get("escalation_group", "Service Desk L1"),
                script_reference=meta.get("script_reference") or None,
                tags=tags,
                content=body,
            )
        )

    return documents
