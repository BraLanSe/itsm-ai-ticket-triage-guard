"use client";

import { AlertTriangle, FileText, Loader2, Send, ShieldAlert, Sparkles } from "lucide-react";
import type { SampleTicket, TicketChannel, TicketInput } from "@/lib/types";

interface TicketComposerProps {
  samples: SampleTicket[];
  selectedSampleId: string | null;
  form: TicketInput;
  isSubmitting: boolean;
  onSelectSample: (sample: SampleTicket) => void;
  onChangeForm: (next: TicketInput) => void;
  onSubmit: () => void;
}

const CHANNELS: TicketChannel[] = ["Portal", "Email", "Phone", "Walk-in", "Monitoring"];

export function TicketComposer({
  samples,
  selectedSampleId,
  form,
  isSubmitting,
  onSelectSample,
  onChangeForm,
  onSubmit,
}: TicketComposerProps) {
  return (
    <section className="flex flex-col gap-5 rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            1. Incident Intake & Scenarios
          </h2>
        </div>
        <span className="text-[11px] text-slate-400">Synthetic Mock Data Only</span>
      </div>

      {/* Pre-filled synthetic demo scenarios */}
      <div className="space-y-2">
        <p className="text-xs font-medium text-slate-400">Quick-Load Realistic Demo Tickets</p>
        <div className="grid grid-cols-1 gap-2">
          {samples.map((sample) => {
            const active = selectedSampleId === sample.id;
            return (
              <button
                key={sample.id}
                type="button"
                onClick={() => onSelectSample(sample)}
                className={`group flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-left transition ${
                  active
                    ? sample.is_security_scenario
                      ? "border-rose-500/60 bg-rose-500/10 text-rose-100"
                      : "border-cyan-500/60 bg-cyan-500/10 text-cyan-100"
                    : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700 hover:bg-slate-800/70"
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  {sample.is_security_scenario ? (
                    <ShieldAlert className="h-4 w-4 shrink-0 text-rose-400" />
                  ) : (
                    <Sparkles className="h-4 w-4 shrink-0 text-cyan-400" />
                  )}
                  <span className="truncate text-xs font-medium">{sample.label}</span>
                </div>
                <span
                  className={`ml-2 shrink-0 rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase ${
                    sample.is_security_scenario
                      ? "border border-rose-500/40 bg-rose-500/20 text-rose-300"
                      : sample.badge.includes("P1")
                        ? "border border-amber-500/40 bg-amber-500/20 text-amber-300"
                        : "border border-slate-700 bg-slate-800 text-slate-300"
                  }`}
                >
                  {sample.badge}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Free-form ticket editor */}
      <form
        className="space-y-3.5 border-t border-slate-800 pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ticket-subject">
            Ticket Subject
          </label>
          <input
            id="ticket-subject"
            type="text"
            required
            minLength={3}
            value={form.subject}
            onChange={(e) => onChangeForm({ ...form, subject: e.target.value })}
            placeholder="e.g., Network printer PRN-FL2-HP01 offline on 192.168.50.45"
            className="w-full rounded-xl border border-slate-700/80 bg-slate-950/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ticket-reporter">
              Reporter (Auto-Masked)
            </label>
            <input
              id="ticket-reporter"
              type="text"
              value={form.reporter}
              onChange={(e) => onChangeForm({ ...form, reporter: e.target.value })}
              placeholder="user@corp.example"
              className="w-full rounded-xl border border-slate-700/80 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ticket-channel">
              Intake Channel
            </label>
            <select
              id="ticket-channel"
              value={form.channel}
              onChange={(e) =>
                onChangeForm({ ...form, channel: e.target.value as TicketChannel })
              }
              className="w-full rounded-xl border border-slate-700/80 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
            >
              {CHANNELS.map((ch) => (
                <option key={ch} value={ch}>
                  {ch}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ticket-site">
              Affected Site
            </label>
            <input
              id="ticket-site"
              type="text"
              value={form.affected_site}
              onChange={(e) => onChangeForm({ ...form, affected_site: e.target.value })}
              placeholder="STORE-04-LYON"
              className="w-full rounded-xl border border-slate-700/80 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label
            className="mb-1 block text-xs font-medium text-slate-300"
            htmlFor="ticket-description"
          >
            Raw Incident Description
          </label>
          <textarea
            id="ticket-description"
            rows={7}
            required
            minLength={10}
            value={form.description}
            onChange={(e) => onChangeForm({ ...form, description: e.target.value })}
            placeholder="Paste raw incident report including IPs, hostnames, emails, or suspicious requests to observe live GDPR redaction & threat scoring..."
            className="w-full rounded-xl border border-slate-700/80 bg-slate-950/80 px-3.5 py-2.5 font-mono text-xs leading-relaxed text-slate-100 placeholder:text-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
        </div>

        <div className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-[11px] text-slate-400">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
          <span>
            Zero real corporate data policy: all IPv4/IPv6 addresses, hostnames, AD usernames,
            emails, phone numbers, and personal names are redacted locally before RAG/LLM triage.
          </span>
        </div>

        <button
          type="submit"
          disabled={isSubmitting || form.subject.trim().length < 3 || form.description.trim().length < 10}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-cyan-500/20 transition hover:from-cyan-400 hover:to-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Sanitizing, Scoring & Running Local RAG Triage...</span>
            </>
          ) : (
            <>
              <Send className="h-4 w-4" />
              <span>Analyze Ticket & Run Security Guard</span>
            </>
          )}
        </button>
      </form>
    </section>
  );
}
