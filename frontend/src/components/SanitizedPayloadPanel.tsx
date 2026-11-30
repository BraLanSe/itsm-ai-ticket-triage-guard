"use client";

import { EyeOff, ShieldCheck } from "lucide-react";
import type { SanitizationResult } from "@/lib/types";

interface SanitizedPayloadPanelProps {
  sanitization: SanitizationResult;
}

function renderHighlightedRedactions(text: string) {
  const parts = text.split(/(\[[A-Z0-9_]+_REDACTED\])/g);
  return parts.map((part, idx) => {
    if (/^\[[A-Z0-9_]+_REDACTED\]$/.test(part)) {
      return (
        <span
          key={`${part}-${idx}`}
          className="mx-0.5 inline-block rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-300 ring-1 ring-emerald-500/40"
        >
          {part}
        </span>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function SanitizedPayloadPanel({ sanitization }: SanitizedPayloadPanelProps) {
  return (
    <section className="rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <EyeOff className="h-4 w-4 text-emerald-400" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            GDPR-Anonymized Payload Sent to AI
          </h3>
        </div>
        <div className="flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>{sanitization.total_redactions} Sensitive Token(s) Redacted</span>
        </div>
      </div>

      {sanitization.redacted_entities.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {sanitization.redacted_entities.map((entity) => (
            <span
              key={entity.entity_type}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-300"
            >
              {entity.entity_type}: <strong className="text-emerald-300">{entity.count}</strong>
            </span>
          ))}
        </div>
      )}

      <div className="mt-3.5 space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs">
        <div>
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Subject
          </span>
          <p className="mt-0.5 font-mono text-slate-200">
            {renderHighlightedRedactions(sanitization.sanitized_subject)}
          </p>
        </div>

        <div className="border-t border-slate-800/80 pt-2">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Reporter
          </span>
          <p className="mt-0.5 font-mono text-slate-200">
            {renderHighlightedRedactions(sanitization.sanitized_reporter)}
          </p>
        </div>

        <div className="border-t border-slate-800/80 pt-2">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Description (Zero PII Egress)
          </span>
          <p className="mt-1 whitespace-pre-wrap font-mono leading-relaxed text-slate-300">
            {renderHighlightedRedactions(sanitization.sanitized_description)}
          </p>
        </div>
      </div>
    </section>
  );
}
