"use client";

import { useEffect, useState } from "react";
import {
  Check,
  Copy,
  Database,
  Download,
  Lock,
  Terminal,
  Upload,
  X,
} from "lucide-react";
import {
  fetchServiceNowExtractorScript,
  mergeServiceNowMapping,
} from "@/lib/api";
import type { MappingMergeRequest, MappingSummaryResponse } from "@/lib/types";

interface ServiceNowImportModalProps {
  isOpen: boolean;
  mapping: MappingSummaryResponse | null;
  onClose: () => void;
  onMappingUpdated: (next: MappingSummaryResponse) => void;
}

export function ServiceNowImportModal({
  isOpen,
  mapping,
  onClose,
  onMappingUpdated,
}: ServiceNowImportModalProps) {
  const [extractorScript, setExtractorScript] = useState<string>("");
  const [copiedScript, setCopiedScript] = useState(false);
  const [rawJson, setRawJson] = useState("");
  const [instanceUrlOverride, setInstanceUrlOverride] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    setError(null);
    setSuccessMsg(null);
    if (mapping?.instance_url) {
      setInstanceUrlOverride(mapping.instance_url);
    }

    fetchServiceNowExtractorScript()
      .then((res) => {
        if (active) setExtractorScript(res.script);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de récupérer le script d'extraction."
          );
        }
      });

    return () => {
      active = false;
    };
  }, [isOpen, mapping?.instance_url]);

  if (!isOpen) return null;

  const handleCopyScript = async () => {
    if (!extractorScript) return;
    try {
      await navigator.clipboard.writeText(extractorScript);
      setCopiedScript(true);
      setTimeout(() => setCopiedScript(false), 2000);
    } catch {
      setError("Échec de la copie dans le presse-papiers.");
    }
  };

  const handleMerge = async () => {
    setError(null);
    setSuccessMsg(null);
    if (!rawJson.trim()) {
      setError("Collez d'abord le JSON extrait depuis la console ServiceNow.");
      return;
    }

    let parsed: MappingMergeRequest;
    try {
      const obj = JSON.parse(rawJson) as Record<string, unknown>;
      parsed = {
        instance_url:
          instanceUrlOverride.trim() ||
          (typeof obj.instance_url === "string" ? obj.instance_url : undefined),
        assignment_groups: (obj.assignment_groups as Record<string, string>) ?? {},
        cmdb_cis: (obj.cmdb_cis as Record<string, string>) ?? {},
        locations: (obj.locations as Record<string, string>) ?? {},
        technology_codes: (obj.technology_codes as Record<string, string>) ?? {},
        sub_technology_codes:
          (obj.sub_technology_codes as Record<string, string>) ?? {},
        subcategories_by_category:
          (obj.subcategories_by_category as MappingMergeRequest["subcategories_by_category"]) ??
          {},
      };
    } catch (err) {
      setError(
        `JSON invalide : ${err instanceof Error ? err.message : "vérifiez la syntaxe."}`
      );
      return;
    }

    setIsSaving(true);
    try {
      const updated = await mergeServiceNowMapping(parsed);
      onMappingUpdated(updated);
      setRawJson("");
      setSuccessMsg(
        `Mapping fusionné dans config/servicenow_mapping.json (${updated.counts.assignment_groups} groupes, ${updated.counts.cmdb_cis} CIs, ${updated.counts.locations} localisations, ${updated.counts.subcategories_categories} catégories).`
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Erreur lors de l'enregistrement du mapping ServiceNow."
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sn-import-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-700/80 bg-[#0b1220] shadow-2xl">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
              <Database className="h-4 w-4" />
            </div>
            <div>
              <h2 id="sn-import-title" className="text-sm font-semibold text-slate-100">
                Importer les sys_id depuis ServiceNow
              </h2>
              <p className="text-[11px] text-slate-400">
                Stockage strictement local dans{" "}
                <code className="rounded bg-slate-800 px-1 py-0.5 text-cyan-300">
                  config/servicenow_mapping.json
                </code>{" "}
                (ignoré par Git)
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
            aria-label="Fermer la fenêtre d'import"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-5 overflow-y-auto px-5 py-4">
          {/* Live Status Summary */}
          {mapping && (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">
                  Groupes
                </p>
                <p className="mt-0.5 text-base font-bold text-cyan-300">
                  {mapping.counts.assignment_groups ?? 0}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">
                  CMDB CIs
                </p>
                <p className="mt-0.5 text-base font-bold text-emerald-300">
                  {mapping.counts.cmdb_cis ?? 0}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">
                  Localisations
                </p>
                <p className="mt-0.5 text-base font-bold text-amber-300">
                  {mapping.counts.locations ?? 0}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">
                  Catégories
                </p>
                <p className="mt-0.5 text-base font-bold text-indigo-300">
                  {mapping.counts.subcategories_categories ?? 0}
                </p>
              </div>
            </div>
          )}

          {/* Security notice */}
          <div className="flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-3.5 py-2.5 text-[11px] text-emerald-200">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
            <p>
              <strong>Zéro session / Zéro identifiant :</strong> ce script est 100 % en lecture
              seule dans votre onglet ServiceNow. Il ne lit ni cookies ni{" "}
              <code>g_ck</code> et n&apos;enregistre aucun ticket.
            </p>
          </div>

          {/* Step 1: Read-only Console Script */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                <Terminal className="h-3.5 w-3.5 text-cyan-400" />
                Étape 1 — Script console ServiceNow (lecture seule)
              </span>
              <button
                type="button"
                onClick={handleCopyScript}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200 transition hover:bg-cyan-500/20"
              >
                {copiedScript ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    Copié !
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    Copier le script
                  </>
                )}
              </button>
            </div>
            <pre className="max-h-44 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
              {extractorScript || "Chargement du script..."}
            </pre>
          </div>

          {/* Step 2: Paste JSON & Merge */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor="sn-json-import"
                className="flex items-center gap-1.5 text-xs font-semibold text-slate-200"
              >
                <Download className="h-3.5 w-3.5 text-amber-400" />
                Étape 2 — Coller le JSON retourné par ServiceNow
              </label>
              <span className="text-[10px] text-slate-400">
                Les sys_id existants valides ne sont jamais écrasés par du vide
              </span>
            </div>

            <div>
              <label
                htmlFor="sn-instance-url"
                className="mb-1 block text-[11px] text-slate-400"
              >
                URL de base ServiceNow (optionnel)
              </label>
              <input
                id="sn-instance-url"
                type="text"
                value={instanceUrlOverride}
                onChange={(e) => setInstanceUrlOverride(e.target.value)}
                placeholder="https://itsm.resortops.local"
                className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
              />
            </div>

            <textarea
              id="sn-json-import"
              rows={7}
              value={rawJson}
              onChange={(e) => setRawJson(e.target.value)}
              placeholder='{\n  "assignment_groups": { "mon-groupe": "32_char_hex_sys_id" },\n  "cmdb_cis": { "000000-POS": "32_char_hex_sys_id" }\n}'
              className="w-full rounded-xl border border-slate-700/80 bg-slate-950 p-3 font-mono text-[11px] text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
              {error}
            </div>
          )}

          {successMsg && (
            <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-200">
              {successMsg}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2.5 border-t border-slate-800 px-5 py-3.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800"
          >
            Fermer
          </button>
          <button
            type="button"
            onClick={handleMerge}
            disabled={isSaving}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            {isSaving ? "Fusion en cours..." : "Fusionner & Enregistrer"}
          </button>
        </div>
      </div>
    </div>
  );
}
