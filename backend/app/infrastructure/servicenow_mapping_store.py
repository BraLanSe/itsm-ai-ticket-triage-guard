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
_SWITCH_CI_PATTERN = re.compile(r"^sw-[a-z0-9]+-\d+", re.IGNORECASE)

# Parasitic / non-incident categories exported from ServiceNow sys_choice that must be ignored
_IGNORED_CATEGORIES: frozenset[str] = frozenset(
    {
        "vz ebonding",
        "service-now it",
        "sfdc case",
    }
)

# Canonical role -> regex patterns for resilient group lookup even when group_aliases is absent
_CANONICAL_GROUP_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "csc-servicedesk-fo": (re.compile(r"^csc-[a-z0-9_-]+-fo$", re.IGNORECASE),),
    "csc-servicedesk-bo": (re.compile(r"^csc-[a-z0-9_-]+-bo$", re.IGNORECASE),),
    "euc-field-ops": (re.compile(r"^euc-field-ops$", re.IGNORECASE),),
    "euc-workstation-l2": (re.compile(r"^euc-workstation-l2$", re.IGNORECASE),),
    "app-food-safety": (re.compile(r"^app-(?:[a-z0-9_-]+-)?food-safety$", re.IGNORECASE),),
    "app-pos-support": (
        re.compile(r"^app-[a-z0-9_-]+-support-pos$", re.IGNORECASE),
        re.compile(r"^app-pos-support$", re.IGNORECASE),
    ),
    "app-global-portal": (re.compile(r"^app-global-portal$", re.IGNORECASE),),
    "ops-messaging-mcss": (re.compile(r"^ops-[a-z0-9_-]+-mcss$", re.IGNORECASE),),
}

