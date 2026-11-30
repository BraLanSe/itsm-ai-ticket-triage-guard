"use client";

import { BookMarked, Cpu, Database, Lock, ShieldCheck } from "lucide-react";
import type { HealthStatus } from "@/lib/types";

interface HeaderBarProps {
  health: HealthStatus | null;
  apiError: string | null;
}

export function HeaderBar({ health, apiError }: HeaderBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0b1120]/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400 shadow-lg shadow-cyan-500/10">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-semibold tracking-tight text-slate-100 sm:text-lg">
                ITSM AI Ticket Triage Guard
              </h1>
              <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                ResortOps SOC + L1
              </span>
            </div>
            <p className="text-xs text-slate-400">
              GDPR PII Masking · Field Lexicon Decoder · Decision-Tree RAG · Read-Only PowerShell
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-emerald-300">
            <Lock className="h-3.5 w-3.5" />
            <span className="font-medium">GDPR / NDA Shield</span>
          </div>

          {health ? (
            <>
              <div
                className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 ${
                  health.ollama_reachable
                    ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                    : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                }`}
              >
                <Cpu className="h-3.5 w-3.5" />
                <span className="font-medium">
                  {health.ollama_reachable
                    ? `Ollama (${health.ollama_model})`
                    : "Decision-Tree RAG Mode"}
                </span>
              </div>

              <div className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-slate-300">
                <Database className="h-3.5 w-3.5 text-indigo-400" />
                <span>
                  RAG: <strong>{health.knowledge_base_documents}</strong> KBs
                </span>
              </div>

              <div className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-slate-300">
                <BookMarked className="h-3.5 w-3.5 text-cyan-400" />
                <span>
                  Lexique: <strong>{health.lexicon_terms}</strong> termes
                </span>
              </div>
            </>
          ) : (
            <div className="flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-400" />
              <span>{apiError ? "Backend Disconnected" : "Connecting to FastAPI..."}</span>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
