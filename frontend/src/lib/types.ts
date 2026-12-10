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

export interface DetectedAcronym {
  acronym: string;
  term: string;
  definition: string;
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
  kb_reference: string;
  title: string;
  domain: string;
  category: string;
  ci_to_use: string;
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
  kb_reference: string;
  acronyms_detected: DetectedAcronym[];
  ci_to_use: string;
  escalation_group: string;
  escalation_prerequisites: string[];
  n1_troubleshooting_steps: DiagnosticStep[];
  security_risk_alert: SecurityAssessment;
  powershell_verification_cmd: PowerShellCommand | null;
  powershell_commands: PowerShellCommand[];
  blocked_unsafe_commands: string[];
  sanitization: SanitizationResult;
  itil_category: string;
  itil_subcategory: string;
  priority: PriorityLevel;
  sla_target: string;
  executive_summary: string;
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
  lexicon_terms: number;
}

export type ServiceNowMode =
  | "AUTO"
  | "CLOSURE_N1"
  | "ESCALATION_N2"
  | "CHASER"
  | "GUIDED_DIAGNOSTIC";

export type ServiceNowCategory =
  | "access"
  | "check"
  | "errormessage"
  | "event"
  | "hardware"
  | "install"
  | "performance"
  | "remove"
  | "repair"
  | "security"
  | "update";

export type ServiceNowRegion = "APAC" | "EMEA" | "JP" | "LATAM" | "NA";
export type ServiceNowSupportLevel = "Level 1" | "Level 2" | "Level 3" | "Other";
export type ServiceNowContactType =
  | "audits"
  | "automation"
  | "chat"
  | "email"
  | "governance"
  | "phone"
  | "self-service"
  | "shoulder_tap"
  | "walk_up";

export type ServiceNowCloseCode =
  | "Solved (Work Around)"
  | "Solved (Permanently)"
  | "Solved Remotely (Work Around)"
  | "Solved Remotely (Permanently)"
  | "Not Solved (Not Reproducible)"
  | "Closed/Resolved by Caller"
  | "Working as Designed";

export type ServiceNowCodeArea =
  | "data"
  | "hardware"
  | "software"
  | "validation"
  | "change_induced"
  | "capacity_related"
  | "knowledge_training"
  | "security_related"
  | "component_issue";

export type MappingSection =
  | "assignment_groups"
  | "cmdb_cis"
  | "locations"
  | "technology_codes"
  | "sub_technology_codes";

export interface SubcategoryChoice {
  value: string;
  label: string;
}

export interface MissingSysIdWarning {
  field: string;
  section: MappingSection;
  name: string;
  message: string;
}

export interface GuidedDiagnosticItem {
  title: string;
  command_or_action: string;
  purpose: string;
}

export interface ServiceNowDraftRequest {
  raw_notes: string;
  mode: ServiceNowMode;
  include_guided_diagnostic: boolean;
  caller_id: string;
  u_email_recipient: string;
  u_machine_name: string;
  u_alternatecontactinfo: string;
  location: string;
  u_technology_code?: string;
  u_sub_technology_code?: string;
  assignment_group: string;
  cmdb_ci: string;
  category: ServiceNowCategory | null;
  subcategory: string;
  impact: number | null;
  urgency: number | null;
  contact_type: ServiceNowContactType;
  u_support_level: ServiceNowSupportLevel;
  u_region: ServiceNowRegion;
  u_segment: string;
  close_code: ServiceNowCloseCode | null;
  u_code_area: ServiceNowCodeArea | null;
}

export interface ServiceNowIncidentFields {
  caller_id: string;
  u_email_recipient: string;
  cmdb_ci: string;
  assignment_group: string;
  category: ServiceNowCategory;
  subcategory: string;
  impact: number;
  urgency: number;
  short_description: string;
  description: string;
  u_region: ServiceNowRegion;
  u_segment: string;
  u_support_level: ServiceNowSupportLevel;
  contact_type: ServiceNowContactType;
  u_machine_name: string;
  u_alternatecontactinfo: string;
  location: string;
  u_technology_code: string;
  u_sub_technology_code: string;
  work_notes: string;
  state: 1 | 10 | 11 | 14;
  close_code: ServiceNowCloseCode | null;
  close_notes: string;
  u_code_area: ServiceNowCodeArea | null;
}

export interface ParsedTicketFields {
  caller_name: string;
  cm_id: string;
  uid: string;
  sap_user: string;
  phone: string;
  site: string;
  zone: string;
  location_code: string;
  device_id: string;
  tpe_id: string;
  terminal_number: string;
  tablet_id: string;
  probe_id: string;
  incident_number: string | null;
  transaction_ref: string;
  symptom_cleaned: string;
  actions_done: string[];
  resolution_status: "CLOSURE_N1" | "ESCALATION_N2" | "CHASER" | "GUIDED_DIAGNOSTIC";
}

export interface ServiceNowDraftResponse {
  detected_mode: "CLOSURE_N1" | "ESCALATION_N2" | "CHASER" | "GUIDED_DIAGNOSTIC";
  ticket_language: "fr" | "en";
  refinement_source: "llm" | "deterministic";
  existing_incident_number: string | null;
  instance_url: string;
  fields: ServiceNowIncidentFields;
  parsed_fields: ParsedTicketFields;
  resolved_sys_ids: Record<string, string>;
  missing_sys_ids: MissingSysIdWarning[];
  structured_ticket_fr: string;
  short_description_en: string;
  work_notes: string;
  close_notes_en: string;
  work_notes_language: "FR" | "EN";
  polaris_url: string;
  nav_to_url: string;
  url_length: number;
  max_url_length: number;
  url_truncated_long_fields: boolean;
  excluded_url_fields: string[];
  extracted_entities: Record<string, string>;
  gform_script: string;
  guided_diagnostic_steps: GuidedDiagnosticItem[];
  security_notice: string;
}

export interface MappingMergeRequest {
  instance_url?: string | null;
  assignment_groups?: Record<string, string>;
  cmdb_cis?: Record<string, string>;
  locations?: Record<string, string>;
  technology_codes?: Record<string, string>;
  sub_technology_codes?: Record<string, string>;
  subcategories_by_category?: Record<string, SubcategoryChoice[]>;
}

export interface MappingEntryUpdateRequest {
  section: MappingSection;
  name: string;
  sys_id: string;
}

export interface MappingSummaryResponse {
  using_local_config: boolean;
  instance_url: string;
  defaults: Record<string, string>;
  counts: Record<string, number>;
  assignment_groups: Record<string, string>;
  cmdb_cis: Record<string, string>;
  locations: Record<string, string>;
  technology_codes: Record<string, string>;
  sub_technology_codes: Record<string, string>;
  subcategories_by_category: Record<string, SubcategoryChoice[]>;
}