_READONLY_EXTRACTOR_SCRIPT = r"""// ServiceNow Read-Only Mapping Extractor (Polaris / Next Experience)
// SECURITY: Strictly read-only. Does NOT access session tokens, cookies, passwords, or modify records.
// Run once in DevTools Console while viewing an Incident form, then copy the JSON output into the Import modal.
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
    console.warn('[ITSM Guard] Open an Incident form in ServiceNow to extract reference sys_ids.');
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


def is_individual_switch_ci(name: str) -> bool:
    """Return True for individual network switch CIs (^sw-<site>-<id>) that must never be auto-selected."""
    return bool(_SWITCH_CI_PATTERN.match(name.strip()))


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
        """Load local mapping JSON, filtering parasitic categories and cleaning keys."""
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
                "requester_label": str(
                    raw.get("defaults", {}).get("requester_label", "Staff Member")
                ),
            },
            "assignment_groups": self._clean_dict(raw.get("assignment_groups", {})),
            "cmdb_cis": self._clean_dict(raw.get("cmdb_cis", {})),
            "locations": self._clean_dict(raw.get("locations", {})),
            "locations_details": raw.get("locations_details", {})
            if isinstance(raw.get("locations_details"), dict)
            else {},
            "location_aliases": self._clean_dict(raw.get("location_aliases", {})),
            "auth_keywords": [
                str(x).strip().lower()
                for x in raw.get("auth_keywords", [])
                if str(x).strip()
            ],
            "portal_app_keywords": [
                str(x).strip().lower()
                for x in raw.get("portal_app_keywords", [])
                if str(x).strip()
            ],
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
            cat_key = str(cat).strip().lower()
            if not cat_key or cat_key in _IGNORED_CATEGORIES:
                continue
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
            if entries:
                cleaned[cat_key] = entries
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

    @property
    def auth_keywords(self) -> tuple[str, ...]:
        return tuple(self._data.get("auth_keywords", ()))

    @property
    def portal_app_keywords(self) -> tuple[str, ...]:
        return tuple(self._data.get("portal_app_keywords", ()))

    def resolve_alias(self, section: MappingSection, raw_name: str) -> str:
        """Resolve local alias or canonical role pattern (e.g. canonical role -> instance group)."""
        cleaned = raw_name.strip()
        if not cleaned:
            return ""
        alias_map = (
            self._data.get("group_aliases", {})
            if section == "assignment_groups"
            else self._data.get("ci_aliases", {})
            if section == "cmdb_cis"
            else self._data.get("location_aliases", {})
            if section == "locations"
            else {}
        )
        for src, dst in alias_map.items():
            if src.lower() == cleaned.lower():
                return dst

        if section == "assignment_groups":
            bucket: dict[str, str] = self._data.get("assignment_groups", {})
            # Exact match first
            for existing in bucket:
                if existing.lower() == cleaned.lower():
                    return existing
            # Canonical pattern fallback (resilient even without group_aliases in local JSON)
            patterns = _CANONICAL_GROUP_PATTERNS.get(cleaned.lower(), ())
            for pat in patterns:
                for existing in bucket:
                    if pat.match(existing):
                        return existing

        return cleaned

    def lookup_sys_id(
        self,
        section: MappingSection,
        name: str,
        *,
        allow_switch_ci: bool = True,
    ) -> tuple[str, str]:
        """Return (canonical_display_name, sys_id_or_empty) using alias + case-insensitive matching."""
        resolved_name = self.resolve_alias(section, name)
        if not resolved_name:
            return "", ""

        if section == "cmdb_cis" and not allow_switch_ci and is_individual_switch_ci(resolved_name):
            return "", ""

        bucket: dict[str, str] = self._data.get(section, {})
        if resolved_name in bucket:
            return resolved_name, bucket[resolved_name]
        lower_target = resolved_name.lower()
        for key, val in bucket.items():
            if key.lower() == lower_target:
                return key, val

        # Also check locations_details (e.g. human-readable site name -> code/sys_id)
        if section == "locations":
            details = self._data.get("locations_details", {})
            if isinstance(details, dict):
                for code, meta in details.items():
                    if isinstance(meta, dict):
                        candidates = [
                            str(meta.get("name", "")),
                            str(meta.get("full_name", "")),
                            str(meta.get("street", "")),
                            str(meta.get("label", "")),
                        ]
                        if any(c and lower_target in c.lower() for c in candidates):
                            sys_id = str(meta.get("sys_id", "")).strip() or bucket.get(code, "")
                            return code, sys_id
        return resolved_name, ""

    def find_location_in_text(self, text: str) -> tuple[str, str]:
        """Search locations, location_aliases, and locations_details for a site mentioned in raw notes."""
        text_lower = text.lower()
        # 1. Exact location code token in text (e.g. R_DH0001, P_DPD003)
        for code, sys_id in self._data.get("locations", {}).items():
            if re.search(rf"\b{re.escape(code)}\b", text, re.IGNORECASE):
                return code, sys_id

        # 2. Local location_aliases (e.g. "grand hotel" -> "R_GH0001")
        for alias, target_code in self._data.get("location_aliases", {}).items():
            if alias.lower() in text_lower:
                return self.lookup_sys_id("locations", target_code)

        # 3. locations_details human-readable metadata if imported
        details = self._data.get("locations_details", {})
        if isinstance(details, dict):
            for code, meta in details.items():
                if not isinstance(meta, dict):
                    continue
                for field in ("name", "full_name", "label"):
                    val = str(meta.get(field, "")).strip()
                    if len(val) >= 4 and val.lower() in text_lower:
                        sys_id = str(meta.get("sys_id", "")).strip() or self._data["locations"].get(code, "")
                        return code, sys_id

        return "", ""

    def resolve_subcategory_value(self, category: str, desired: str) -> str:
        """Match desired subcategory against the instance's exact choice list (e.g. 'authenication')."""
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
            if cat.lower() not in _IGNORED_CATEGORIES
        }
        # Expose non-switch CIs cleanly for UI dropdowns
        filtered_cis = {
            k: v
            for k, v in sorted(self._data["cmdb_cis"].items())
            if not is_individual_switch_ci(k)
        }
        return MappingSummaryResponse(
            using_local_config=self.using_local_config,
            instance_url=self.instance_url,
            defaults=self.defaults,
            counts={
                "assignment_groups": len(self._data["assignment_groups"]),
                "cmdb_cis": len(filtered_cis),
                "locations": len(self._data["locations"]),
                "technology_codes": len(self._data["technology_codes"]),
                "sub_technology_codes": len(self._data["sub_technology_codes"]),
                "subcategories_categories": len(subcats),
            },
            assignment_groups=dict(sorted(self._data["assignment_groups"].items())),
            cmdb_cis=filtered_cis,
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
                if not val and bucket.get(key):
                    continue
                bucket[key] = val

        for cat, choices in payload.subcategories_by_category.items():
            cat_key = cat.strip().lower()
            if not cat_key or cat_key in _IGNORED_CATEGORIES:
                continue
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
