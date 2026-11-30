import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ITSM AI Ticket Triage Guard | SOC & Service Desk Console",
  description:
    "GDPR-compliant ITSM incident triage, local RAG knowledge retrieval, social engineering detection, and read-only PowerShell diagnostics.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased selection:bg-cyan-500/30 selection:text-cyan-100">
        {children}
      </body>
    </html>
  );
}
