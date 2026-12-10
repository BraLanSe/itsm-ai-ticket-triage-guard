"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Code2,
  Copy,
  Database,
  ExternalLink,
  FileText,
  Globe,
  Lock,
  Play,
  RefreshCw,
  Save,
  Sparkles,
  Wrench,
} from "lucide-react";
import {
  fetchServiceNowMapping,
  generateServiceNowDraft,
  updateServiceNowMappingEntry,
} from "@/lib/api";
import type {
  MappingSummaryResponse,
  MissingSysIdWarning,
  ServiceNowCategory,
  ServiceNowCloseCode,
  ServiceNowCodeArea,
  ServiceNowContactType,
  ServiceNowDraftRequest,
  ServiceNowDraftResponse,
  ServiceNowMode,
  ServiceNowRegion,
  ServiceNowSupportLevel,
} from "@/lib/types";
import { ServiceNowImportModal } from "./ServiceNowImportModal";

interface ServiceNowWorkspaceProps {
  prefill?: {
    raw_notes?: string;
    assignment_group?: string;
    cmdb_ci?: string;
  } | null;
}

interface PresetScenario {
  id: string;
  label: string;
  badge: string;
  mode: ServiceNowMode;
  includeGuided?: boolean;
  notes: string;
}

const PRESETS: PresetScenario[] = [
  {
    id: "closure-cleanmgr",
    label: "Clôture N1 — PC lent",
    badge: "CLOSURE_N1",
    mode: "CLOSURE_N1",
    notes:
      "Poste WKST-PARK-042 très lent signalé par utilisateur au 4-55-12. Actions réalisées : nettoyage disque via cleanmgr et vérification intégrité image Windows via DISM. Redémarrage effectué, performances revenues à la normale, confirmé avec l'utilisateur. Résolu N1.",
  },
  {
    id: "closure-phishing",
    label: "Clôture N1 — Vérif URL",
    badge: "CLOSURE_N1",
    mode: "CLOSURE_N1",
    notes:
      "Appel au +33 1 00 00 00 00 : demande de vérification anti-phishing suite à une alerte pop-up pointant vers dotnet.microsoft.com. URL légitime vérifiée (faux positif), utilisateur rassuré. Clôture N1.",
  },
  {
    id: "escalation-tpe",
    label: "Escalade N2 — TPE / POS HS",
    badge: "ESCALATION_N2",
    mode: "ESCALATION_N2",
    notes:
      "Boutique LBR 1402 (P_01402) : TPE PAX sur caisse POS-1402-01 écran noir / HS malgré vérification câble alimentation et redémarrage caisse. Contact sur place 4-62-18. 1 seule caisse impactée, besoin intervention matériel terrain.",
  },
  {
    id: "escalation-global-auth",
    label: "Escalade N2 — MyID / Okta (EN)",
    badge: "GLOBAL EN",
    mode: "ESCALATION_N2",
    notes:
      "Utilisateur bloqué sur MyID / Okta MFA lors de la connexion au portail. Statut Okta vérifié au N1, boucle MFA persistante après test en navigation privée. Contact 4-18-90. Escalade équipe globale authentification demandée.",
  },
  {
    id: "chaser-inc",
    label: "Relance — CHASER INC",
    badge: "CHASER",
    mode: "CHASER",
    includeGuided: true,
    notes:
      "Relance sur INC0123456 : l'utilisateur rappelle (4-77-10) car le lecteur réseau et le raccourci SJS.lnk sur WKST-PARK-088 ne fonctionnent toujours pas après le reset échoué. Vérifications déjà faites : net use et gpupdate. Merci de reprendre en charge sans redemander les étapes déjà effectuées.",
  },
];

const CATEGORIES: ServiceNowCategory[] = [
  "access",
  "check",
  "errormessage",
  "event",
  "hardware",
  "install",
  "performance",
  "remove",
  "repair",
  "security",
  "update",
];

const CONTACT_TYPES: ServiceNowContactType[] = [
  "phone",
  "email",
  "chat",
  "self-service",
  "walk_up",
  "shoulder_tap",
  "automation",
  "audits",
  "governance",
];

