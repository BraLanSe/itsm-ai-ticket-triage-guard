import type {
  HealthStatus,
  MappingEntryUpdateRequest,
  MappingMergeRequest,
  MappingSummaryResponse,
  SampleTicket,
  ServiceNowDraftRequest,
  ServiceNowDraftResponse,
  TicketInput,
  TriageResult,
} from "./types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    let detail = `API error (${response.status})`;
    try {
      const errorBody = await response.json();
      if (typeof errorBody?.detail === "string") {
        detail = errorBody.detail;
      } else if (Array.isArray(errorBody?.detail) && errorBody.detail.length > 0) {
        detail = errorBody.detail
          .map((item: { loc?: string[]; msg?: string }) =>
            `${(item.loc ?? []).join(".")}: ${item.msg ?? "invalid"}`
          )
          .join("; ");
      }
    } catch {
      // keep fallback detail
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>("/api/v1/health");
}

export function fetchSampleTickets(): Promise<SampleTicket[]> {
  return requestJson<SampleTicket[]>("/api/v1/samples");
}

export function submitTicketTriage(ticket: TicketInput): Promise<TriageResult> {
  return requestJson<TriageResult>("/api/v1/triage", {
    method: "POST",
    body: JSON.stringify(ticket),
  });
}

export function fetchServiceNowMapping(): Promise<MappingSummaryResponse> {
  return requestJson<MappingSummaryResponse>("/api/v1/servicenow/mapping");
}

export function mergeServiceNowMapping(
  payload: MappingMergeRequest
): Promise<MappingSummaryResponse> {
  return requestJson<MappingSummaryResponse>("/api/v1/servicenow/mapping/merge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateServiceNowMappingEntry(
  payload: MappingEntryUpdateRequest
): Promise<MappingSummaryResponse> {
  return requestJson<MappingSummaryResponse>("/api/v1/servicenow/mapping/entry", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchServiceNowExtractorScript(): Promise<{ script: string }> {
  return requestJson<{ script: string }>("/api/v1/servicenow/extractor-script");
}

export function generateServiceNowDraft(
  payload: ServiceNowDraftRequest
): Promise<ServiceNowDraftResponse> {
  return requestJson<ServiceNowDraftResponse>("/api/v1/servicenow/draft", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
