"use client";

import { useState } from "react";
import { Check, Copy, Lock, ShieldAlert, Terminal } from "lucide-react";
import type { PowerShellCommand } from "@/lib/types";

interface PowerShellPanelProps {
  commands: PowerShellCommand[];
  blockedCommands: string[];
}

export function PowerShellPanel({ commands, blockedCommands }: PowerShellPanelProps) {
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  const handleCopy = async (command: string, index: number) => {
    try {
      await navigator.clipboard.writeText(command);
      setCopiedIndex(index);
      setTimeout(() => {
        setCopiedIndex((prev) => (prev === index ? null : prev));
      }, 1800);
    } catch {
      // Clipboard API may be unavailable in non-HTTPS contexts
    }
  };

  return (
    <section className="rounded-2xl border border-slate-800 bg-[#0f172a]/90 p-5 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-emerald-400" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
            Verified Read-Only PowerShell 7 Commands
          </h3>
        </div>
        <span className="flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
          <Lock className="h-3 w-3" />
          <span>Non-Destructive Guardrail Passed</span>
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {commands.map((item, idx) => (
          <div
            key={`${item.title}-${idx}`}
            className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/90"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 bg-slate-900/70 px-3.5 py-2">
              <div>
                <p className="text-xs font-semibold text-slate-100">{item.title}</p>
                <p className="text-[11px] text-slate-400">{item.purpose}</p>
              </div>
              <button
                type="button"
                onClick={() => handleCopy(item.command, idx)}
                className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/50 hover:text-cyan-200"
              >
                {copiedIndex === idx ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    <span className="text-emerald-300">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>

            <pre className="overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-cyan-200">
              <code>PS&gt; {item.command}</code>
            </pre>

            {item.script_path && (
              <div className="border-t border-slate-800/70 bg-slate-900/40 px-3.5 py-1.5 font-mono text-[11px] text-slate-400">
                Full Signed-Ready Script:{" "}
                <span className="text-indigo-300">{item.script_path}</span>
              </div>
            )}
          </div>
        ))}
      </div>

      {blockedCommands.length > 0 && (
        <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-950/20 p-3 text-xs text-rose-200">
          <div className="flex items-center gap-1.5 font-semibold text-rose-300">
            <ShieldAlert className="h-4 w-4" />
            <span>
              Blocked {blockedCommands.length} Unsafe / Mutating Command(s) by Security Policy
            </span>
          </div>
          <p className="mt-1 text-[11px] text-rose-200/80">
            The read-only PowerShell guardrail stripped state-changing cmdlets before rendering.
          </p>
        </div>
      )}
    </section>
  );
}
