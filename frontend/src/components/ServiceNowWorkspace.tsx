"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Copy,
  Database,
  Eraser,
  ExternalLink,
  Globe,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Sparkles,
  Wrench,
} from "lucide-react";
import {
  fetchServiceNowMapping,
  generateServiceNowDraft,
  updateServiceNowMappingEntry,
} from "@/lib/api";
import {
  buildLivePolarisUrl,
  MAX_POLARIS_URL_LENGTH,
  resolveTicketLanguage,
} from "@/lib/polarisUrl";
import type {
  MappingSection,
  MappingSummaryResponse,
  ServiceNowCategory,
  ServiceNowCloseCode,
  ServiceNowCodeArea,
  ServiceNowContactType,
  ServiceNowDraftRequest,
  ServiceNowDraftResponse,
  ServiceNowIncidentFields,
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
  notes: string;
}

const PRESETS: PresetScenario[] = [
  {
    id: "closure-cleanmgr",
    label: "PC lent (Clôture N1)",
    notes:
      "Poste WKST-PARK-042 très lent signalé par utilisateur au 4-55-12. Actions réalisées : nettoyage disque via cleanmgr et vérification intégrité image Windows via DISM. Redémarrage effectué, performances revenues à la normale, confirmé avec l'utilisateur. Résolu N1.",
  },
  {
    id: "closure-sap",
    label: "SAP reset MDP (Clôture N1)",
    notes:
      "Problème con sap reset mdp compte debloque USER SAP S900152 80000153 900213",
  },
  {
    id: "escalation-tpe",
    label: "TPE brouillon brut",
    notes:
      "NORTH PAVILION TPE BLANC AVEC LES TABLETTE DE PAYEMENT LES TICKET SORTE A MOITIE ET TOUTES LES ECRITURES QUI SONT EFFACES ID CLAIRE DUPONT NUM TEL +33 6 12 34 56 78 / 50099 ID TPE 900297 NUM TERMIANL 9628 ID DEVICE TABLETTE 900607",
  },
  {
    id: "closure-monetique",
    label: "Monétique (Clôture N1)",
    notes:
      "Tél +33 1 00 00 00 00\nID 80000101\nNOTE PAS CLOTURE APRES PAYEMENT\nLBR 90520\nNUM TRANSACTION 99004579\nMONTANT 155\nPAYEMENT ACCEPTE\nRESOLU",
  },
  {
    id: "escalation-sonde",
    label: "Sonde CHEF (Escalade)",
    notes:
      "Sonde de la Tablette CHEF ne se synchronise plus\nDevice du thermométre: 900358\nDevice ID de la tablette: pas de Device\nTél: +33 1 00 00 00 00 / 4 27 91\nLocation: Bistro Central / cuisine",
  },
  {
    id: "chaser-myid",
    label: "Relance MyID (Global EN)",
    notes:
      "Staff Portal connexion impossible\nINC0100002\nPas accès à MyID, compte annuaire actif et Okta ACTIVE / Unlocked, Eligible for Password Reset with Forgot Password? No\nPERNR 80000103\nUID ALEXM001",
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
  "validation",
  "security_related",
  "data",
  "component_issue",
  "change_induced",
  "capacity_related",
  "knowledge_training",
];

const IMPACT_LABELS: Record<number, string> = {
  1: "1 - Enterprise",
  2: "2 - Single Segment",
  3: "3 - Multiple Users",
  4: "4 - Single User",
};

const URGENCY_LABELS: Record<number, string> = {
  1: "1 - Critical",
  2: "2 - High",
  3: "3 - Medium",
  4: "4 - Normal",
};

function modeBadgeMeta(mode: ServiceNowDraftResponse["detected_mode"]): {
  label: string;
  classes: string;
} {
  switch (mode) {
    case "CLOSURE_N1":
      return {
        label: "Clôture N1",
        classes: "border-emerald-500/40 bg-emerald-500/15 text-emerald-200",
      };
    case "CHASER":
      return {
        label: "Relance (CHASER)",
        classes: "border-amber-500/40 bg-amber-500/15 text-amber-200",
      };
    case "GUIDED_DIAGNOSTIC":
      return {
        label: "Diagnostic N1",
        classes: "border-purple-500/40 bg-purple-500/15 text-purple-200",
      };
    default:
      return {
        label: "Escalade N2",
        classes: "border-cyan-500/40 bg-cyan-500/15 text-cyan-200",
      };
  }
}

export function ServiceNowWorkspace({ prefill }: ServiceNowWorkspaceProps) {
  const [mapping, setMapping] = useState<MappingSummaryResponse | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  // Left-column raw quick draft
  const [rawNotes, setRawNotes] = useState<string>("");
  const [requestedMode, setRequestedMode] = useState<ServiceNowMode>("AUTO");

  // Advanced defaults (folded inside bottom accordion)
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [includeGuided, setIncludeGuided] = useState(false);
  const [defaultRegion, setDefaultRegion] = useState<ServiceNowRegion>("EMEA");
  const [defaultSegment, setDefaultSegment] = useState("");
  const [defaultSupportLevel, setDefaultSupportLevel] =
    useState<ServiceNowSupportLevel>("Level 1");
  const [defaultContactType, setDefaultContactType] = useState<ServiceNowContactType>("phone");

  // Draft result + live editable state (drives real-time Polaris URL)
  const [draft, setDraft] = useState<ServiceNowDraftResponse | null>(null);
  const [editFields, setEditFields] = useState<ServiceNowIncidentFields | null>(null);
  const [activeMode, setActiveMode] = useState<
    "CLOSURE_N1" | "ESCALATION_N2" | "CHASER" | "GUIDED_DIAGNOSTIC"
  >("ESCALATION_N2");
  const [activeLanguage, setActiveLanguage] = useState<"fr" | "en">("fr");

  const [loading, setLoading] = useState(false);
  const [switchingLang, setSwitchingLang] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Inline missing sys_id quick-save state
  const [inlineSysIds, setInlineSysIds] = useState<Record<string, string>>({});
  const [savingInlineKey, setSavingInlineKey] = useState<string | null>(null);

  useEffect(() => {
    fetchServiceNowMapping()
      .then((summary) => {
        setMapping(summary);
        if (summary.defaults.u_segment) setDefaultSegment(summary.defaults.u_segment);
        if (summary.defaults.u_region) {
          setDefaultRegion(summary.defaults.u_region as ServiceNowRegion);
        }
        if (summary.defaults.u_support_level) {
          setDefaultSupportLevel(summary.defaults.u_support_level as ServiceNowSupportLevel);
        }
        if (summary.defaults.contact_type) {
          setDefaultContactType(summary.defaults.contact_type as ServiceNowContactType);
        }
      })
      .catch(() => {
        /* Handled gracefully on submit */
      });
  }, []);

  const runAnalysis = useCallback(
    async (
      notesOverride?: string,
      overrides?: Partial<ServiceNowDraftRequest>,
      isLangSwitch = false
    ) => {
      const targetNotes = (notesOverride ?? rawNotes).trim();
      if (targetNotes.length < 10) {
        setError("Collez au moins quelques mots de notes brutes (10 caractères minimum).");
        return;
      }

      if (isLangSwitch) {
        setSwitchingLang(true);
      } else {
        setLoading(true);
      }
      setError(null);

      try {
        const payload: ServiceNowDraftRequest = {
          raw_notes: targetNotes,
          mode: overrides?.mode ?? requestedMode,
          include_guided_diagnostic: overrides?.include_guided_diagnostic ?? includeGuided,
          caller_id: overrides?.caller_id ?? "",
          u_email_recipient: overrides?.u_email_recipient ?? "",
          u_machine_name: overrides?.u_machine_name ?? "",
          u_alternatecontactinfo: overrides?.u_alternatecontactinfo ?? "",
          location: overrides?.location ?? "",
          assignment_group: overrides?.assignment_group ?? "",
          cmdb_ci: overrides?.cmdb_ci ?? "",
          category: overrides?.category ?? null,
          subcategory: overrides?.subcategory ?? "",
          impact: overrides?.impact ?? null,
          urgency: overrides?.urgency ?? null,
          contact_type: overrides?.contact_type ?? defaultContactType,
          u_support_level: overrides?.u_support_level ?? defaultSupportLevel,
          u_region: overrides?.u_region ?? defaultRegion,
          u_segment: overrides?.u_segment ?? defaultSegment,
          close_code: overrides?.close_code ?? null,
          u_code_area: overrides?.u_code_area ?? null,
        };

        const res = await generateServiceNowDraft(payload);
        setDraft(res);
        setEditFields(res.fields);
        setActiveMode(res.detected_mode);
        setActiveLanguage(res.ticket_language);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Échec de l'analyse ServiceNow.");
      } finally {
        setLoading(false);
        setSwitchingLang(false);
      }
    },
    [
      rawNotes,
      requestedMode,
      includeGuided,
      defaultContactType,
      defaultSupportLevel,
      defaultRegion,
      defaultSegment,
    ]
  );

  // Seamless handoff from Triage tab
  useEffect(() => {
    if (prefill?.raw_notes) {
      setRawNotes(prefill.raw_notes);
      setRequestedMode("AUTO");
      void runAnalysis(prefill.raw_notes, {
        assignment_group: prefill.assignment_group ?? "",
        cmdb_ci: prefill.cmdb_ci ?? "",
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill]);

  const groupNames = useMemo(
    () => Object.keys(mapping?.assignment_groups ?? {}).sort(),
    [mapping]
  );
  const ciNames = useMemo(() => Object.keys(mapping?.cmdb_cis ?? {}).sort(), [mapping]);
  const locationNames = useMemo(() => Object.keys(mapping?.locations ?? {}).sort(), [mapping]);

  const activeCategory = editFields?.category ?? "repair";
  const subcategoryOptions = useMemo(
    () => mapping?.subcategories_by_category[activeCategory] ?? [],
    [mapping, activeCategory]
  );

  // Real-time client-side Polaris URL (recomputed instantly on every field edit)
  const liveUrlState = useMemo(() => {
    if (!draft || !editFields) return null;
    return buildLivePolarisUrl({
      instanceUrl: draft.instance_url,
      mode: activeMode,
      existingIncidentNumber: draft.existing_incident_number,
      fields: editFields,
      mapping,
      fallbackSysIds: draft.resolved_sys_ids,
      maxLength: draft.max_url_length || MAX_POLARIS_URL_LENGTH,
    });
  }, [draft, editFields, activeMode, mapping]);

  const updateField = <K extends keyof ServiceNowIncidentFields>(
    key: K,
    value: ServiceNowIncidentFields[K]
  ) => {
    setEditFields((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  // Strict language rule: switching assignment_group across local <-> global immediately regenerates prose
  const handleAssignmentGroupChange = (newGroup: string) => {
    if (!editFields) return;
    const nextLang = resolveTicketLanguage(newGroup);
    updateField("assignment_group", newGroup);

    if (nextLang !== activeLanguage && rawNotes.trim().length >= 10) {
      setActiveLanguage(nextLang);
      void runAnalysis(
        rawNotes,
        {
          mode: activeMode,
          assignment_group: newGroup,
          cmdb_ci: editFields.cmdb_ci,
          category: editFields.category,
          subcategory: editFields.subcategory,
          location: editFields.location,
          u_machine_name: editFields.u_machine_name,
          u_alternatecontactinfo: editFields.u_alternatecontactinfo,
          impact: editFields.impact,
          urgency: editFields.urgency,
          close_code: editFields.close_code,
          u_code_area: editFields.u_code_area,
        },
        true
      );
    }
  };

  const handleCategoryChange = (newCat: ServiceNowCategory) => {
    if (!editFields) return;
    const options = mapping?.subcategories_by_category[newCat] ?? [];
    const currentValid = options.some((o) => o.value === editFields.subcategory);
    setEditFields({
      ...editFields,
      category: newCat,
      subcategory: currentValid ? editFields.subcategory : options[0]?.value ?? "",
    });
  };

  const handleClear = () => {
    setRawNotes("");
    setDraft(null);
    setEditFields(null);
    setRequestedMode("AUTO");
    setError(null);
  };

  const handleCopy = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((curr) => (curr === key ? null : curr)), 1800);
    } catch {
      /* Clipboard unavailable */
    }
  };

  const handleSaveInlineSysId = async (
    section: MappingSection,
    name: string,
    fieldKey: string
  ) => {
    const val = (inlineSysIds[fieldKey] || "").trim();
    if (!val) return;
    setSavingInlineKey(fieldKey);
    try {
      const updated = await updateServiceNowMappingEntry({ section, name, sys_id: val });
      setMapping(updated);
      setInlineSysIds((prev) => ({ ...prev, [fieldKey]: "" }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Échec de l'enregistrement du sys_id.");
    } finally {
      setSavingInlineKey(null);
    }
  };

  const parsedChips = useMemo(() => {
    if (!draft) return [];
    const p = draft.parsed_fields;
    const items: Array<[string, string]> = [
      ["Demandeur", p.caller_name],
      ["ID / PERNR", p.cm_id],
      ["Compte SAP", p.sap_user],
      ["UID", p.uid],
      ["Tél", p.phone],
      ["Site", p.site],
      ["Zone", p.zone],
      ["TPE", p.tpe_id],
      ["Terminal", p.terminal_number],
      ["Tablette", p.tablet_id],
      ["Sonde", p.probe_id],
      ["Transaction", p.transaction_ref],
      ["Incident", p.incident_number ?? ""],
    ];
    return items.filter(([, val]) => Boolean(val));
  }, [draft]);

  const badge = modeBadgeMeta(activeMode);
  const currentUrl = liveUrlState?.url ?? draft?.polaris_url ?? "";
  const currentNavToUrl = liveUrlState?.navToUrl ?? draft?.nav_to_url ?? "";
  const currentUrlLen = liveUrlState?.length ?? draft?.url_length ?? 0;
  const currentTruncated = liveUrlState?.truncated ?? draft?.url_truncated_long_fields ?? false;
  const currentMissingRefs = liveUrlState?.missingRefs ?? [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* LEFT COLUMN — Brouillon rapide */}
        <section className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-xl xl:col-span-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Brouillon rapide</h2>
              <p className="text-xs text-slate-400">
                Collez vos notes d&apos;appel en vrac — tri, correction et langue FR/EN automatiques.
              </p>
            </div>
            <span className="hidden rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[10px] text-slate-400 sm:inline">
              Ctrl + Entrée
            </span>
          </div>

          <textarea
            value={rawNotes}
            onChange={(e) => setRawNotes(e.target.value)}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                e.preventDefault();
                void runAnalysis();
              }
            }}
            rows={12}
            placeholder={
              "Exemples de notes prises à la volée :\n" +
              "• Tél : 06 XX XX XX XX / 4-55-12 | ID : 80000101\n" +
              "• Site : North Pavilion | Device / TPE : 900297 | Terminal #9628\n" +
              "• Problème : tickets imprimés à moitié et écritures effacées\n" +
              "• Actions faites : cleanmgr, DISM, redémarrage -> Résolu N1\n" +
              "• Ou collez un INC0100002 / extrait annuaire Okta pour une relance CHASER"
            }
            className="mt-3 w-full flex-1 resize-y rounded-xl border border-slate-700 bg-slate-950/90 p-3.5 text-sm leading-relaxed text-slate-100 placeholder-slate-500 focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400/40"
          />

          {/* Compact Mode Override Pills */}
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium text-slate-400">Mode :</span>
            {(
              [
                ["AUTO", "Auto"],
                ["CLOSURE_N1", "Clôture N1"],
                ["ESCALATION_N2", "Escalade N2"],
                ["CHASER", "Relance"],
              ] as const
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => setRequestedMode(m)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
                  requestedMode === m
                    ? "border border-cyan-500/50 bg-cyan-500/20 text-cyan-200"
                    : "border border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {error && (
            <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Primary Action + 1-Click Clear */}
          <div className="mt-4 flex items-center gap-2.5">
            <button
              type="button"
              disabled={loading}
              onClick={() => void runAnalysis()}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-cyan-500 px-4 py-3 text-sm font-semibold text-slate-950 shadow-lg shadow-cyan-500/20 transition hover:bg-cyan-400 disabled:opacity-60"
            >
              {loading ? (
                <RefreshCw className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {loading
                ? "Analyse et correction..."
                : "Analyser, corriger et préparer le ticket"}
            </button>
            <button
              type="button"
              onClick={handleClear}
              title="Effacer pour enchaîner l'appel suivant"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-3 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:bg-slate-800 hover:text-white"
            >
              <Eraser className="h-4 w-4" />
              Effacer
            </button>
          </div>

          {/* Discreet Example Chips */}
          <div className="mt-4 border-t border-slate-800/80 pt-3">
            <p className="mb-2 text-[11px] text-slate-500">Exemples rapides :</p>
            <div className="flex flex-wrap gap-1.5">
              {PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => {
                    setRawNotes(preset.notes);
                    setRequestedMode("AUTO");
                    void runAnalysis(preset.notes, { mode: "AUTO" });
                  }}
                  className="rounded-full border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-[11px] text-slate-400 transition hover:border-cyan-500/40 hover:text-cyan-200"
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* RIGHT COLUMN — Ticket prêt pour ServiceNow */}
        <section className="space-y-4 xl:col-span-7">
          {!draft || !editFields ? (
            <div className="flex min-h-[420px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
                <ExternalLink className="h-6 w-6" />
              </div>
              <h3 className="mt-4 text-base font-semibold text-slate-100">
                Ticket prêt pour ServiceNow
              </h3>
              <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
                Collez vos notes brutes à gauche et appuyez sur{" "}
                <span className="font-mono text-slate-200">Ctrl + Entrée</span>. L&apos;assistant
                trie les informations, corrige l&apos;orthographe, applique automatiquement la
                langue (FR pour les équipes locales, EN pour les équipes Global) et génère le lien
                direct ServiceNow.
              </p>
              <button
                type="button"
                onClick={() => setImportOpen(true)}
                className="mt-5 inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-400 hover:border-slate-700 hover:text-slate-200"
              >
                <Database className="h-3.5 w-3.5" />
                Gérer le mapping local ({mapping?.counts.assignment_groups ?? 0} groupes,{" "}
                {mapping?.counts.cmdb_cis ?? 0} CI)
              </button>
            </div>
          ) : (
            <>
              {/* TOP PRIORITY ACTION BANNER */}
              <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-emerald-500/12 via-slate-900/90 to-cyan-500/10 p-5 shadow-xl">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badge.classes}`}
                    >
                      Mode : {badge.label}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                        activeLanguage === "en"
                          ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-200"
                          : "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                      }`}
                    >
                      <Globe className="h-3 w-3" />
                      {activeLanguage === "en" ? "Langue : EN (Global)" : "Langue : FR"}
                    </span>
                    {editFields.assignment_group && (
                      <span className="rounded-full border border-slate-700 bg-slate-950/80 px-2.5 py-0.5 font-mono text-[11px] text-slate-200">
                        {editFields.assignment_group}
                      </span>
                    )}
                    {editFields.cmdb_ci && (
                      <span className="rounded-full border border-slate-700 bg-slate-950/80 px-2.5 py-0.5 font-mono text-[11px] text-cyan-200">
                        {editFields.cmdb_ci}
                      </span>
                    )}
                    <span className="rounded-full border border-slate-700 bg-slate-950/80 px-2.5 py-0.5 text-[11px] text-slate-300">
                      Impact {editFields.impact} / Urgence {editFields.urgency}
                    </span>
                  </div>

                  {switchingLang && (
                    <span className="inline-flex items-center gap-1.5 text-[11px] text-cyan-300">
                      <RefreshCw className="h-3 w-3 animate-spin" />
                      Adaptation langue...
                    </span>
                  )}
                </div>

                {/* Big 1-Click Primary CTA */}
                <div className="mt-4 flex flex-wrap items-center gap-2.5">
                  <a
                    href={currentUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3.5 text-sm font-bold text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:bg-emerald-400"
                  >
                    <ExternalLink className="h-4 w-4" />
                    {activeMode === "CHASER" && draft.existing_incident_number
                      ? `Ouvrir l'${draft.existing_incident_number} dans ServiceNow`
                      : "Ouvrir le ticket pré-rempli dans ServiceNow"}
                  </a>

                  {activeMode === "CHASER" && editFields.work_notes && (
                    <button
                      type="button"
                      onClick={() => void handleCopy("hero-chaser-wn", editFields.work_notes)}
                      className="inline-flex items-center gap-2 rounded-xl border border-amber-500/50 bg-amber-500/20 px-4 py-3.5 text-sm font-semibold text-amber-100 transition hover:bg-amber-500/30"
                    >
                      {copiedKey === "hero-chaser-wn" ? (
                        <Check className="h-4 w-4 text-emerald-300" />
                      ) : (
                        <Copy className="h-4 w-4" />
                      )}
                      {copiedKey === "hero-chaser-wn"
                        ? "Note copiée !"
                        : "Copier la note de relance"}
                    </button>
                  )}
                </div>

                {currentTruncated && (
                  <p className="mt-2.5 text-[11px] text-amber-200">
                    Description légèrement raccourcie dans le lien ({currentUrlLen}/
                    {draft.max_url_length} car.) — version intégrale copiable ci-dessous.
                  </p>
                )}

                {/* Inline warning ONLY if a sys_id is missing */}
                {currentMissingRefs.length > 0 && (
                  <div className="mt-3 space-y-2 rounded-xl border border-amber-500/35 bg-amber-500/10 p-3">
                    <div className="flex items-center gap-2 text-xs font-semibold text-amber-200">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>
                        {currentMissingRefs.length} sys_id manquant(s) dans votre mapping local :
                      </span>
                    </div>
                    {currentMissingRefs.map((ref) => {
                      const key = `${ref.section}:${ref.name}`;
                      return (
                        <div key={key} className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-mono text-amber-100">
                            {ref.field}: {ref.name}
                          </span>
                          <input
                            type="text"
                            value={inlineSysIds[key] || ""}
                            onChange={(e) =>
                              setInlineSysIds((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            placeholder="Coller le sys_id (32 car.)"
                            className="w-56 rounded-lg border border-amber-500/40 bg-slate-950 px-2.5 py-1 font-mono text-[11px] text-slate-100"
                          />
                          <button
                            type="button"
                            disabled={savingInlineKey === key}
                            onClick={() => void handleSaveInlineSysId(ref.section, ref.name, key)}
                            className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
                          >
                            <Save className="h-3 w-3" />
                            Enregistrer
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* CARD 1 — Champs de routage & entités triées (live editable -> instant Polaris URL update) */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Champs de routage (mise à jour du lien en temps réel)
                  </h3>
                  <span className="text-[11px] text-slate-500">
                    {draft.refinement_source === "llm"
                      ? "Reformulation Ollama active"
                      : "Tri & correction automatique"}
                  </span>
                </div>

                {/* Sorted extracted chips */}
                {parsedChips.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-b border-slate-800/80 pb-3">
                    {parsedChips.map(([label, val]) => (
                      <span
                        key={label}
                        className="rounded-md border border-slate-800 bg-slate-950/90 px-2 py-0.5 text-[11px] text-slate-300"
                      >
                        <span className="text-slate-500">{label} :</span>{" "}
                        <span className="font-medium text-slate-100">{val}</span>
                      </span>
                    ))}
                  </div>
                )}

                <div className="mt-3.5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Groupe d&apos;assignation
                    </label>
                    <select
                      value={editFields.assignment_group}
                      onChange={(e) => handleAssignmentGroupChange(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    >
                      {editFields.assignment_group &&
                        !groupNames.includes(editFields.assignment_group) && (
                          <option value={editFields.assignment_group}>
                            {editFields.assignment_group}
                          </option>
                        )}
                      {groupNames.map((g) => (
                        <option key={g} value={g}>
                          {g}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Configuration Item (CI)
                    </label>
                    <select
                      value={editFields.cmdb_ci}
                      onChange={(e) => updateField("cmdb_ci", e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    >
                      {editFields.cmdb_ci && !ciNames.includes(editFields.cmdb_ci) && (
                        <option value={editFields.cmdb_ci}>{editFields.cmdb_ci}</option>
                      )}
                      {ciNames.map((ci) => (
                        <option key={ci} value={ci}>
                          {ci}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Localisation
                    </label>
                    <select
                      value={editFields.location}
                      onChange={(e) => updateField("location", e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    >
                      <option value="">Aucune</option>
                      {editFields.location && !locationNames.includes(editFields.location) && (
                        <option value={editFields.location}>{editFields.location}</option>
                      )}
                      {locationNames.map((loc) => (
                        <option key={loc} value={loc}>
                          {loc}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Catégorie
                    </label>
                    <select
                      value={editFields.category}
                      onChange={(e) => handleCategoryChange(e.target.value as ServiceNowCategory)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    >
                      {CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Sous-catégorie
                    </label>
                    {subcategoryOptions.length > 0 ? (
                      <select
                        value={editFields.subcategory}
                        onChange={(e) => updateField("subcategory", e.target.value)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                      >
                        {editFields.subcategory &&
                          !subcategoryOptions.some((s) => s.value === editFields.subcategory) && (
                            <option value={editFields.subcategory}>{editFields.subcategory}</option>
                          )}
                        {subcategoryOptions.map((s) => (
                          <option key={s.value} value={s.value}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type="text"
                        value={editFields.subcategory}
                        onChange={(e) => updateField("subcategory", e.target.value)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100"
                      />
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Impact
                      </label>
                      <select
                        value={editFields.impact}
                        onChange={(e) => updateField("impact", Number(e.target.value))}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-slate-100"
                      >
                        {[1, 2, 3, 4].map((v) => (
                          <option key={v} value={v}>
                            {IMPACT_LABELS[v]}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Urgence
                      </label>
                      <select
                        value={editFields.urgency}
                        onChange={(e) => updateField("urgency", Number(e.target.value))}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-slate-100"
                      >
                        {[1, 2, 3, 4].map((v) => (
                          <option key={v} value={v}>
                            {URGENCY_LABELS[v]}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Contact / Tél
                    </label>
                    <input
                      type="text"
                      value={editFields.u_alternatecontactinfo}
                      onChange={(e) => updateField("u_alternatecontactinfo", e.target.value)}
                      placeholder="06 XX XX XX XX / 4-55-12"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Machine / Device ID
                    </label>
                    <input
                      type="text"
                      value={editFields.u_machine_name}
                      onChange={(e) => updateField("u_machine_name", e.target.value)}
                      placeholder="WKST-... / 900297"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 font-mono text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
                    />
                  </div>

                  {activeMode === "CLOSURE_N1" && (
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Close Code
                      </label>
                      <select
                        value={editFields.close_code ?? ""}
                        onChange={(e) =>
                          updateField(
                            "close_code",
                            (e.target.value || null) as ServiceNowCloseCode | null
                          )
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-100"
                      >
                        {CLOSE_CODES.map((cc) => (
                          <option key={cc} value={cc}>
                            {cc}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>
              </div>

              {/* CARD 2 — Textes corrigés & formatés (live editable + individual copy) */}
              <div className="space-y-3.5 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-lg">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Textes corrigés &amp; formatés (
                    {activeLanguage === "en" ? "English — Global" : "Français"})
                  </h3>
                  <span className="text-[11px] text-slate-500">
                    Modifiable en direct avant ouverture
                  </span>
                </div>

                {/* Short Description */}
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="text-[11px] font-semibold text-slate-400">
                      Short Description
                    </label>
                    <button
                      type="button"
                      onClick={() => void handleCopy("short-desc", editFields.short_description)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
                    >
                      {copiedKey === "short-desc" ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {copiedKey === "short-desc" ? "Copié" : "Copier"}
                    </button>
                  </div>
                  <input
                    type="text"
                    value={editFields.short_description}
                    onChange={(e) => updateField("short_description", e.target.value)}
                    maxLength={160}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-medium text-slate-100 focus:border-cyan-400 focus:outline-none"
                  />
                </div>

                {/* Description */}
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="text-[11px] font-semibold text-slate-400">Description</label>
                    <button
                      type="button"
                      onClick={() => void handleCopy("description", editFields.description)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
                    >
                      {copiedKey === "description" ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {copiedKey === "description" ? "Copié" : "Copier"}
                    </button>
                  </div>
                  <textarea
                    value={editFields.description}
                    onChange={(e) => updateField("description", e.target.value)}
                    rows={8}
                    className="w-full resize-y rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs leading-relaxed text-slate-200 focus:border-cyan-400 focus:outline-none"
                  />
                </div>

                {/* Close Notes (CLOSURE_N1) OR Work Notes (ESCALATION_N2 / CHASER) */}
                {activeMode === "CLOSURE_N1" ? (
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-semibold text-emerald-300">
                        Close Notes
                      </label>
                      <button
                        type="button"
                        onClick={() => void handleCopy("close-notes", editFields.close_notes)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 hover:border-emerald-500/40 hover:text-emerald-200"
                      >
                        {copiedKey === "close-notes" ? (
                          <Check className="h-3 w-3 text-emerald-400" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        {copiedKey === "close-notes" ? "Copié" : "Copier"}
                      </button>
                    </div>
                    <textarea
                      value={editFields.close_notes}
                      onChange={(e) => updateField("close_notes", e.target.value)}
                      rows={4}
                      className="w-full resize-y rounded-xl border border-emerald-500/30 bg-slate-950 p-3 text-xs leading-relaxed text-emerald-100 focus:border-emerald-400 focus:outline-none"
                    />
                  </div>
                ) : (
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-semibold text-cyan-300">Work Notes</label>
                      <button
                        type="button"
                        onClick={() => void handleCopy("work-notes", editFields.work_notes)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
                      >
                        {copiedKey === "work-notes" ? (
                          <Check className="h-3 w-3 text-emerald-400" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        {copiedKey === "work-notes" ? "Copié" : "Copier"}
                      </button>
                    </div>
                    <textarea
                      value={editFields.work_notes}
                      onChange={(e) => updateField("work_notes", e.target.value)}
                      rows={4}
                      className="w-full resize-y rounded-xl border border-cyan-500/30 bg-slate-950 p-3 text-xs leading-relaxed text-slate-200 focus:border-cyan-400 focus:outline-none"
                    />
                  </div>
                )}
              </div>

              {/* Optional Guided L1 Diagnostic Checklist */}
              {draft.guided_diagnostic_steps.length > 0 && (
                <div className="rounded-2xl border border-purple-500/30 bg-purple-500/5 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold text-purple-200">
                    <Wrench className="h-4 w-4" />
                    <span>Checklist de diagnostic N1 (avant escalade)</span>
                  </div>
                  <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {draft.guided_diagnostic_steps.map((step, i) => (
                      <div
                        key={i}
                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5"
                      >
                        <p className="text-xs font-medium text-slate-100">{step.title}</p>
                        <code className="mt-1 block rounded bg-slate-900 px-2 py-1 text-[11px] text-cyan-300">
                          {step.command_or_action}
                        </code>
                        <p className="mt-1 text-[11px] text-slate-400">{step.purpose}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

          {/* COLLAPSED ACCORDION — Paramètres avancés & mapping (closed by default) */}
          <div className="rounded-2xl border border-slate-800/90 bg-slate-900/50">
            <button
              type="button"
              onClick={() => setAdvancedOpen((v) => !v)}
              className="flex w-full items-center justify-between px-4 py-3 text-xs font-medium text-slate-400 transition hover:text-slate-200"
            >
              <span className="inline-flex items-center gap-2">
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Paramètres avancés &amp; mapping ({mapping?.counts.assignment_groups ?? 0} groupes,{" "}
                {mapping?.counts.cmdb_cis ?? 0} CI)
              </span>
              {advancedOpen ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>

            {advancedOpen && (
              <div className="space-y-4 border-t border-slate-800 p-4 text-xs">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">u_region</label>
                    <select
                      value={editFields?.u_region ?? defaultRegion}
                      onChange={(e) => {
                        const v = e.target.value as ServiceNowRegion;
                        setDefaultRegion(v);
                        if (editFields) updateField("u_region", v);
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      {(["EMEA", "NA", "APAC", "LATAM", "JP"] as ServiceNowRegion[]).map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">u_support_level</label>
                    <select
                      value={editFields?.u_support_level ?? defaultSupportLevel}
                      onChange={(e) => {
                        const v = e.target.value as ServiceNowSupportLevel;
                        setDefaultSupportLevel(v);
                        if (editFields) updateField("u_support_level", v);
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      {(["Level 1", "Level 2", "Level 3", "Other"] as ServiceNowSupportLevel[]).map(
                        (lvl) => (
                          <option key={lvl} value={lvl}>
                            {lvl}
                          </option>
                        )
                      )}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">contact_type</label>
                    <select
                      value={editFields?.contact_type ?? defaultContactType}
                      onChange={(e) => {
                        const v = e.target.value as ServiceNowContactType;
                        setDefaultContactType(v);
                        if (editFields) updateField("contact_type", v);
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      {CONTACT_TYPES.map((ct) => (
                        <option key={ct} value={ct}>
                          {ct}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">u_code_area</label>
                    <select
                      value={editFields?.u_code_area ?? ""}
                      onChange={(e) => {
                        if (editFields) {
                          updateField(
                            "u_code_area",
                            (e.target.value || null) as ServiceNowCodeArea | null
                          );
                        }
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      <option value="">Automatique</option>
                      {CODE_AREAS.map((ca) => (
                        <option key={ca} value={ca}>
                          {ca}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] text-slate-400">u_segment</label>
                    <input
                      type="text"
                      value={editFields?.u_segment ?? defaultSegment}
                      onChange={(e) => {
                        setDefaultSegment(e.target.value);
                        if (editFields) updateField("u_segment", e.target.value);
                      }}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                    />
                  </div>

                  <div className="flex items-end sm:col-span-2">
                    <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-300">
                      <input
                        type="checkbox"
                        checked={includeGuided}
                        onChange={(e) => setIncludeGuided(e.target.checked)}
                        className="rounded border-slate-600 bg-slate-950 text-cyan-500"
                      />
                      Afficher la checklist de diagnostic N1 (Windows / Réseau)
                    </label>
                  </div>
                </div>

                {/* Direct SAML-safe URL Preview + Optional Polaris nav_to.do link */}
                {currentUrl && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/90 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-slate-400">
                        Aperçu URL directe incident.do ({currentUrlLen} /{" "}
                        {draft?.max_url_length ?? MAX_POLARIS_URL_LENGTH} car.)
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {currentNavToUrl && (
                          <a
                            href={currentNavToUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 rounded-md border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-[11px] text-cyan-200 hover:bg-cyan-500/20"
                          >
                            <ExternalLink className="h-3 w-3" />
                            Ouvrir avec barre Polaris
                          </a>
                        )}
                        <button
                          type="button"
                          onClick={() => void handleCopy("polaris-url", currentUrl)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-300 hover:text-white"
                        >
                          {copiedKey === "polaris-url" ? (
                            <ClipboardCheck className="h-3 w-3 text-emerald-400" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                          {copiedKey === "polaris-url" ? "URL copiée" : "Copier l'URL"}
                        </button>
                      </div>
                    </div>
                    <p className="mt-1.5 break-all font-mono text-[10px] text-slate-500">
                      {currentUrl}
                    </p>
                  </div>
                )}

                {/* Mapping Manager Button */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
                  <span className="text-[11px] text-slate-500">
                    Instance :{" "}
                    <span className="font-mono text-slate-300">
                      {mapping?.instance_url ?? "https://itsm.resortops.local"}
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => setImportOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
                  >
                    <Database className="h-3.5 w-3.5" />
                    Importer / gérer les sys_id ServiceNow
                  </button>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      <ServiceNowImportModal
        isOpen={importOpen}
        mapping={mapping}
        onClose={() => setImportOpen(false)}
        onMappingUpdated={(updated) => setMapping(updated)}
      />
    </div>
  );
}
