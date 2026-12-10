"""Local JSON store for ServiceNow sys_id mappings (groups, CIs, locations, subcategories)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.domain.servicenow_models import (
    MappingEntryUpdateRequest,
    MappingMergeRequest,
    MappingSection,
    MappingSummaryResponse,
    SubcategoryChoice,
)

_SYS_ID_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")

_READONLY_EXTRACTOR_SCRIPT = r"""// ServiceNow Read-Only Mapping Extractor (Polaris / Next Experience)
// SECURITY: Strictly read-only. Does NOT access g_ck, cookies, passwords, or modify records.
// Run in DevTools Console while viewing an Incident form or list, then copy the JSON output.
(() => {
  function findFormFrame(root) {
    if (!root) return null;
    if (root.querySelector) {
      const iframe = root.querySelector('iframe#gsft_main');
      if (iframe && iframe.contentWindow) return iframe.contentWindow;
    }
    const all = root.querySelectorAll ? root.querySelectorAll('*') : [];
    for (const el of all) {
      if (el.shadowRoot) {
        const found = findFormFrame(el.shadowRoot);
        if (found) return found;
      }
    }
    return null;
  }

  const win = window.g_form ? window : findFormFrame(document);
  const out = {
    assignment_groups: {},
    cmdb_cis: {},
    locations: {},
    technology_codes: {},
    sub_technology_codes: {},
    subcategories_by_category: {}
  };

  if (win && win.g_form) {
    const gf = win.g_form;
    const captureRef = (field, bucket) => {
      const val = (gf.getValue(field) || '').trim();
      const disp = (gf.getDisplayBox && gf.getDisplayBox(field) ? gf.getDisplayBox(field).value : '').trim();
      if (val && disp) out[bucket][disp] = val;
    };
    captureRef('assignment_group', 'assignment_groups');
    captureRef('cmdb_ci', 'cmdb_cis');
    captureRef('location', 'locations');
    captureRef('u_technology_code', 'technology_codes');
    captureRef('u_sub_technology_code', 'sub_technology_codes');

    const cat = (gf.getValue('category') || '').trim();
    const subEl = gf.getControl ? gf.getControl('subcategory') : null;
    if (cat && subEl && subEl.options) {
      out.subcategories_by_category[cat] = Array.from(subEl.options)
        .filter((o) => o.value)
        .map((o) => ({ value: o.value, label: (o.text || o.label || o.value).trim() }));
    }
  } else {
    console.warn('[ITSM Guard] Open an Incident form in ServiceNow to extract g_form references.');
  }

  const json = JSON.stringify(out, null, 2);
  console.log(json);
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(json).then(
      () => console.info('[ITSM Guard] Mapping JSON copied to clipboard! Paste it in the Import modal.'),
      () => console.info('[ITSM Guard] Copy the JSON printed above and paste it in the Import modal.')
    );
  }
  return out;
})();"""


def is_valid_sys_id(value: str) -> bool:
    """Validate whether a value matches ServiceNow's 32-character hex sys_id format."""
    return bool(_SYS_ID_PATTERN.fullmatch(value.strip()))


