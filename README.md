# ITSM AI Ticket Triage Guard

[![CI — Lint, Security Audit & Tests](https://github.com/BraLanSe/itsm-ai-ticket-triage-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/BraLanSe/itsm-ai-ticket-triage-guard/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Clean%20Architecture-009688?logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15%20%2B%20TypeScript-000000?logo=nextdotjs&logoColor=white)
![Ollama Local LLM](https://img.shields.io/badge/LLM-Ollama%20Local%20%2B%20RAG-6366F1)
![GDPR Privacy First](https://img.shields.io/badge/Privacy-GDPR%20PII%20Sanitized-10B981)
![PowerShell 7 Read-Only](https://img.shields.io/badge/PowerShell%207-Read--Only%20Verified-0284C7)

> **Full-stack DevSecOps & ITIL Service Desk automation platform** that ingests raw L1/On-Field support tickets, masks PII/GDPR data locally before inference, detects social engineering & privilege-bypass attacks, retrieves internal technical runbooks via local RAG (**ChromaDB** + **Ollama**), and outputs structured ITIL resolution sheets with verified **read-only PowerShell 7 diagnostic commands**.

---

## Architecture Overview (Clean Architecture / DDD)

```mermaid
flowchart LR
    User["Service Desk L1 / SOC Analyst<br/>(Next.js 15 Console)"] -->|POST /api/v1/triage| API["FastAPI REST Layer"]

    subgraph Backend["Backend (Clean Architecture / DDD)"]
        API --> Guard["Domain: SecurityGuard<br/>(Social Engineering &amp; Privilege Bypass Rules)"]
        API --> PII["Application: PIISanitizer<br/>(Regex + Lightweight NER Redaction)"]
        PII -->|Anonymized Text Only| RAG["Infrastructure: LocalRAGVectorStore<br/>(ChromaDB + Offline Embeddings)"]
        KB["Markdown Knowledge Base<br/>(9 Fictional ITSM Runbooks)"] --> RAG
        PII -->|Zero PII Payload| LLM["Infrastructure: OllamaTriageAdapter<br/>(llama3.2 / mistral + Demo Fallback)"]
        RAG -->|Top-K Runbooks| LLM
        Guard -->|Risk Score &amp; Verdict| LLM
        LLM --> PSGuard["Domain: Read-Only PowerShell Guardrail<br/>(Allowlist + Destructive Cmdlet Blocker)"]
    end

    PSGuard -->|Structured TriageResult JSON| User
    PS["/scripts/diagnostics/*.ps1<br/>(PowerShell 7 Non-Destructive Scripts)"] -.->|Referenced by Runbooks| User
```

---

## Key Capabilities

1. **Pre-Inference GDPR / PII Sanitization (`pii_sanitizer.py`)**
   - Deterministic regex + lightweight bilingual (EN/FR) NER rules automatically redact **IPv4/IPv6 addresses, internal hostnames & FQDNs, MAC addresses, emails, phone numbers, Active Directory `DOMAIN\user` accounts, payment cards/IBANs, and person names** *before* vector search or LLM inference.
   - Displays exact redacted entity counters and highlighted placeholders (`[IPV4_REDACTED]`, `[HOSTNAME_REDACTED]`, `[EMAIL_REDACTED]`, `[PERSON_REDACTED]`) in the SOC console.
2. **Cybersecurity & Social Engineering Guard (`security_guard.py`)**
   - Detects executive impersonation (CEO/CFO urgency & confidentiality coercion), MFA/2FA bypass demands, unapproved `Domain Admins` privilege escalation, consumer webmail mismatches, phishing lures, and unauthorized remote access tools (`AnyDesk`, `TeamViewer`).
   - Computes a **0–100 Risk Score**, classifies threat level (`LOW` / `MEDIUM` / `HIGH` / `CRITICAL`), and enforces a **hard SOC override** (`BLOCK_AND_ESCALATE_SOC`) that freezes fulfillment on high-confidence attacks.
3. **Local RAG Runbook Retrieval & Ollama Integration**
   - Pre-loads **9 synthetic Markdown ITSM procedures** (Retail POS/KDS outage, TCP/IP Network Printer port 9100, OneDrive sync loops, Active Directory lockout & RBAC, DisplayLink USB-C docking stations, Corporate VPN TLS/DNS, 802.1X Wi-Fi machine certificates, Outlook OST corruption, and SOC Social Engineering Containment) into a local **ChromaDB** vector store.
   - Connects natively to local **Ollama** (`llama3.2` or `mistral`), with an automatic **structured RAG demo fallback** when the Ollama daemon is offline so the full application is testable immediately on any machine.
4. **Strict Read-Only PowerShell 7 Verification**
   - Every PowerShell command emitted in a resolution sheet is validated by an allowlist/denylist policy engine permitting strictly non-destructive cmdlets (`Get-*`, `Test-NetConnection`, `Resolve-DnsName`, `dsregcmd /status`, `nltest /dsgetdc`) and blocking state-mutating commands or shell chaining.
   - Paired with 6 production-structured PowerShell 7 diagnostic scripts in [`scripts/diagnostics/`](scripts/diagnostics/) featuring `#Requires -Version 7.0`, comment-based help, `CmdletBinding()`, and `try/catch` error handling.

---

## Estimated Operational Impact Metrics (Service Desk & SOC)

| Operational KPI | Baseline (Manual L1 Triage) | With ITSM AI Ticket Triage Guard | Estimated Impact |
| :--- | :--- | :--- | :--- |
| **Mean Time to Triage (MTTT)** | ~8–12 min / ticket | **< 45 sec / ticket** | **~85% faster L1 pre-qualification** |
| **Misrouted Escalations (L1 -> L2)** | ~24% | **< 7%** (RAG-grounded routing) | **~70% reduction in ticket ping-pong** |
| **Social Engineering Catch Rate at Intake** | Ad-hoc analyst vigilance | **Automated 0–100 Risk Scoring + Hard Block** | **Immediate containment before AD/MFA changes** |
| **PII Exposure to AI Inference** | High risk with cloud LLMs | **0 bytes raw PII (Local Redaction + Local Ollama)** | **100% GDPR data minimization compliance** |
| **Destructive Command Risk** | Manual script copy/paste errors | **Strict Read-Only Guardrail Enforcement** | **Zero unintended host state mutations during L1 triage** |

*(Metrics are engineering projections modeled for a mid-size 500–2,000 seat retail/enterprise Service Desk.)*

---

## Project Structure

```text
itsm-ai-ticket-triage-guard/
├── .github/workflows/ci.yml           # Ruff lint, Pytest (Python 3.12), Next.js build, PS read-only audit
├── docker-compose.yml                 # Orchestrates FastAPI backend, Next.js 15 frontend, and Ollama
├── backend/
│   ├── Dockerfile                     # Python 3.12-slim non-root container
│   ├── pyproject.toml                 # Ruff & Pytest configuration
│   ├── requirements.txt               # FastAPI, Pydantic v2, httpx, ChromaDB, Pytest, Ruff
│   ├── app/
│   │   ├── core/config.py             # Environment configuration
│   │   ├── domain/                    # Pydantic models, Clean Architecture ports, SecurityGuard
│   │   ├── application/               # PIISanitizer & TicketTriageService orchestration
│   │   ├── infrastructure/            # Markdown KB loader, ChromaDB RAG store, Ollama adapter, mock tickets
│   │   └── api/routes.py              # Versioned REST endpoints (/api/v1/*)
│   └── tests/                         # Pytest suites (PII redaction, schema & guardrails, E2E API)
├── knowledge_base/                    # 9 fictional ITSM & SOC Markdown procedures
├── scripts/diagnostics/               # 6 read-only PowerShell 7 diagnostic scripts
└── frontend/                          # Next.js 15 + TypeScript + Tailwind CSS ITSM/SOC console
```

---

## Quick Start with Docker Compose

### 1. Clone and configure environment
```bash
git clone https://github.com/BraLanSe/itsm-ai-ticket-triage-guard.git
cd itsm-ai-ticket-triage-guard
cp .env.example .env
```

### 2. Launch the full stack (Frontend + Backend + Ollama)
```bash
docker compose up --build -d
```

### 3. (Optional) Pull a local Ollama model for live LLM inference
If you skip this step, the backend automatically runs in **Structured Demo Mode** using the local RAG knowledge base so you can test immediately without a GPU.
```bash
docker exec -it itsm-guard-ollama ollama pull llama3.2
# Or use mistral:
# docker exec -it itsm-guard-ollama ollama pull mistral
```

### 4. Access the application
- **ITSM / SOC Console UI:** http://localhost:3000
- **FastAPI Interactive OpenAPI Docs:** http://localhost:8000/docs
- **Health Endpoint:** http://localhost:8000/api/v1/health

---

## Local Development (Without Docker)

### Backend (Python 3.12+)
```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Run linting and tests:
```bash
cd backend
ruff check app tests
pytest
```

### Frontend (Node.js 22+ / Next.js 15)
```bash
cd frontend
npm install
npm run dev
```

---

## GDPR, Privacy & DevSecOps Compliance

- **100% Synthetic Mock Data:** Zero real corporate hostnames, IP ranges, employee identities, or proprietary runbooks exist anywhere in this repository. All examples use fictional entities (`northstar-retail.example`, `corp.example`, RFC 1918 private subnets).
- **Privacy by Design (GDPR Art. 5 & Art. 25):** Every incoming ticket is stripped of direct and indirect identifiers (`EMAIL`, `IPV4`, `IPV6`, `MAC_ADDRESS`, `HOSTNAME`, `USERNAME`, `PHONE`, `PERSON_NAME`, `CARD_OR_IBAN`) before touching the vector store or LLM prompt.
- **Zero Cloud Data Egress:** Designed for 100% on-premise execution via **Ollama** and local **ChromaDB** storage—no external AI API keys or SaaS inference endpoints are required.
- **Defense-in-Depth Guardrails:**
  - Deterministic security policy overrides LLM output whenever critical social engineering or MFA/admin bypass signals are detected.
  - Non-destructive PowerShell allowlist blocks hallucinated or injected state-modifying cmdlets (`Remove-*`, `Set-*`, `Restart-*`, `Invoke-Expression`, command chaining).
  - Containers run as dedicated non-root OS users (`appuser` / `nextjs`) with minimal base images.
  - Automated GitHub Actions CI enforces Python linting (`ruff`), unit/integration tests (`pytest`), TypeScript typechecking, production frontend builds, and static PowerShell read-only verification on every push.

---

## REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service readiness, Ollama connectivity, and RAG document count |
| `GET` | `/api/v1/samples` | Pre-filled synthetic ITSM & SOC demonstration tickets |
| `GET` | `/api/v1/kb` | List all indexed Markdown ITSM runbooks |
| `POST` | `/api/v1/sanitize` | Preview GDPR PII sanitization without invoking RAG/LLM |
| `POST` | `/api/v1/triage` | Execute end-to-end secure triage, RAG retrieval, and PowerShell validation |

---

## License

MIT License — built as a clean, privacy-first DevSecOps & IT Architecture portfolio project.
