"use client";

import { useEffect, useState } from "react";
import {
  BookMarked,
  BookOpen,
  Check,
  CheckSquare,
  ClipboardList,
  Clock,
  Copy,
  Layers,
  Server,
  Square,
  Users,
} from "lucide-react";
import type { PriorityLevel, TriageResult } from "@/lib/types";

interface ItilResolutionCardProps {
  result: TriageResult;
}

const PRIORITY_BADGE: Record<PriorityLevel, string> = {
  P1: "border-rose-500/50 bg-rose-500/20 text-rose-200",
  P2: "border-amber-500/50 bg-amber-500/20 text-amber-200",
  P3: "border-cyan-500/50 bg-cyan-500/20 text-cyan-200",
  P4: "border-slate-600 bg-slate-800 text-slate-300",
};

export function ItilResolutionCard({ result }: ItilResolutionCardProps) {
  const [copiedField, setCopiedField] = useState<"ci" | "group" | null>(null);
  const [checkedPrereqs, setCheckedPrereqs] = useState<Record<number, boolean>>({});

  useEffect(() => {
    setCheckedPrereqs({});
    setCopiedField(null);
  }, [result.ticket_id]);

  const handleCopy = async (value: string, field: "ci" | "group") => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
      setTimeout(() => {
        setCopiedField((prev) => (prev === field ? null : prev));
      }, 1600);
    } catch {
      // Clipboard API unavailable
    }
  };

  const togglePrereq = (idx: number) => {
    setCheckedPrereqs((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const verifiedPrereqs = result.escalation_prerequisites.filter((_, i) => checkedPrereqs[i]).length;

  return (
    <section className="space-y-4 rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      {/* Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-400" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            Routage ITIL, CI &amp; Référence KB
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-md border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-200">
            {result.kb_reference}
          </span>
          <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-400">
            {result.ticket_id}
          </span>
          <span
            className={`rounded-md border px-2.5 py-0.5 text-xs font-bold ${PRIORITY_BADGE[result.priority]}`}
          >
            {result.priority}
          </span>
        </div>
      </div>

      <p className="text-xs leading-relaxed text-slate-300">{result.executive_summary}</p>

      {/* Primary CMDB Routing Highlight: CI Recommandé + Groupe d'escalade */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-cyan-500/35 bg-cyan-950/20 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              <Server className="h-3.5 w-3.5" />
              <span>CI Recommandé (CMDB)</span>
            </div>
            <button
              type="button"
              onClick={() => handleCopy(result.ci_to_use, "ci")}
              className="flex items-center gap-1 rounded-md border border-cyan-500/30 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-cyan-200 hover:bg-cyan-500/20"
            >
              {copiedField === "ci" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              <span>{copiedField === "ci" ? "Copié" : "Copier"}</span>
            </button>
          </div>
          <p className="mt-2 font-mono text-xs font-semibold leading-snug text-slate-100">
            {result.ci_to_use}
          </p>
        </div>

        <div className="rounded-xl border border-indigo-500/35 bg-indigo-950/20 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
              <Users className="h-3.5 w-3.5" />
              <span>Groupe d&apos;escalade (Casse normalisée)</span>
            </div>
            <button
              type="button"
              onClick={() => handleCopy(result.escalation_group, "group")}
              className="flex items-center gap-1 rounded-md border border-indigo-500/30 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-indigo-200 hover:bg-indigo-500/20"
            >
              {copiedField === "group" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              <span>{copiedField === "group" ? "Copié" : "Copier"}</span>
            </button>
          </div>
          <p className="mt-2 font-mono text-sm font-bold text-indigo-200">
            {result.escalation_group}
          </p>
          <p className="mt-1 text-[11px] text-slate-400">
            Catégorie : {result.itil_category} · SLA : {result.sla_target}
          </p>
        </div>
      </div>

      {/* Mandatory Escalation Prerequisites Box */}
      {result.escalation_prerequisites.length > 0 && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-950/15 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-300">
              <ClipboardList className="h-4 w-4" />
              <span>Prérequis obligatoires à collecter avant escalade</span>
            </div>
            <span className="font-mono text-[11px] text-amber-200/80">
              {verifiedPrereqs}/{result.escalation_prerequisites.length} collectés
            </span>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {result.escalation_prerequisites.map((prereq, idx) => {
              const checked = Boolean(checkedPrereqs[idx]);
              return (
                <button
                  key={`${prereq}-${idx}`}
                  type="button"
                  onClick={() => togglePrereq(idx)}
                  className={`flex items-start gap-2 rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                    checked
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-200 line-through"
                      : "border-amber-500/20 bg-slate-950/60 text-slate-200 hover:border-amber-500/40"
                  }`}
                >
                  {checked ? (
                    <CheckSquare className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  ) : (
                    <Square className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400/80" />
                  )}
                  <span className="leading-snug">{prereq}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Decoded Field Business Acronyms (Lexique) */}
      {result.acronyms_detected.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="mb-2.5 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
            <BookMarked className="h-3.5 w-3.5" />
            <span>Acronymes métier décodés (Lexique terrain — {result.acronyms_detected.length})</span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {result.acronyms_detected.map((item) => (
              <div
                key={item.acronym}
                className="rounded-lg border border-slate-800 bg-slate-900/80 p-2.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[11px] font-bold text-cyan-300">
                    {item.acronym}
                  </span>
                  <span className="truncate font-semibold text-slate-200">{item.term}</span>
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                  {item.definition}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Matched RAG Runbooks & Metadata Footer */}
      {result.matched_runbooks.length > 0 && (
        <div className="border-t border-slate-800 pt-3.5">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
              <BookOpen className="h-3.5 w-3.5 text-cyan-400" />
              <span>Arbres de décision RAG correspondants</span>
            </div>
            <div className="flex items-center gap-1.5 text-slate-400">
              <Clock className="h-3 w-3 text-slate-500" />
              <span>
                {result.inference_mode === "ollama" ? `Ollama (${result.model_used})` : "RAG Decision-Tree Fallback"}
              </span>
            </div>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {result.matched_runbooks.map((rb) => (
              <div
                key={rb.doc_id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="font-mono text-[10px] font-semibold text-cyan-300">
                    {rb.kb_reference}
                  </span>
                  <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[10px] text-indigo-200">
                    {Math.round(rb.similarity_score * 100)}%
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 font-medium text-slate-200">{rb.title}</p>
                <p className="mt-1 text-[10px] text-slate-400">{rb.domain}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
