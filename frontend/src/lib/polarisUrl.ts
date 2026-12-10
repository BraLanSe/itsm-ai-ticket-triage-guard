/**
 * Client-side ServiceNow direct URL generator (SAML-safe incident.do + optional nav_to.do wrapper).
 * Mirrors backend encoding rules for instant live URL recomputation on every field edit.
 */

import type { MappingSummaryResponse, ServiceNowIncidentFields } from "./types";

export const MAX_POLARIS_URL_LENGTH = 2000;

const SYS_ID_REGEX = /^[0-9a-fA-F]{32}$/;

export function resolveTicketLanguage(assignmentGroupName: string): "fr" | "en" {
  return (assignmentGroupName || "").toLowerCase().includes("global") ? "en" : "fr";
}

export function isValidSysId(value: string): boolean {
  return SYS_ID_REGEX.test((value || "").trim());
}

export function escapeSysparmValue(value: string): string {
  return value.replace(/\r\n/g, "\n").replace(/\r/g, "\n").replace(/\^/g, "^^");
}

function encodeStrict(value: string): string {
  return encodeURIComponent(value).replace(
    /[!'()*]/g,
    (ch) => `%${ch.charCodeAt(0).toString(16).toUpperCase()}`
  );
}

function assembleDirectCreateUrl(base: string, pairs: Array<[string, string]>): string {
  const encodedPairs = pairs
    .filter(([, val]) => val !== "")
    .map(([field, val]) => `${field}=${escapeSysparmValue(val)}`);
  const rawQuery = encodedPairs.join("^");
  const singleEncodedQuery = encodeStrict(rawQuery);
  return `${base}/incident.do?sys_id=-1&sysparm_query=${singleEncodedQuery}`;
}

export function buildNavToUrl(instanceUrl: string, directUrl: string): string {
  const base = instanceUrl.replace(/\/+$/, "");
  let relativePath = directUrl.startsWith(base) ? directUrl.slice(base.length) : directUrl;
  if (!relativePath.startsWith("/")) {
    relativePath = `/${relativePath}`;
  }
  return `${base}/nav_to.do?uri=${encodeStrict(relativePath)}`;
}

export interface LivePolarisUrlResult {
  url: string;
  navToUrl: string;
  length: number;
  truncated: boolean;
  excludedFields: string[];
  resolvedSysIds: Record<string, string>;
  missingRefs: Array<{
    field: string;
    section: "assignment_groups" | "cmdb_cis" | "locations";
    name: string;
  }>;
}

function lookupSysIdCaseInsensitive(
  bucket: Record<string, string> | undefined,
  name: string
): string {
  if (!bucket || !name.trim()) return "";
  if (bucket[name]) return bucket[name];
  const lower = name.trim().toLowerCase();
  for (const [k, v] of Object.entries(bucket)) {
    if (k.toLowerCase() === lower) return v;
  }
  return "";
}

export function buildLivePolarisUrl(params: {
  instanceUrl: string;
  mode: "CLOSURE_N1" | "ESCALATION_N2" | "CHASER" | "GUIDED_DIAGNOSTIC";
  existingIncidentNumber: string | null;
  fields: ServiceNowIncidentFields;
  mapping: MappingSummaryResponse | null;
  fallbackSysIds?: Record<string, string>;
  maxLength?: number;
}): LivePolarisUrlResult {
  const base = (params.instanceUrl || "https://itsm.resortops.local").replace(/\/+$/, "");
  const maxLength = params.maxLength ?? MAX_POLARIS_URL_LENGTH;
  const resolvedSysIds: Record<string, string> = {};
  const missingRefs: LivePolarisUrlResult["missingRefs"] = [];

  const resolveRef = (
    field: string,
    section: "assignment_groups" | "cmdb_cis" | "locations",
    displayValue: string
  ) => {
    const trimmed = (displayValue || "").trim();
    if (!trimmed) return;
    if (isValidSysId(trimmed)) {
      resolvedSysIds[field] = trimmed;
      return;
    }
    const fromMap = lookupSysIdCaseInsensitive(params.mapping?.[section], trimmed);
    const sid = fromMap || params.fallbackSysIds?.[field] || "";
    if (sid && isValidSysId(sid)) {
      resolvedSysIds[field] = sid;
    } else {
      missingRefs.push({ field, section, name: trimmed });
    }
  };

  if (isValidSysId(params.fields.caller_id)) {
    resolvedSysIds.caller_id = params.fields.caller_id.trim();
  }
  if (isValidSysId(params.fields.u_email_recipient)) {
    resolvedSysIds.u_email_recipient = params.fields.u_email_recipient.trim();
  } else if (resolvedSysIds.caller_id) {
    resolvedSysIds.u_email_recipient = resolvedSysIds.caller_id;
  }

  resolveRef("assignment_group", "assignment_groups", params.fields.assignment_group);
  resolveRef("cmdb_ci", "cmdb_cis", params.fields.cmdb_ci);
  resolveRef("location", "locations", params.fields.location);

  if (params.mode === "CHASER" && params.existingIncidentNumber) {
    const encodedQuery = encodeStrict(`number=${params.existingIncidentNumber}`);
    const url = `${base}/incident.do?sysparm_query=${encodedQuery}`;
    return {
      url,
      navToUrl: buildNavToUrl(base, url),
      length: url.length,
      truncated: false,
      excludedFields: [],
      resolvedSysIds,
      missingRefs,
    };
  }

  const queryPairs: Array<[string, string]> = [];
  if (resolvedSysIds.cmdb_ci) queryPairs.push(["cmdb_ci", resolvedSysIds.cmdb_ci]);
  if (resolvedSysIds.assignment_group) {
    queryPairs.push(["assignment_group", resolvedSysIds.assignment_group]);
  }
  if (resolvedSysIds.u_email_recipient) {
    queryPairs.push(["u_email_recipient", resolvedSysIds.u_email_recipient]);
  }
  if (resolvedSysIds.caller_id) queryPairs.push(["caller_id", resolvedSysIds.caller_id]);

  queryPairs.push(
    ["u_region", params.fields.u_region],
    ["u_segment", params.fields.u_segment],
    ["u_support_level", params.fields.u_support_level],
    ["contact_type", params.fields.contact_type],
    ["category", params.fields.category],
    ["subcategory", params.fields.subcategory],
    ["impact", String(params.fields.impact)],
    ["urgency", String(params.fields.urgency)],
    ["u_machine_name", params.fields.u_machine_name],
    ["u_alternatecontactinfo", params.fields.u_alternatecontactinfo],
    ["short_description", params.fields.short_description],
    ["description", params.fields.description]
  );

  if (resolvedSysIds.location) queryPairs.push(["location", resolvedSysIds.location]);

  if (params.mode === "CLOSURE_N1") {
    if (params.fields.close_code) queryPairs.push(["close_code", params.fields.close_code]);
    if (params.fields.close_notes) queryPairs.push(["close_notes", params.fields.close_notes]);
    if (params.fields.u_code_area) queryPairs.push(["u_code_area", params.fields.u_code_area]);
  } else if (params.fields.work_notes) {
    queryPairs.push(["work_notes", params.fields.work_notes]);
  }

  const nonEmpty = queryPairs.filter(([, val]) => val !== "");
  const fullUrl = assembleDirectCreateUrl(base, nonEmpty);
  if (fullUrl.length <= maxLength) {
    return {
      url: fullUrl,
      navToUrl: buildNavToUrl(base, fullUrl),
      length: fullUrl.length,
      truncated: false,
      excludedFields: [],
      resolvedSysIds,
      missingRefs,
    };
  }

  const descIdx = nonEmpty.findIndex(([k]) => k === "description");
  if (descIdx !== -1) {
    const origDesc = nonEmpty[descIdx][1];
    let low = 0;
    let high = origDesc.length;
    let bestUrl: string | null = null;
    while (low <= high) {
      const mid = Math.floor((low + high) / 2);
      const candidateDesc =
        mid < origDesc.length ? `${origDesc.slice(0, mid).trimEnd()}...` : origDesc;
      const candidatePairs = [...nonEmpty];
      candidatePairs[descIdx] = ["description", candidateDesc];
      const candUrl = assembleDirectCreateUrl(base, candidatePairs);
      if (candUrl.length <= maxLength) {
        bestUrl = candUrl;
        low = mid + 1;
      } else {
        high = mid - 1;
      }
    }
    if (bestUrl && low > 40) {
      return {
        url: bestUrl,
        navToUrl: buildNavToUrl(base, bestUrl),
        length: bestUrl.length,
        truncated: true,
        excludedFields: ["description (raccourcie)"],
        resolvedSysIds,
        missingRefs,
      };
    }
  }

  let remaining = [...nonEmpty];
  const excludedFields: string[] = [];
  for (const dropField of ["description", "work_notes", "close_notes"]) {
    if (remaining.some(([k]) => k === dropField)) {
      remaining = remaining.filter(([k]) => k !== dropField);
      excludedFields.push(dropField);
      const candUrl = assembleDirectCreateUrl(base, remaining);
      if (candUrl.length <= maxLength) {
        return {
          url: candUrl,
          navToUrl: buildNavToUrl(base, candUrl),
          length: candUrl.length,
          truncated: true,
          excludedFields,
          resolvedSysIds,
          missingRefs,
        };
      }
    }
  }

  const finalUrl = assembleDirectCreateUrl(base, remaining);
  return {
    url: finalUrl,
    navToUrl: buildNavToUrl(base, finalUrl),
    length: finalUrl.length,
    truncated: true,
    excludedFields,
    resolvedSysIds,
    missingRefs,
  };
}
