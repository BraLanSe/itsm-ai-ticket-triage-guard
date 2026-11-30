export type PriorityLevel = "P1" | "P2" | "P3" | "P4";
export type ThreatLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type SecurityAction =
  | "ALLOW_STANDARD_TRIAGE"
  | "VERIFY_IDENTITY_REQUIRED"
  | "BLOCK_AND_ESCALATE_SOC";
export type TicketChannel = "Portal" | "Email" | "Phone" | "Walk-in" | "Monitoring";
export type InferenceMode = "ollama" | "demo_fallback";

export interface TicketInput {
  subject: string;
  description: string;
  reporter: string;
  channel: TicketChannel;
  affected_site: string;
}

export interface RedactionEntity {
  entity_type: string;
  placeholder: string;
  count: number;
}

export interface SanitizationResult {
  sanitized_subject: string;
  sanitized_description: string;
  sanitized_reporter: string;
  redacted_entities: RedactionEntity[];
  total_redactions: number;
  gdpr_compliant: boolean;
}

export interface SecurityIndicator {
  rule_id: string;
  category: string;
  severity: ThreatLevel;
  weight: number;
  explanation: string;
  matched_signal: string;
}

export interface SecurityAssessment {
  risk_score: number;
  threat_level: ThreatLevel;
  recommended_action: SecurityAction;
  is_social_engineering_suspected: boolean;
  indicators: SecurityIndicator[];
  soc_guidance: string;
}

export interface RetrievedRunbook {
  doc_id: string;
  title: string;
  category: string;
  escalation_group: string;
  similarity_score: number;
  script_reference: string | null;
  excerpt: string;
}

export interface DiagnosticStep {
  step_number: number;
  title: string;
  instruction: string;
  expected_outcome: string;
}

export interface PowerShellCommand {
  title: string;
  command: string;
  purpose: string;
  read_only_verified: boolean;
  script_path: string | null;
}

export interface TriageResult {
  ticket_id: string;
  processed_at: string;
  sanitization: SanitizationResult;
  security_assessment: SecurityAssessment;
  itil_category: string;
  itil_subcategory: string;
  priority: PriorityLevel;
  sla_target: string;
  escalation_group: string;
  executive_summary: string;
  diagnostic_checklist: DiagnosticStep[];
  powershell_commands: PowerShellCommand[];
  blocked_unsafe_commands: string[];
  matched_runbooks: RetrievedRunbook[];
  inference_mode: InferenceMode;
  model_used: string;
}

export interface SampleTicket {
  id: string;
  label: string;
  badge: string;
  is_security_scenario: boolean;
  ticket: TicketInput;
}

export interface HealthStatus {
  status: "ok" | "degraded";
  service: string;
  version: string;
  ollama_reachable: boolean;
  ollama_model: string;
  vector_store_backend: string;
  knowledge_base_documents: number;
}
