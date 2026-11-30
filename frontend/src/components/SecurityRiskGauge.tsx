"use client";

import { AlertOctagon, ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";
import type { SecurityAssessment } from "@/lib/types";

interface SecurityRiskGaugeProps {
  assessment: SecurityAssessment;
}

const THREAT_STYLES = {
  LOW: {
    ring: "text-emerald-400",
    bar: "bg-emerald-500",
    badge: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
    border: "border-emerald-500/30",
    Icon: ShieldCheck,
  },
  MEDIUM: {
    ring: "text-amber-400",
    bar: "bg-amber-500",
    badge: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    border: "border-amber-500/30",
    Icon: ShieldQuestion,
  },
  HIGH: {
    ring: "text-orange-400",
    bar: "bg-orange-500",
    badge: "border-orange-500/40 bg-orange-500/15 text-orange-300",
    border: "border-orange-500/40",
    Icon: ShieldAlert,
  },
  CRITICAL: {
    ring: "text-rose-400",
    bar: "bg-rose-500",
    badge: "border-rose-500/50 bg-rose-500/20 text-rose-200",
    border: "border-rose-500/50",
    Icon: AlertOctagon,
  },
} as const;

export function SecurityRiskGauge({ assessment }: SecurityRiskGaugeProps) {
  const style = THREAT_STYLES[assessment.threat_level];
  const Icon = style.Icon;

  return (
    <section
      className={`rounded-2xl border ${style.border} bg-[#0f172a]/90 p-5 shadow-xl`}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-center gap-3">
          <div
            className={`flex h-11 w-11 items-center justify-center rounded-xl border ${style.badge}`}
          >
            <Icon className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
              Cybersecurity & Social Engineering Guard
            </h3>
            <p className="text-xs text-slate-400">
              Policy Verdict:{" "}
              <span className="font-mono font-semibold text-slate-200">
                {assessment.recommended_action}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right">
            <div className={`text-2xl font-bold tabular-nums ${style.ring}`}>
              {assessment.risk_score}
              <span className="text-xs font-normal text-slate-400">/100</span>
            </div>
            <span
              className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase ${style.badge}`}
            >
              {assessment.threat_level} RISK
            </span>
          </div>
        </div>
      </div>

      {/* Risk Progress Gauge */}
      <div className="mt-4">
        <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
          <div
            className={`h-full rounded-full transition-all duration-500 ${style.bar}`}
            style={{ width: `${Math.max(assessment.risk_score, 4)}%` }}
          />
        </div>
        <div className="mt-1.5 flex justify-between text-[10px] font-medium uppercase text-slate-500">
          <span>0 · Clean L1 Incident</span>
          <span>40 · Identity Verification</span>
          <span>70+ · Block & Escalate SOC</span>
        </div>
      </div>

      <p className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs leading-relaxed text-slate-300">
        {assessment.soc_guidance}
      </p>

      {assessment.indicators.length > 0 && (
        <div className="mt-4 space-y-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-rose-300">
            Detected Threat Signals ({assessment.indicators.length})
          </h4>
          <div className="space-y-2">
            {assessment.indicators.map((ind) => (
              <div
                key={`${ind.rule_id}-${ind.matched_signal}`}
                className="rounded-xl border border-rose-500/25 bg-rose-950/20 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-rose-300">
                    {ind.rule_id} · {ind.category}
                  </span>
                  <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-rose-200">
                    +{ind.weight} pts ({ind.severity})
                  </span>
                </div>
                <p className="mt-1 text-slate-300">{ind.explanation}</p>
                <p className="mt-1 font-mono text-[11px] text-rose-200/80">
                  Signal: &ldquo;{ind.matched_signal}&rdquo;
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
