"use client";

import { useEffect, useState } from "react";
import { AlertCircle, ArrowRight, ExternalLink, ShieldCheck } from "lucide-react";
import { HeaderBar } from "@/components/HeaderBar";
import { InteractiveChecklist } from "@/components/InteractiveChecklist";
import { ItilResolutionCard } from "@/components/ItilResolutionCard";
import { PowerShellPanel } from "@/components/PowerShellPanel";
import { SanitizedPayloadPanel } from "@/components/SanitizedPayloadPanel";
import { SecurityRiskGauge } from "@/components/SecurityRiskGauge";
import { ServiceNowWorkspace } from "@/components/ServiceNowWorkspace";
import { TicketComposer } from "@/components/TicketComposer";
import { fetchHealth, fetchSampleTickets, submitTicketTriage } from "@/lib/api";
import type { HealthStatus, SampleTicket, TicketInput, TriageResult } from "@/lib/types";

const EMPTY_FORM: TicketInput = {
  subject: "",
  description: "",
  reporter: "staff.member@resortops.local",
  channel: "Portal",
  affected_site: "PARK-NORTH-OUTLET04",
};

export default function ConsolePage() {
  const [activeTab, setActiveTab] = useState<"triage" | "servicenow">("triage");
  const [servicenowPrefill, setServicenowPrefill] = useState<{
    raw_notes?: string;
    assignment_group?: string;
    cmdb_ci?: string;
  } | null>(null);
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

  const handleHandoffToServiceNow = () => {
    if (!result) return;
    setServicenowPrefill({
      raw_notes: `${form.subject}\nSite: ${form.affected_site}\n${form.description}`,
      assignment_group: result.escalation_group,
      cmdb_ci: result.ci_to_use,
    });
    setActiveTab("servicenow");
  };

  return (
    <div className="min-h-screen bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-slate-900 via-[#090d16] to-[#050810]">
      <HeaderBar health={health} apiError={errorMessage} />

      <main className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6">
        {/* Workspace Switcher: Triage IA & SOC vs Assistant ServiceNow Polaris */}
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl border border-slate-800 bg-[#0f172a]/90 p-1">
            <button
              type="button"
              onClick={() => setActiveTab("triage")}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                activeTab === "triage"
                  ? "bg-cyan-500/20 text-cyan-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
              Triage IA &amp; Garde-fou SOC
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("servicenow")}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                activeTab === "servicenow"
                  ? "bg-emerald-500/20 text-emerald-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <ExternalLink className="h-3.5 w-3.5 text-emerald-400" />
              Assistant ServiceNow (Polaris &amp; g_form)
            </button>
          </div>
        </div>

        {errorMessage && (
          <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
        )}

        {activeTab === "servicenow" ? (
          <ServiceNowWorkspace prefill={servicenowPrefill} />
        ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Ticket Intake & Workbook-Aligned Synthetic Scenarios */}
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

          {/* Right Column: SOC Alert, CI/Escalation/Prerequisites/Lexicon, GDPR Payload, Checklist & PowerShell */}
          <div className="space-y-5 lg:col-span-7">
            {result ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-500/30 bg-emerald-500/5 px-4 py-3">
                  <p className="text-xs text-emerald-100">
                    Prêt à créer le ticket dans ServiceNow avec le groupe{" "}
                    <code className="rounded bg-slate-900 px-1.5 py-0.5 text-emerald-300">
                      {result.escalation_group}
                    </code>{" "}
                    ?
                  </p>
                  <button
                    type="button"
                    onClick={handleHandoffToServiceNow}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500"
                  >
                    Générer lien Polaris &amp; script g_form
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
                <SecurityRiskGauge assessment={result.security_risk_alert} />
                <ItilResolutionCard result={result} />
                <InteractiveChecklist
                  ticketId={result.ticket_id}
                  steps={result.n1_troubleshooting_steps}
                />
                <PowerShellPanel
                  commands={result.powershell_commands}
                  blockedCommands={result.blocked_unsafe_commands}
                />
                <SanitizedPayloadPanel sanitization={result.sanitization} />
              </>
            ) : (
              <div className="flex min-h-[540px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#0f172a]/50 p-10 text-center">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
                  <ShieldCheck className="h-8 w-8" />
                </div>
                <h2 className="mt-5 text-lg font-semibold text-slate-100">
                  Console ITSM / SOC — Arbres de Décision &amp; Lexique Métier
                </h2>
                <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-400">
                  Sélectionnez l&apos;un des 5 scénarios terrain pré-remplis (ex.{" "}
                  <strong className="text-amber-300">Panne TPE PAX Q30</strong>,{" "}
                  <strong className="text-cyan-300">Wi-Fi Multi-Tablettes</strong>,{" "}
                  <strong className="text-indigo-300">BitLocker MBAM</strong> ou{" "}
                  <strong className="text-rose-300">Ingénierie Sociale AD</strong>) ou saisissez un
                  ticket libre pour lancer l&apos;analyse complète.
                </p>
                <div className="mt-6 grid w-full max-w-lg grid-cols-1 gap-2.5 text-left text-[11px] sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-emerald-300">1. Masquage PII + Lexique</p>
                    <p className="mt-1 text-slate-400">
                      Anonymise les PII/IPs et décode LBR, TPE, TFD, NOD, F/O avant RAG.
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-amber-300">2. CI &amp; Prérequis</p>
                    <p className="mt-1 text-slate-400">
                      Extrait le CI CMDB exact, le groupe normalisé et la checklist N1.
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                    <p className="font-semibold text-rose-300">3. Garde-fou SOC &amp; PS7</p>
                    <p className="mt-1 text-slate-400">
                      Bloque les contournements IAM/AD et vérifie les commandes lecture seule.
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
        )}
      </main>
    </div>
  );
}
