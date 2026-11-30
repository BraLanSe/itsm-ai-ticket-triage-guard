"use client";

import { useEffect, useState } from "react";
import { AlertCircle, ShieldCheck } from "lucide-react";
import { HeaderBar } from "@/components/HeaderBar";
import { InteractiveChecklist } from "@/components/InteractiveChecklist";
import { ItilResolutionCard } from "@/components/ItilResolutionCard";
import { PowerShellPanel } from "@/components/PowerShellPanel";
import { SanitizedPayloadPanel } from "@/components/SanitizedPayloadPanel";
import { SecurityRiskGauge } from "@/components/SecurityRiskGauge";
import { TicketComposer } from "@/components/TicketComposer";
import { fetchHealth, fetchSampleTickets, submitTicketTriage } from "@/lib/api";
import type { HealthStatus, SampleTicket, TicketInput, TriageResult } from "@/lib/types";

const EMPTY_FORM: TicketInput = {
  subject: "",
  description: "",
  reporter: "analyst.demo@northstar-retail.example",
  channel: "Portal",
  affected_site: "HQ-PARIS",
};

export default function ConsolePage() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [samples, setSamples] = useState<SampleTicket[]>([]);
  const [selectedSampleId, setSelectedSampleId] = useState<string | null>(null);
  const [form, setForm] = useState<TicketInput>(EMPTY_FORM);
  const [result, setResult] = useState<TriageResult | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function bootstrap() {
      try {
        const [healthData, sampleList] = await Promise.all([
          fetchHealth(),
          fetchSampleTickets(),
        ]);
        if (!active) return;
        setHealth(healthData);
        setSamples(sampleList);
        if (sampleList.length > 0) {
          setSelectedSampleId(sampleList[0].id);
          setForm(sampleList[0].ticket);
        }
      } catch (err) {
        if (!active) return;
        setErrorMessage(
          err instanceof Error
            ? err.message
            : "Unable to connect to the FastAPI backend on port 8000."
        );
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const handleSelectSample = (sample: SampleTicket) => {
    setSelectedSampleId(sample.id);
    setForm(sample.ticket);
    setErrorMessage(null);
  };

  const handleChangeForm = (next: TicketInput) => {
    setSelectedSampleId(null);
    setForm(next);
  };

  const handleAnalyze = async () => {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const triage = await submitTicketTriage(form);
      setResult(triage);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Ticket triage failed unexpectedly."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-slate-900 via-[#090d16] to-[#050810]">
      <HeaderBar health={health} apiError={errorMessage} />

      <main className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6">
        {errorMessage && (
          <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Ticket Intake & Synthetic Demo Presets */}
          <div className="lg:col-span-5">
            <TicketComposer
              samples={samples}
              selectedSampleId={selectedSampleId}
              form={form}
              isSubmitting={isSubmitting}
              onSelectSample={handleSelectSample}
              onChangeForm={handleChangeForm}
              onSubmit={handleAnalyze}
            />
          </div>

          {/* Right Column: SOC Security Score, GDPR Anonymized Text, ITIL Sheet, Checklist & PowerShell */}
          <div className="space-y-5 lg:col-span-7">
            {result ? (
              <>
                <SecurityRiskGauge assessment={result.security_assessment} />
                <ItilResolutionCard result={result} />
                <SanitizedPayloadPanel sanitization={result.sanitization} />
                <InteractiveChecklist
                  ticketId={result.ticket_id}
                  steps={result.diagnostic_checklist}
                />
                <PowerShellPanel
                  commands={result.powershell_commands}
                  blockedCommands={result.blocked_unsafe_commands}
                />
              </>
            ) : (
              <div className="flex min-h-[540px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#0f172a]/50 p-10 text-center">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
                  <ShieldCheck className="h-8 w-8" />
                </div>
                <h2 className="mt-5 text-lg font-semibold text-slate-100">
                  Ready for Zero-Trust ITSM Triage
                </h2>
                <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-400">
                  Select a pre-filled synthetic incident on the left (try the{" "}
                  <strong className="text-amber-300">POS P1 Outage</strong> or the{" "}
                  <strong className="text-rose-300">Fake CFO Social Engineering</strong> scenario),
                  or compose a custom ticket, then click{" "}
                  <strong className="text-cyan-300">Analyze Ticket &amp; Run Security Guard</strong>.
                </p>
                <div className="mt-6 grid w-full max-w-lg grid-cols-1 gap-2.5 text-left text-[11px] sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-emerald-300">1. PII / GDPR Mask</p>
                    <p className="mt-1 text-slate-400">
                      IPs, hostnames, emails, AD users &amp; names masked locally.
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-rose-300">2. SOC Threat Score</p>
                    <p className="mt-1 text-slate-400">
                      Flags MFA bypass, executive pretexting &amp; admin escalation.
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-cyan-300">3. RAG + Read-Only PS</p>
                    <p className="mt-1 text-slate-400">
                      Retrieves ITIL runbooks &amp; verified non-destructive PowerShell.
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