const CLOSE_CODES: ServiceNowCloseCode[] = [
  "Solved Remotely (Permanently)",
  "Solved Remotely (Work Around)",
  "Solved (Permanently)",
  "Solved (Work Around)",
  "Working as Designed",
  "Closed/Resolved by Caller",
  "Not Solved (Not Reproducible)",
];

const CODE_AREAS: ServiceNowCodeArea[] = [
  "software",
  "hardware",
  "security_related",
  "data",
  "validation",
  "component_issue",
  "capacity_related",
  "change_induced",
  "knowledge_training",
];

function CopyButton({
  text,
  label = "Copier",
  className = "",
}: {
  text: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard denial
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      disabled={!text}
      className={`inline-flex items-center gap-1.5 rounded-lg border border-slate-700/90 bg-slate-800/80 px-2.5 py-1 text-[11px] font-medium text-slate-200 transition hover:border-cyan-500/50 hover:text-cyan-200 disabled:opacity-40 ${className}`}
    >
      {copied ? (
        <>
          <Check className="h-3.5 w-3.5 text-emerald-400" />
          Copié
        </>
      ) : (
        <>
          <Copy className="h-3.5 w-3.5" />
          {label}
        </>
      )}
    </button>
  );
}

export function ServiceNowWorkspace({ prefill }: ServiceNowWorkspaceProps) {
  const [mapping, setMapping] = useState<MappingSummaryResponse | null>(null);
  const [isImportOpen, setIsImportOpen] = useState(false);

  const [mode, setMode] = useState<ServiceNowMode>("AUTO");
  const [includeGuided, setIncludeGuided] = useState(false);
  const [rawNotes, setRawNotes] = useState(PRESETS[2].notes);
  const [showAdvanced, setShowAdvanced] = useState(false);

  // Optional manual overrides
  const [callerId, setCallerId] = useState("");
  const [altContact, setAltContact] = useState("");
  const [machineName, setMachineName] = useState("");
  const [location, setLocation] = useState("");
  const [assignmentGroup, setAssignmentGroup] = useState("");
  const [cmdbCi, setCmdbCi] = useState("");
  const [category, setCategory] = useState<ServiceNowCategory | "">("");
  const [subcategory, setSubcategory] = useState("");
  const [impact, setImpact] = useState<string>("");
  const [urgency, setUrgency] = useState<string>("");
  const [contactType, setContactType] = useState<ServiceNowContactType>("phone");
  const [supportLevel, setSupportLevel] =
    useState<ServiceNowSupportLevel>("Level 1");
  const [region, setRegion] = useState<ServiceNowRegion>("EMEA");
  const [closeCode, setCloseCode] = useState<ServiceNowCloseCode | "">("");
  const [codeArea, setCodeArea] = useState<ServiceNowCodeArea | "">("");

  const [draft, setDraft] = useState<ServiceNowDraftResponse | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Inline sys_id quick-fix inputs keyed by `${section}:${name}`
  const [inlineSysIds, setInlineSysIds] = useState<Record<string, string>>({});
  const [savingSysIdKey, setSavingSysIdKey] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchServiceNowMapping()
      .then((data) => {
        if (active) setMapping(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de charger le mapping ServiceNow."
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!prefill) return;
    if (prefill.raw_notes) setRawNotes(prefill.raw_notes);
    if (prefill.assignment_group) setAssignmentGroup(prefill.assignment_group);
    if (prefill.cmdb_ci) setCmdbCi(prefill.cmdb_ci);
    setMode("AUTO");
  }, [prefill]);

  const subcategoryOptions = useMemo(() => {
    if (!mapping || !category) return [];
    return mapping.subcategories_by_category[category] ?? [];
  }, [mapping, category]);

  const buildPayload = (): ServiceNowDraftRequest => ({
    raw_notes: rawNotes,
    mode,
    include_guided_diagnostic: includeGuided,
    caller_id: callerId,
    u_email_recipient: callerId,
    u_machine_name: machineName,
    u_alternatecontactinfo: altContact,
    location,
    assignment_group: assignmentGroup,
    cmdb_ci: cmdbCi,
    category: category || null,
    subcategory,
    impact: impact ? Number(impact) : null,
    urgency: urgency ? Number(urgency) : null,
    contact_type: contactType,
    u_support_level: supportLevel,
    u_region: region,
    u_segment: mapping?.defaults?.u_segment ?? "",
    close_code: closeCode || null,
    u_code_area: codeArea || null,
  });

  const handleGenerate = async () => {
    setError(null);
    setIsGenerating(true);
    try {
      const response = await generateServiceNowDraft(buildPayload());
      setDraft(response);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Erreur lors de la génération du brouillon ServiceNow."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleApplyPreset = (preset: PresetScenario) => {
    setMode(preset.mode);
    setRawNotes(preset.notes);
    setIncludeGuided(Boolean(preset.includeGuided));
    setAssignmentGroup("");
    setCmdbCi("");
    setCategory("");
    setSubcategory("");
    setLocation("");
    setMachineName("");
    setAltContact("");
    setCloseCode("");
    setCodeArea("");
    setError(null);
  };

  const handleSaveInlineSysId = async (warn: MissingSysIdWarning) => {
    const key = `${warn.section}:${warn.name}`;
    const value = (inlineSysIds[key] || "").trim();
    if (!value) return;

    setSavingSysIdKey(key);
    setError(null);
    try {
      const updated = await updateServiceNowMappingEntry({
        section: warn.section,
        name: warn.name,
        sys_id: value,
      });
      setMapping(updated);
      setInlineSysIds((prev) => ({ ...prev, [key]: "" }));
      // Auto-regenerate draft so Polaris URL & g_form script pick up the newly saved sys_id immediately
      const refreshed = await generateServiceNowDraft(buildPayload());
      setDraft(refreshed);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Impossible d'enregistrer ce sys_id."
      );
    } finally {
      setSavingSysIdKey(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Top ServiceNow Instance & Mapping Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-[#0f172a]/85 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-cyan-400" />
            <span className="font-semibold text-slate-200">Instance cible :</span>
            <code className="rounded bg-slate-900 px-2 py-0.5 text-[11px] text-cyan-300">
              {mapping?.instance_url ?? "Chargement..."}
            </code>
          </div>
          {mapping && (
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${
                mapping.using_local_config
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-300"
              }`}
            >
              {mapping.using_local_config
                ? `Mapping local actif (${mapping.counts.assignment_groups} groupes · ${mapping.counts.cmdb_cis} CIs · ${mapping.counts.locations} sites)`
                : "Template exemple (importez vos sys_id)"}
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => setIsImportOpen(true)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20"
        >
          <Database className="h-3.5 w-3.5" />
          Importer depuis ServiceNow
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN: Raw Notes Input, Mode Selection, Overrides */}
        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-2xl border border-slate-800 bg-[#0f172a]/85 p-5 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Sparkles className="h-4 w-4 text-cyan-400" />
                Notes brutes technicien N1/N2
              </h2>
              <span className="text-[10px] uppercase tracking-wider text-slate-400">
                4 modes métier
              </span>
            </div>

            {/* Mode Pills */}
            <div className="mt-3 grid grid-cols-2 gap-1.5 sm:grid-cols-4">
              {(
                [
                  { id: "AUTO", label: "Auto" },
                  { id: "CLOSURE_N1", label: "Clôture N1" },
                  { id: "ESCALATION_N2", label: "Escalade N2" },
                  { id: "CHASER", label: "Relance INC" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setMode(m.id)}
                  className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
                    mode === m.id
                      ? "border-cyan-400 bg-cyan-500/20 text-cyan-100"
                      : "border-slate-700/80 bg-slate-900/60 text-slate-400 hover:border-slate-600 hover:text-slate-200"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {/* Quick Realistic Presets */}
            <div className="mt-3">
              <p className="mb-1.5 text-[11px] font-medium text-slate-400">
                Exemples rapides (synthétiques) :
              </p>
              <div className="flex flex-wrap gap-1.5">
                {PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => handleApplyPreset(preset)}
                    className="rounded-lg border border-slate-700/80 bg-slate-900/80 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-cyan-500/50 hover:text-cyan-200"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Raw Notes Textarea */}
            <div className="mt-4">
              <label
                htmlFor="sn-raw-notes"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Saisissez vos notes brutes (tél, Device ID, site, symptôme, actions faites, INC#)
              </label>
              <textarea
                id="sn-raw-notes"
                rows={6}
                value={rawNotes}
                onChange={(e) => setRawNotes(e.target.value)}
                placeholder="Ex: Caisse POS-1402-01 (LBR 1402), TPE HS après redémarrage, appelant joignable au 4-55-12..."
                className="w-full rounded-xl border border-slate-700/80 bg-slate-950/90 p-3 text-xs leading-relaxed text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
              />
              <p className="mt-1 text-[10px] text-slate-400">
                Règle anti-hallucination : en Clôture N1, seules les actions explicitement écrites
                ci-dessus apparaîtront dans les Close Notes.
              </p>
            </div>

            {/* Guided Diagnostic Toggle */}
            <label className="mt-3 flex cursor-pointer items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={includeGuided}
                onChange={(e) => setIncludeGuided(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
              />
              <Wrench className="h-3.5 w-3.5 text-amber-400" />
              <span>Inclure une checklist de diagnostic guidé N1 (Edge / net use / GPO / w32tm)</span>
            </label>

            {/* Collapsible ServiceNow Field Overrides */}
            <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50">
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                className="flex w-full items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-slate-300 hover:text-slate-100"
              >
                <span>Champs ServiceNow / Overrides manuels (optionnel)</span>
                {showAdvanced ? (
                  <ChevronUp className="h-4 w-4 text-slate-400" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-slate-400" />
                )}
              </button>

              {showAdvanced && (
                <div className="grid grid-cols-1 gap-3 border-t border-slate-800 p-3.5 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Caller ID / PERNR
                    </label>
                    <input
                      type="text"
                      value={callerId}
                      onChange={(e) => setCallerId(e.target.value)}
                      placeholder="Ex: PERNR ou sys_id"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Tél / Contact alternatif
                    </label>
                    <input
                      type="text"
                      value={altContact}
                      onChange={(e) => setAltContact(e.target.value)}
                      placeholder="Ex: 4-55-12"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Device ID (u_machine_name)
                    </label>
                    <input
                      type="text"
                      value={machineName}
                      onChange={(e) => setMachineName(e.target.value)}
                      placeholder="Ex: WKST-PARK-042"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Localisation (location)
                    </label>
                    <select
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto-détection</option>
                      {Object.keys(mapping?.locations ?? {}).map((loc) => (
                        <option key={loc} value={loc}>
                          {loc}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Groupe d&apos;escalade (assignment_group)
                    </label>
                    <select
                      value={assignmentGroup}
                      onChange={(e) => setAssignmentGroup(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto-routage</option>
                      {Object.keys(mapping?.assignment_groups ?? {}).map((grp) => (
                        <option key={grp} value={grp}>
                          {grp}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      CI (cmdb_ci)
                    </label>
                    <select
                      value={cmdbCi}
                      onChange={(e) => setCmdbCi(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto-détection</option>
                      {Object.keys(mapping?.cmdb_cis ?? {}).map((ci) => (
                        <option key={ci} value={ci}>
                          {ci}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Category
                    </label>
                    <select
                      value={category}
                      onChange={(e) => {
                        setCategory(e.target.value as ServiceNowCategory | "");
                        setSubcategory("");
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto</option>
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Subcategory
                    </label>
                    <select
                      value={subcategory}
                      onChange={(e) => setSubcategory(e.target.value)}
                      disabled={!category || subcategoryOptions.length === 0}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-50 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto</option>
                      {subcategoryOptions.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label} ({opt.value})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Impact (1-4)
                    </label>
                    <select
                      value={impact}
                      onChange={(e) => setImpact(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto</option>
                      <option value="1">1 - Enterprise</option>
                      <option value="2">2 - Single Segment</option>
                      <option value="3">3 - Multiple Users</option>
                      <option value="4">4 - Single User</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Urgency (1-4)
                    </label>
                    <select
                      value={urgency}
                      onChange={(e) => setUrgency(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      <option value="">Auto</option>
                      <option value="1">1 - Critical</option>
                      <option value="2">2 - High</option>
                      <option value="3">3 - Medium</option>
                      <option value="4">4 - Normal</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Contact Type
                    </label>
                    <select
                      value={contactType}
                      onChange={(e) =>
                        setContactType(e.target.value as ServiceNowContactType)
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
                    >
                      {CONTACT_TYPES.map((ct) => (
                        <option key={ct} value={ct}>
                          {ct}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Support Level / Region
                    </label>
                    <div className="grid grid-cols-2 gap-1.5">
                      <select
                        value={supportLevel}
                        onChange={(e) =>
                          setSupportLevel(e.target.value as ServiceNowSupportLevel)
                        }
                        className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                      >
                        <option value="Level 1">Level 1</option>
                        <option value="Level 2">Level 2</option>
                        <option value="Level 3">Level 3</option>
                        <option value="Other">Other</option>
                      </select>
                      <select
                        value={region}
                        onChange={(e) =>
                          setRegion(e.target.value as ServiceNowRegion)
                        }
                        className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                      >
                        <option value="EMEA">EMEA</option>
                        <option value="NA">NA</option>
                        <option value="APAC">APAC</option>
                        <option value="LATAM">LATAM</option>
                        <option value="JP">JP</option>
                      </select>
                    </div>
                  </div>
                  {mode === "CLOSURE_N1" && (
                    <>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Close Code
                        </label>
                        <select
                          value={closeCode}
                          onChange={(e) =>
                            setCloseCode(e.target.value as ServiceNowCloseCode | "")
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                        >
                          <option value="">Auto</option>
                          {CLOSE_CODES.map((cc) => (
                            <option key={cc} value={cc}>
                              {cc}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Code Area (u_code_area)
                        </label>
                        <select
                          value={codeArea}
                          onChange={(e) =>
                            setCodeArea(e.target.value as ServiceNowCodeArea | "")
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                        >
                          <option value="">Auto</option>
                          {CODE_AREAS.map((ca) => (
                            <option key={ca} value={ca}>
                              {ca}
                            </option>
                          ))}
                        </select>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={handleGenerate}
              disabled={isGenerating || rawNotes.trim().length < 10}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-600 to-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-cyan-950/50 transition hover:from-cyan-500 hover:to-indigo-500 disabled:opacity-50"
            >
              {isGenerating ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  Génération en cours...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Générer Ticket ServiceNow + Lien Polaris + Script g_form
                </>
              )}
            </button>
          </div>
        </div>

        {/* RIGHT COLUMN: Polaris Link, Missing sys_id Inline Editor, g_form Script, Ticket Content */}
        <div className="space-y-4 lg:col-span-7">
          {draft ? (
            <>
              {/* 1. Polaris Clickable URL Card */}
              <div className="rounded-2xl border border-cyan-500/30 bg-[#0f172a]/90 p-5 shadow-xl">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-bold text-cyan-200">
                      {draft.detected_mode}
                    </span>
                    {draft.existing_incident_number && (
                      <span className="rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1 font-mono text-[11px] font-bold text-amber-200">
                        {draft.existing_incident_number}
                      </span>
                    )}
                    <span className="rounded-lg border border-slate-700 bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-300">
                      Work Note : {draft.work_notes_language}
                    </span>
                    <span
                      className={`rounded-lg border px-2 py-1 font-mono text-[10px] ${
                        draft.url_truncated_long_fields
                          ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                          : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                      }`}
                    >
                      URL : {draft.url_length} / 1800 car.
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <CopyButton text={draft.polaris_url} label="Copier l'URL" />
                    <a
                      href={draft.polaris_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      {draft.detected_mode === "CHASER" &&
                      draft.existing_incident_number
                        ? `Ouvrir ${draft.existing_incident_number} dans ServiceNow`
                        : "Ouvrir nouveau ticket ServiceNow (Polaris)"}
                    </a>
                  </div>
                </div>

                {draft.url_truncated_long_fields && (
                  <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-[11px] text-amber-200">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    <p>
                      <strong>URL optimisée (&gt; 1 800 car. évité) :</strong> les champs longs (
                      <code>{draft.excluded_url_fields.join(", ")}</code>) ont été exclus de
                      l&apos;URL Polaris. Utilisez le bouton{" "}
                      <strong>« Copier le script console »</strong> ci-dessous pour les injecter
                      en 1 clic via <code>g_form</code>.
                    </p>
                  </div>
                )}

                {/* Key Resolved ITIL Metadata */}
                <div className="mt-4 grid grid-cols-2 gap-2.5 text-[11px] sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                    <p className="text-[10px] text-slate-400">Assignment Group</p>
                    <p className="mt-0.5 truncate font-mono font-semibold text-cyan-300">
                      {draft.fields.assignment_group || "—"}
                    </p>
                    {draft.resolved_sys_ids.assignment_group && (
                      <p className="truncate font-mono text-[9px] text-emerald-400">
                        sys_id: {draft.resolved_sys_ids.assignment_group}
                      </p>
                    )}
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                    <p className="text-[10px] text-slate-400">CMDB CI</p>
                    <p className="mt-0.5 truncate font-mono font-semibold text-emerald-300">
                      {draft.fields.cmdb_ci || "—"}
                    </p>
                    {draft.resolved_sys_ids.cmdb_ci && (
                      <p className="truncate font-mono text-[9px] text-emerald-400">
                        sys_id: {draft.resolved_sys_ids.cmdb_ci}
                      </p>
                    )}
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                    <p className="text-[10px] text-slate-400">Category / Subcategory</p>
                    <p className="mt-0.5 font-mono font-semibold text-slate-200">
                      {draft.fields.category} / {draft.fields.subcategory || "—"}
                    </p>
                    <p className="text-[10px] text-slate-400">
                      Impact {draft.fields.impact} · Urgency {draft.fields.urgency}
                    </p>
                  </div>
                </div>
              </div>

              {/* 2. Missing sys_id Warnings with Inline Quick Save */}
              {draft.missing_sys_ids.length > 0 && (
                <div className="rounded-2xl border border-amber-500/40 bg-amber-500/5 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold text-amber-200">
                    <AlertTriangle className="h-4 w-4 text-amber-400" />
                    <span>
                      {draft.missing_sys_ids.length} sys_id manquant(s) dans le mapping local
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-amber-200/80">
                    Renseignez le sys_id (32 caractères hex) directement ici pour mettre à jour{" "}
                    <code>config/servicenow_mapping.json</code> et régénérer automatiquement le
                    lien Polaris :
                  </p>
                  <div className="mt-3 space-y-2">
                    {draft.missing_sys_ids.map((warn) => {
                      const key = `${warn.section}:${warn.name}`;
                      return (
                        <div
                          key={key}
                          className="flex flex-wrap items-center gap-2 rounded-xl border border-amber-500/30 bg-slate-950/70 p-2.5"
                        >
                          <div className="min-w-[180px] flex-1">
                            <span className="font-mono text-[11px] font-semibold text-amber-300">
                              {warn.field}
                            </span>
                            <span className="mx-1.5 text-slate-500">→</span>
                            <span className="font-mono text-xs text-slate-100">
                              {warn.name}
                            </span>
                          </div>
                          <input
                            type="text"
                            value={inlineSysIds[key] ?? ""}
                            onChange={(e) =>
                              setInlineSysIds((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }))
                            }
                            placeholder="Coller sys_id (32 hex)..."
                            className="w-56 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-[11px] text-slate-100 placeholder-slate-500 focus:border-amber-400 focus:outline-none"
                          />
                          <button
                            type="button"
                            onClick={() => handleSaveInlineSysId(warn)}
                            disabled={
                              savingSysIdKey === key || !(inlineSysIds[key] || "").trim()
                            }
                            className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-40"
                          >
                            <Save className="h-3 w-3" />
                            {savingSysIdKey === key ? "..." : "Enregistrer"}
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* 3. Shadow-DOM Polaris g_form Auto-Fill Script */}
              <div className="rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                      <Code2 className="h-4 w-4 text-indigo-400" />
                      Script console d&apos;auto-remplissage{" "}
                      <code className="text-indigo-300">g_form</code> (Polaris Shadow-DOM)
                    </h3>
                    <p className="mt-0.5 flex items-center gap-1 text-[10px] text-emerald-300">
                      <Lock className="h-3 w-3" />
                      Aucun auto-save / submit · Aucun token de session · Validation manuelle
                      obligatoire
                    </p>
                  </div>
                  <CopyButton
                    text={draft.gform_script}
                    label="Copier le script console"
                    className="border-indigo-500/40 bg-indigo-500/15 text-indigo-100 hover:bg-indigo-500/25"
                  />
                </div>
                <pre className="mt-3 max-h-52 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
                  {draft.gform_script}
                </pre>
              </div>

              {/* 4. Structured Content Cards */}
              <div className="space-y-3">
                {/* Short Description EN */}
                <div className="rounded-2xl border border-slate-800 bg-[#0f172a]/85 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-200">
                      Short Description (EN)
                    </span>
                    <CopyButton text={draft.short_description_en} />
                  </div>
                  <p className="mt-2 rounded-lg border border-slate-800 bg-slate-950/90 px-3 py-2 font-mono text-xs text-cyan-200">
                    {draft.short_description_en}
                  </p>
                </div>

                {/* Structured Description FR */}
                <div className="rounded-2xl border border-slate-800 bg-[#0f172a]/85 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                      <FileText className="h-3.5 w-3.5 text-cyan-400" />
                      Description structurée (FR)
                    </span>
                    <CopyButton text={draft.structured_ticket_fr} />
                  </div>
                  <pre className="mt-2 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/90 p-3 font-sans text-xs leading-relaxed text-slate-200">
                    {draft.structured_ticket_fr}
                  </pre>
                </div>

                {/* Work Notes */}
                <div className="rounded-2xl border border-slate-800 bg-[#0f172a]/85 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-200">
                      Work Note ({draft.work_notes_language})
                    </span>
                    <CopyButton text={draft.work_notes} />
                  </div>
                  <pre className="mt-2 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/90 p-3 font-sans text-xs leading-relaxed text-slate-200">
                    {draft.work_notes}
                  </pre>
                </div>

                {/* Closure N1 Block */}
                {draft.detected_mode === "CLOSURE_N1" && (
                  <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <ClipboardCheck className="h-4 w-4 text-emerald-400" />
                        <span className="text-xs font-semibold text-emerald-200">
                          Clôture N1 — Close Notes (EN)
                        </span>
                        {draft.fields.close_code && (
                          <span className="rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-200">
                            {draft.fields.close_code}
                          </span>
                        )}
                        {draft.fields.u_code_area && (
                          <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                            {draft.fields.u_code_area}
                          </span>
                        )}
                      </div>
                      <CopyButton text={draft.close_notes_en} />
                    </div>
                    <p className="mt-2 rounded-xl border border-emerald-500/20 bg-slate-950/80 p-3 text-xs leading-relaxed text-emerald-100">
                      {draft.close_notes_en}
                    </p>
                  </div>
                )}

                {/* Guided N1 Diagnostic Checklist */}
                {draft.guided_diagnostic_steps.length > 0 && (
                  <div className="rounded-2xl border border-amber-500/30 bg-[#0f172a]/85 p-4">
                    <h3 className="flex items-center gap-2 text-xs font-semibold text-amber-200">
                      <Wrench className="h-4 w-4 text-amber-400" />
                      Checklist Diagnostic Guidé N1 (avant escalade)
                    </h3>
                    <div className="mt-2.5 space-y-2">
                      {draft.guided_diagnostic_steps.map((step) => (
                        <div
                          key={step.title}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/80 p-2.5"
                        >
                          <div>
                            <p className="text-xs font-semibold text-slate-100">
                              {step.title}
                            </p>
                            <p className="text-[11px] text-slate-400">{step.purpose}</p>
                            <code className="mt-1 inline-block rounded bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-amber-300">
                              {step.command_or_action}
                            </code>
                          </div>
                          <CopyButton text={step.command_or_action} label="Copier cmd" />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="flex min-h-[480px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#0f172a]/50 p-10 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
                <ExternalLink className="h-7 w-7" />
              </div>
              <h3 className="mt-4 text-base font-semibold text-slate-100">
                Générateur ServiceNow Polaris &amp; Script g_form
              </h3>
              <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-400">
                Collez vos notes brutes à gauche (ou choisissez un scénario Clôture N1, Escalade N2
                ou Relance CHASER) pour obtenir instantanément le lien Polaris pré-rempli, le
                script Shadow-DOM <code>g_form</code> et les notes prêtes à coller.
              </p>
            </div>
          )}
        </div>
      </div>

      <ServiceNowImportModal
        isOpen={isImportOpen}
        mapping={mapping}
        onClose={() => setIsImportOpen(false)}
        onMappingUpdated={(next) => {
          setMapping(next);
          if (draft) {
            generateServiceNowDraft(buildPayload())
              .then(setDraft)
              .catch(() => {});
          }
        }}
      />
    </div>
  );
}
