"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Circle, ClipboardCheck } from "lucide-react";
import type { DiagnosticStep } from "@/lib/types";

interface InteractiveChecklistProps {
  ticketId: string;
  steps: DiagnosticStep[];
}

export function InteractiveChecklist({ ticketId, steps }: InteractiveChecklistProps) {
  const [completed, setCompleted] = useState<Record<number, boolean>>({});

  useEffect(() => {
    setCompleted({});
  }, [ticketId]);

  const completedCount = steps.filter((s) => completed[s.step_number]).length;
  const pct = steps.length > 0 ? Math.round((completedCount / steps.length) * 100) : 0;

  const toggleStep = (stepNumber: number) => {
    setCompleted((prev) => ({ ...prev, [stepNumber]: !prev[stepNumber] }));
  };

  return (
    <section className="rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ClipboardCheck className="h-4 w-4 text-cyan-400" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            Interactive L1 / On-Field Diagnostic Checklist
          </h3>
        </div>
        <span className="font-mono text-xs text-cyan-300">
          {completedCount}/{steps.length} Verified ({pct}%)
        </span>
      </div>

      <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="mt-4 space-y-2.5">
        {steps.map((step) => {
          const isDone = Boolean(completed[step.step_number]);
          return (
            <button
              key={step.step_number}
              type="button"
              onClick={() => toggleStep(step.step_number)}
              className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                isDone
                  ? "border-emerald-500/40 bg-emerald-500/10"
                  : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
              }`}
            >
              {isDone ? (
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
              ) : (
                <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-500" />
              )}
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] font-semibold text-cyan-400">
                    STEP {step.step_number}
                  </span>
                  <span
                    className={`text-xs font-semibold ${
                      isDone ? "text-emerald-200 line-through" : "text-slate-100"
                    }`}
                  >
                    {step.title}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-300">{step.instruction}</p>
                <p className="mt-1.5 text-[11px] text-slate-400">
                  <span className="font-semibold text-emerald-400/90">Expected:</span>{" "}
                  {step.expected_outcome}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
