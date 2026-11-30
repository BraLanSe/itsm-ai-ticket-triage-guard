"use client";

import { BookOpen, Clock, Layers, Users } from "lucide-react";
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
  return (
    <section className="rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-400" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            ITIL Categorization & RAG Resolution Sheet
          </h3>
        </div>
        <div className="flex items-center gap-2">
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

      <p className="mt-3 text-xs leading-relaxed text-slate-300">{result.executive_summary}</p>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
            <Layers className="h-3.5 w-3.5 text-cyan-400" />
            <span>ITIL Category</span>
          </div>
          <p className="mt-1 text-xs font-semibold text-slate-100">{result.itil_category}</p>
          <p className="mt-0.5 text-[11px] text-slate-400">{result.itil_subcategory}</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
            <Users className="h-3.5 w-3.5 text-indigo-400" />
            <span>Escalation Group</span>
          </div>
          <p className="mt-1 text-xs font-semibold text-slate-100">{result.escalation_group}</p>
          <p className="mt-0.5 text-[11px] text-slate-400">Engine: {result.model_used}</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
            <Clock className="h-3.5 w-3.5 text-amber-400" />
            <span>SLA Target</span>
          </div>
          <p className="mt-1 text-xs font-semibold text-slate-100">{result.sla_target}</p>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Mode: {result.inference_mode === "ollama" ? "Live Local Ollama" : "RAG Demo Fallback"}
          </p>
        </div>
      </div>

      {result.matched_runbooks.length > 0 && (
        <div className="mt-4 border-t border-slate-800 pt-3.5">
          <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <BookOpen className="h-3.5 w-3.5 text-cyan-400" />
            <span>Matched Knowledge Base Runbooks (Local RAG)</span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {result.matched_runbooks.map((rb) => (
              <div
                key={rb.doc_id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="font-mono text-[10px] font-semibold text-cyan-300">
                    {rb.doc_id}
                  </span>
                  <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[10px] text-indigo-200">
                    {Math.round(rb.similarity_score * 100)}% match
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 font-medium text-slate-200">{rb.title}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
