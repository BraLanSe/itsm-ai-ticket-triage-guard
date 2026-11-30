# ITSM AI Ticket Triage Guard

[![CI — Lint, Security Audit & Tests](https://github.com/BraLanSe/itsm-ai-ticket-triage-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/BraLanSe/itsm-ai-ticket-triage-guard/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Clean%20Architecture-009688?logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15%20%2B%20TypeScript-000000?logo=nextdotjs&logoColor=white)
![Ollama Local LLM](https://img.shields.io/badge/LLM-Ollama%20Local%20%2B%20RAG-6366F1)
![GDPR & NDA Privacy First](https://img.shields.io/badge/Privacy-GDPR%20%2B%20NDA%20Sanitized-10B981)
![PowerShell 7 Read-Only](https://img.shields.io/badge/PowerShell%207-Read--Only%20Verified-0284C7)

> **Full-stack DevSecOps & ITIL Service Desk decision-tree automation platform** modeled on real-world multi-site Resort & Retail operations (**ResortOps / ParkOps** fictional environment). Ingests raw L1/On-Field support tickets, masks PII/GDPR data locally before inference, decodes field business acronyms (`LBR`, `TFD`, `POS`, `TPE`, `NOD`, `CI`, `F/O`, `MBAM`, `MyID`) via an embedded **Lexicon Resolver**, detects social engineering & IAM/AD procedure bypass attempts, retrieves domain-specialized RAG decision trees (**ChromaDB** + **Ollama**), and outputs structured ITIL resolution sheets with exact **CMDB CI**, **case-normalized escalation group**, **mandatory escalation prerequisites**, **chronological N1 checklist**, and **read-only PowerShell 7 diagnostics**.

---

## Architecture Overview (Clean Architecture / DDD)

```mermaid
flowchart LR
    User["Service Desk L1 / SOC Analyst<br/>(Next.js 15 Console)"] -->|POST /api/v1/triage| API["FastAPI REST Layer"]

    subgraph Backend["Backend (Clean Architecture / DDD)"]
        API --> Guard["Domain: SecurityGuard<br/>(Social Engineering &amp; IAM/AD Bypass Rules)"]
        API --> PII["Application: PIISanitizer<br/>(Regex + Lightweight NER Redaction)"]
        PII -->|Anonymized Text Only| Lex["Application: LexiconResolver<br/>(Field Acronym Expansion: LBR, TPE, TFD, NOD, F/O)"]
        Lex -->|Lexicon-Enriched Query| RAG["Infrastructure: LocalRAGVectorStore<br/>(ChromaDB + Decision-Tree Runbooks)"]
        KB["Anonymized Knowledge Base<br/>(10 Decision Trees + lexicon.json + escalation_groups.json)"] --> RAG
        Lex -->|Zero PII Payload| LLM["Infrastructure: OllamaTriageAdapter<br/>(llama3.2 / mistral + Decision-Tree Fallback)"]
        RAG -->|Top-K Runbooks| LLM
        Guard -->|Risk Score &amp; Verdict| LLM
        LLM --> Norm["Canonical Group Casing &amp;<br/>Read-Only PowerShell Guardrail"]
    end

    Ingest["scripts/ingest_kb.py<br/>(Local .xlsx -> NDA/GDPR Anonymized KB)"] -.->|Offline Ingestion| KB
    Norm -->|Structured TriageResult JSON| User
    PS["/scripts/diagnostics/*.ps1<br/>(PowerShell 7 Non-Destructive Scripts)"] -.->|Referenced by Runbooks| User
```

---

## Key Capabilities

1. **Offline NDA/GDPR Workbook Ingestion (`scripts/ingest_kb.py`)**
   - Reads a 12-sheet local ITSM Excel matrix (`.xlsx`, strictly excluded via `.gitignore`) and generates a 100% anonymized **ResortOps / ParkOps** knowledge base (`lexicon.json`, `escalation_groups.json`, and domain decision-tree Markdown runbooks).
   - Replaces all client identifiers, internal URLs, nominative emails, and real phone numbers with synthetic placeholders (`https://itsm.resortops.local/...`, `support@resortops.local`, `+33 1 00 00 00 00`) and includes `--verify-clean` + automated Pytest NDA leak enforcement.
2. **Business Lexicon Pre-Processing (`lexicon_resolver.py`)**
   - Automatically detects and decodes field acronyms (`LBR`, `TFD`, `POS`, `TPV`, `TPE`, `NOD`, `CI`, `F/O`, `R/C`, `MSR`, `CNC`, `ITOC`, `MBAM`, `MyID`, `LANA`, `Device ID`, `Kiosk UX12`, `VIP`) and enriches the vector search query *before* RAG retrieval.
3. **Domain-Specialized RAG Decision Trees & Canonical Group Normalization**
   - *Field Hardware & Payments (Monétique):* Revelation POS (`Offline`, hardware, MSR, receipt/kitchen printers), Kiosk UX12 (PAX A35), Wired PAX Q30 & Wi-Fi PAX A920 TPE, Tablets & Bluetooth EPSON printers (1 device vs entire site, wired vs Wi-Fi).
   - *IAM & Workstations:* MyID self-service vs Active Directory generic accounts, AD reactivation, AD computer domain/disabled checks, BitLocker MBAM 48-digit recovery unlock, VPN BIG-IP Edge Client, certificate-only Wi-Fi, Device ID & Menu LANA.
   - *Core Business Applications:* PMS OPERA Cloud, GuestPass unitary & batch production, Ticketing (`N° NOD`), VIP Priority Override (`euc-vip-support`), and 24/7 ITOC Major Incidents (`ops-datacenter-itoc`).
   - Strict lowercase canonical casing enforcement on escalation group codes (`euc-field-ops`, `euc-servicedesk-n1`, `euc-iam-security`, `euc-workstation`, `app-pos-support`, `app-monetique-support`, `ops-network`, `ops-datacenter-itoc`, `sec-soc-csirt`).
4. **Structured Triage Contract (Pydantic v2)**
   - Every `/api/v1/triage` response returns: `kb_reference`, `acronyms_detected`, `ci_to_use`, `n1_troubleshooting_steps`, `escalation_group`, `escalation_prerequisites`, `security_risk_alert`, and read-only verified `powershell_verification_cmd`.
5. **Pre-Inference GDPR Masking & SOC Guardrails**
   - Strips IPv4/IPv6, MAC addresses, internal hostnames, `DOMAIN\user` accounts, emails, phone numbers, financial numbers, and person names locally before AI inference.
   - Detects social engineering, executive/VIP impersonation, unauthorized AD reactivation / MFA disablement / BitLocker key elicitation, and unapproved remote tools (`AnyDesk`/`TeamViewer`), triggering an automatic hard block to `sec-soc-csirt`.

---

## Estimated Operational Impact Metrics (Service Desk & SOC)

| Operational KPI | Baseline (Manual L1 Triage) | With ITSM AI Ticket Triage Guard | Estimated Impact |
| :--- | :--- | :--- | :--- |
| **Mean Time to Triage (MTTT)** | ~8–12 min / ticket | **< 45 sec / ticket** | **~85% faster L1 pre-qualification** |
| **Escalation Rejections (Missing CI / Prerequisites)** | ~28% | **< 5%** (Mandatory CI + Checklist) | **~80% fewer ticket bounces** |
| **Misrouted Escalations (Group Casing / Scope Errors)** | ~24% | **< 6%** (Canonical Group Registry) | **~75% reduction in ping-pong** |
| **Social Engineering Catch Rate at Intake** | Ad-hoc analyst vigilance | **Automated 0–100 Risk Scoring + Hard Block** | **Immediate containment before AD/MFA changes** |
| **PII / NDA Exposure to AI Inference** | High risk with cloud LLMs | **0 bytes raw PII (Local Redaction + Local Ollama)** | **100% GDPR & NDA compliance** |

---

## Quick Start with Docker Compose

```bash
git clone https://github.com/BraLanSe/itsm-ai-ticket-triage-guard.git
cd itsm-ai-ticket-triage-guard
cp .env.example .env
docker compose up --build -d
```

Optional — pull a local Ollama model (if skipped, the backend runs immediately in **Decision-Tree RAG Mode**):
```bash
docker exec -it itsm-guard-ollama ollama pull llama3.2
```

- **ITSM / SOC Console UI:** http://localhost:3000
- **FastAPI Interactive OpenAPI Docs:** http://localhost:8000/docs
- **Health Endpoint:** http://localhost:8000/api/v1/health

---

## Offline Knowledge Base Ingestion & NDA Audit

```bash
# Ingest a local 12-sheet ITSM Excel matrix (never tracked by Git)
python scripts/ingest_kb.py --input "path/to/local_workbook.xlsx" --output knowledge_base

# Verify 0 real client tokens or PII leaks across /knowledge_base/
python scripts/ingest_kb.py --verify-clean
```

---

## Local Verification & Testing

```bash
# Backend lint, unit/integration tests, and automated NDA/GDPR leak audit
cd backend
ruff check app tests
pytest

# Frontend strict TypeScript check and Next.js 15 production build
cd frontend
npm install
npm run typecheck
npm run build
```

---

## License

MIT License — built as a clean, privacy-first DevSecOps & IT Architecture portfolio project using 100% synthetic ResortOps/ParkOps data.