class ServiceNowMappingStore:
    """Manages local editable `config/servicenow_mapping.json` with safe example fallback."""

    def __init__(
        self,
        local_path: Path,
        example_path: Path,
        base_url_override: str | None = None,
    ) -> None:
        self._local_path = local_path
        self._example_path = example_path
        self._base_url_override = base_url_override.rstrip("/") if base_url_override else None
        self._data: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        """Load local mapping JSON, falling back to the example template if local does not exist."""
        source = self._local_path if self._local_path.exists() else self._example_path
        if source.exists():
            raw = json.loads(source.read_text(encoding="utf-8"))
        else:
            raw = {}

        self._data = {
            "instance_url": str(raw.get("instance_url", "https://itsm.resortops.local")).rstrip("/"),
            "defaults": {
                "u_region": str(raw.get("defaults", {}).get("u_region", "EMEA")),
                "u_segment": str(
                    raw.get("defaults", {}).get("u_segment", "ResortOps Parks & Experiences")
                ),
                "u_support_level": str(raw.get("defaults", {}).get("u_support_level", "Level 1")),
                "contact_type": str(raw.get("defaults", {}).get("contact_type", "phone")),
            },
            "assignment_groups": self._clean_dict(raw.get("assignment_groups", {})),
            "cmdb_cis": self._clean_dict(raw.get("cmdb_cis", {})),
            "locations": self._clean_dict(raw.get("locations", {})),
            "technology_codes": self._clean_dict(raw.get("technology_codes", {})),
            "sub_technology_codes": self._clean_dict(raw.get("sub_technology_codes", {})),
            "group_aliases": self._clean_dict(raw.get("group_aliases", {})),
            "ci_aliases": self._clean_dict(raw.get("ci_aliases", {})),
            "subcategories_by_category": self._clean_subcategories(
                raw.get("subcategories_by_category", {})
            ),
        }

    @staticmethod
    def _clean_dict(mapping: Any) -> dict[str, str]:
        if not isinstance(mapping, dict):
            return {}
        return {
            str(k).strip(): str(v).strip()
            for k, v in mapping.items()
            if str(k).strip()
        }

    @staticmethod
    def _clean_subcategories(raw: Any) -> dict[str, list[dict[str, str]]]:
        if not isinstance(raw, dict):
            return {}
        cleaned: dict[str, list[dict[str, str]]] = {}
        for cat, items in raw.items():
            if not isinstance(items, list):
                continue
            entries: list[dict[str, str]] = []
            seen: set[str] = set()
            for item in items:
                if isinstance(item, dict) and item.get("value"):
                    val = str(item["value"]).strip()
                    lbl = str(item.get("label", val)).strip()
                    if val and val not in seen:
                        entries.append({"value": val, "label": lbl})
                        seen.add(val)
            cleaned[str(cat).strip().lower()] = entries
        return cleaned

    def _persist(self) -> None:
        self._local_path.parent.mkdir(parents=True, exist_ok=True)
        self._local_path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    @property
    def using_local_config(self) -> bool:
        return self._local_path.exists()

    @property
    def instance_url(self) -> str:
        if self._base_url_override:
            return self._base_url_override
        return str(self._data.get("instance_url", "https://itsm.resortops.local")).rstrip("/")

    @property
    def defaults(self) -> dict[str, str]:
        return dict(self._data.get("defaults", {}))

    def resolve_alias(self, section: MappingSection, raw_name: str) -> str:
        """Resolve optional local alias (e.g. canonical KB group -> local ServiceNow group)."""
        cleaned = raw_name.strip()
        if not cleaned:
            return ""
        alias_map = (
            self._data.get("group_aliases", {})
            if section == "assignment_groups"
            else self._data.get("ci_aliases", {})
            if section == "cmdb_cis"
            else {}
        )
        for src, dst in alias_map.items():
            if src.lower() == cleaned.lower():
                return dst
        return cleaned

    def lookup_sys_id(self, section: MappingSection, name: str) -> tuple[str, str]:
        """Return (canonical_display_name, sys_id_or_empty) using alias + case-insensitive matching."""
        resolved_name = self.resolve_alias(section, name)
        if not resolved_name:
            return "", ""
        bucket: dict[str, str] = self._data.get(section, {})
        if resolved_name in bucket:
            return resolved_name, bucket[resolved_name]
        lower_target = resolved_name.lower()
        for key, val in bucket.items():
            if key.lower() == lower_target:
                return key, val
        return resolved_name, ""

    def resolve_subcategory_value(self, category: str, desired: str) -> str:
        """Match desired subcategory against the instance's actual choice list (handles quirks like 'authenication')."""
        options = self._data.get("subcategories_by_category", {}).get(category.lower(), [])
        if not options:
            return desired.strip().lower()
        target = desired.strip().lower()
        if target:
            for opt in options:
                if opt["value"].lower() == target or opt["label"].lower() == target:
                    return opt["value"]
            # Handle common spelling / prefix match (e.g. authentication -> authenication)
            for opt in options:
                if target[:5] and (
                    opt["value"].lower().startswith(target[:5])
                    or opt["label"].lower().startswith(target[:5])
                ):
                    return opt["value"]
        return options[0]["value"]

    def get_summary(self) -> MappingSummaryResponse:
        subcats = {
            cat: [SubcategoryChoice(**item) for item in items]
            for cat, items in self._data.get("subcategories_by_category", {}).items()
        }
        return MappingSummaryResponse(
            using_local_config=self.using_local_config,
            instance_url=self.instance_url,
            defaults=self.defaults,
            counts={
                "assignment_groups": len(self._data["assignment_groups"]),
                "cmdb_cis": len(self._data["cmdb_cis"]),
                "locations": len(self._data["locations"]),
                "technology_codes": len(self._data["technology_codes"]),
                "sub_technology_codes": len(self._data["sub_technology_codes"]),
                "subcategories_categories": len(subcats),
            },
            assignment_groups=dict(sorted(self._data["assignment_groups"].items())),
            cmdb_cis=dict(sorted(self._data["cmdb_cis"].items())),
            locations=dict(sorted(self._data["locations"].items())),
            technology_codes=dict(sorted(self._data["technology_codes"].items())),
            sub_technology_codes=dict(sorted(self._data["sub_technology_codes"].items())),
            subcategories_by_category=subcats,
        )

    def merge_import(self, payload: MappingMergeRequest) -> MappingSummaryResponse:
        """Merge extracted ServiceNow JSON into local config without clobbering existing valid sys_ids."""
        if payload.instance_url and payload.instance_url.strip().startswith("https://"):
            self._data["instance_url"] = payload.instance_url.strip().rstrip("/")

        for section in (
            "assignment_groups",
            "cmdb_cis",
            "locations",
            "technology_codes",
            "sub_technology_codes",
        ):
            incoming: dict[str, str] = getattr(payload, section)
            bucket: dict[str, str] = self._data[section]
            for raw_key, raw_val in incoming.items():
                key = raw_key.strip()
                val = raw_val.strip()
                if not key:
                    continue
                # Preserve existing non-empty sys_id if incoming value is empty
                if not val and bucket.get(key):
                    continue
                bucket[key] = val

        for cat, choices in payload.subcategories_by_category.items():
            cat_key = cat.strip().lower()
            existing = {
                item["value"]: item
                for item in self._data["subcategories_by_category"].get(cat_key, [])
            }
            for choice in choices:
                val = choice.value.strip()
                if val:
                    existing[val] = {"value": val, "label": choice.label.strip() or val}
            self._data["subcategories_by_category"][cat_key] = list(existing.values())

        self._persist()
        return self.get_summary()

    def upsert_entry(self, update: MappingEntryUpdateRequest) -> MappingSummaryResponse:
        """Update or insert a single reference sys_id directly from the UI."""
        bucket: dict[str, str] = self._data[update.section]
        bucket[update.name.strip()] = update.sys_id.strip()
        self._persist()
        return self.get_summary()

    @staticmethod
    def get_readonly_extractor_script() -> str:
        return _READONLY_EXTRACTOR_SCRIPT
