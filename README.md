# Kuwenta

**An AI back office for Philippine small businesses, sold through their accountants.**

> *Kuwenta* is a working name (Filipino for "account" / "the count"). Check trademark and domain availability before you launch under it.

Business owners send photos of their receipts, sales notebooks and supplier invoices through Messenger, Viber or a web app. Kuwenta reads them, turns them into structured bookkeeping entries and keeps sales, expenses and inventory up to date. The owner's accountant or bookkeeper reviews and approves everything from one dashboard covering all of their clients, so they stop hand-encoding receipts.

## Status

**MVP code is in this repo and runs locally.** What works today:

- Firm sign-up/sign-in, default chart of accounts, client businesses
- Intake from the web dashboard, an owner upload link (no login), and Messenger (link code + attachments)
- Extraction pipeline: Azure Document Intelligence + Azure OpenAI when configured, with a local fallback (plain-text reader + rule-based parser) so you can develop with no Azure keys
- Categorization (vendor memory → keyword rules → LLM hint → default), confidence scores, flags, duplicate detection
- Review queue (least confident first), side-by-side original, edit / approve / reject, correction log, vendor memory learning
- Ledger, Excel/CSV export, weekly/monthly owner summary (API + Messenger send command)
- Audit log, per-firm tenancy checks, upload type/size checks, Messenger signature verification
- 16 automated tests, an eval script, CI workflow, Dockerfiles, docker-compose, and an Azure Bicep starting point

**Not built yet** (see Roadmap): Viber, inventory, accounting-software export templates, PostgreSQL row-level security, MFA, Service Bus queue.

---

## Table of contents

1. [The problem](#the-problem)
2. [The solution](#the-solution)
3. [Who it's for](#who-its-for)
4. [Business model](#business-model)
5. [Product scope](#product-scope)
6. [How it works](#how-it-works)
7. [Architecture](#architecture)
8. [Data model](#data-model)
9. [API overview](#api-overview)
10. [Repository structure](#repository-structure)
11. [Getting started](#getting-started)
12. [Configuration](#configuration)
13. [Security, privacy and compliance](#security-privacy-and-compliance)
14. [Quality and accuracy](#quality-and-accuracy)
15. [Metrics](#metrics)
16. [Validation plan](#validation-plan)
17. [Roadmap](#roadmap)
18. [Risks and mitigations](#risks-and-mitigations)
19. [Open questions](#open-questions)

---

## The problem

**For the business owner**
- Records live in paper notebooks, plastic bags of receipts and phone photos.
- Owners don't know their real profit, cash position or which stock is running low.
- Most owners want better tools but don't adopt them. Software feels complex, expensive or built for bigger companies.

**For the accountant / bookkeeper**
- Most of the billable month goes to *encoding*: reading crumpled receipts and typing them into spreadsheets or accounting software.
- Clients send documents late, incomplete and in every format imaginable.
- Encoding is low-value work. It limits how many clients one bookkeeper can serve and squeezes margins.

## The solution

Kuwenta handles the encoding and leaves the judgment to the accountant.

| Owner gets | Accountant gets |
|---|---|
| Snap a photo and send it in the chat app they already use | Every client's documents already extracted and categorized |
| A simple weekly summary: sales, expenses, estimated profit | A review queue: approve, fix or reject each entry |
| Low-stock alerts from supplier invoices and sales | Clean ledgers exportable to Excel / their accounting software |
| No new software to learn | More clients served per bookkeeper, at higher margin |

## Who it's for

**Primary buyer: small accounting and bookkeeping practices**
- Solo CPAs, bookkeepers and small firms serving 20–150 MSME clients.
- They pay for Kuwenta, onboard their clients onto it and act as the human reviewer.

**End users: micro and small business owners (MSMEs)**
- Retail stores, small food businesses, online sellers, service shops and similar businesses with steady paper or photo-based records.
- Don't pay directly in the first version. The accountant bundles Kuwenta into their service.

**Why go through accountants?**
- One sale brings dozens of businesses.
- Accountants feel the encoding pain every month and have budget for tools that save hours.
- Owners already trust their accountant, so adoption follows the recommendation.

## Business model

> Placeholder figures. Set the real prices from validation interviews (see [Validation plan](#validation-plan)).

| Plan | For | Price (hypothesis) | Includes |
|---|---|---|---|
| **Pilot** | First 3–5 firms | Free or heavily discounted for 60 days | Up to 10 client businesses, direct support |
| **Practice** | Solo bookkeepers | ₱___ per client business / month | Unlimited documents within fair use, review dashboard, exports |
| **Firm** | Firms with staff | ₱___ per client / month + ₱___ per staff seat | Multiple reviewers, roles, audit log, priority support |

**Unit economics to track**
- AI cost per processed document (OCR + LLM) vs. price per client per month
- Documents per client per month (median and p90)
- Reviewer minutes saved per client per month

## Product scope

### MVP (version 1)
- [x] Accountant sign-up, firm workspace, invite client businesses
- [x] Client onboarding via link → connect Messenger **or** use the web upload page
- [x] Document intake: photos and PDFs of receipts, invoices, handwritten sales notebook pages
- [x] Extraction: date, vendor/customer, line items, amounts, VAT (if present), payment method, document type
- [x] Auto-categorization into a chart of accounts (default template, editable per firm)
- [x] Confidence scoring on every field
- [x] **Review queue**: accountant sees the original image side by side with the extracted entry, then approves, edits or rejects
- [x] Ledger view per client (approved entries only)
- [x] Export to `.xlsx` / `.csv`
- [x] Weekly owner summary sent back through chat: sales, expenses, estimated profit

### Version 2
- [ ] Viber intake
- [ ] Inventory tracking from supplier invoices + sales entries, with low-stock alerts
- [x] Duplicate detection (same receipt sent twice)
- [x] Learning from corrections: per-client vendor → category memory
- [ ] Export templates for popular accounting software used by PH firms
- [ ] Month-end checklist per client ("12 days missing sales records")

### Later
- [ ] Owner-facing mobile app
- [ ] Bank / e-wallet statement import and reconciliation
- [ ] Report templates for local filing workflows (built with partner accountants; see [Risks](#risks-and-mitigations))
- [ ] Other verticals (clinics, wholesalers, freelancers) reusing the same pipeline

### Explicitly out of scope for v1
- Filing taxes or submitting anything to government systems on the client's behalf
- Payroll
- Anything that posts to the ledger without human approval

## How it works

```
 Owner                     Kuwenta                                  Accountant
 ─────                     ───────                                  ──────────
 📷 sends photo  ──►  1. Intake (Messenger / web)
                      2. Store original in Blob Storage
                      3. Classify document type
                      4. OCR + layout (Azure AI Document Intelligence)
                      5. LLM structuring → JSON entry (schema-validated)
                      6. Categorize to chart of accounts
                      7. Score confidence, flag duplicates/anomalies
                      8. Push to review queue  ───────────────►  🔍 Review & approve
                                                                     │
                      9. Approved entry → ledger  ◄──────────────────┘
 📊 weekly summary ◄─ 10. Summaries, exports, alerts
```

**Main design rule:** the AI proposes and a person decides. Nothing reaches the ledger without approval. In later versions, high-confidence entries from trusted vendors can be batch-approved.

## Architecture

| Layer | Choice | Why |
|---|---|---|
| Frontend (accountant dashboard + owner upload page) | Next.js 15 + TypeScript, plain CSS | Fast to build, few dependencies |
| API | FastAPI (Python) | Same language as the AI pipeline, async, typed with Pydantic |
| Background jobs | Python worker polling PostgreSQL (`FOR UPDATE SKIP LOCKED`) | No extra infrastructure at pilot scale; swap for Azure Service Bus later without changing the pipeline |
| Database | PostgreSQL (SQLite for tests/quick local dev) | Relational ledger data, JSONB for raw extraction |
| File storage | Local disk (dev) or Azure Blob Storage | Original images/PDFs, private container |
| OCR / layout | Azure AI Document Intelligence (prebuilt receipt / invoice) | Strong on receipts and invoices |
| Structuring | Azure OpenAI (structured outputs, JSON schema) or rule-based parser | Turns OCR text into a validated entry |
| Chat intake | Meta Messenger Platform webhooks | Meet owners where they already are |
| Auth | Email + password (scrypt) with JWT sessions | Simple for the pilot; move to Entra External ID later |
| Hosting | Azure Container Apps (API + worker), any Node host for the web app | Scale to zero early on |

```
┌──────────────┐   webhook   ┌──────────────┐  insert   ┌──────────────────┐
│ Messenger /  │────────────►│   FastAPI    │──────────►│ documents table  │
│ Web upload   │             │   (API)      │           │ status=received  │
└──────────────┘             └──────┬───────┘           └────────┬─────────┘
                                    │                            ▼
┌──────────────┐   REST      ┌──────┴───────┐           ┌──────────────────┐
│  Next.js     │◄───────────►│  PostgreSQL  │◄──────────│ Extraction worker│
│  dashboard   │             └──────────────┘           │  • Doc Intel     │
└──────────────┘                    ▲                   │  • Azure OpenAI  │
                                    │                   │  • Categorizer   │
                             ┌──────┴───────┐           └────────┬─────────┘
                             │ Blob Storage │◄───────────────────┘
                             └──────────────┘
```

## Data model

Core tables (simplified; see `apps/api/kuwenta/models.py`):

```
firms              (id, name, plan, created_at)
users              (id, firm_id, email, role[owner|reviewer|admin])
client_businesses  (id, firm_id, name, tin_optional, industry, chat_channel, chat_user_ref)
accounts           (id, firm_id, code, name, type[income|expense|asset|liability|equity])
documents          (id, client_id, source[messenger|web|viber], blob_path, mime,
                    doc_type, status[received|processing|needs_review|approved|rejected|failed],
                    sha256, received_at)
extractions        (id, document_id, model_versions JSONB, raw_ocr JSONB,
                    structured JSONB, field_confidence JSONB, created_at)
entries            (id, client_id, document_id, date, counterparty, description,
                    amount, vat_amount, account_id, payment_method,
                    status[proposed|approved|rejected], approved_by, approved_at)
entry_lines        (id, entry_id, item, qty, unit_price, amount)
corrections        (id, entry_id, field, old_value, new_value, user_id, created_at)
vendor_memory      (id, client_id, vendor_normalized, account_id, hits)
audit_log          (id, firm_id, actor_id, action, target, payload JSONB, at)
```

- **Tenancy:** every query is scoped by `firm_id` in application code (covered by tests). Adding PostgreSQL row-level security as a second layer is on the roadmap.
- **Corrections** are training signal: they feed `vendor_memory` and evaluation sets.

## API overview

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/register`, `/auth/login` | Create a firm workspace / sign in (returns a JWT) |
| `GET` | `/auth/me`, `/accounts` | Current user, chart of accounts |
| `GET/POST` | `/clients`, `/clients/{id}` | List, create and view client businesses |
| `GET/POST` | `/public/upload/{token}` | Owner upload page (no login; token is the secret) |
| `GET/POST` | `/webhooks/messenger` | Webhook verification and incoming messages |
| `POST` | `/clients/{id}/documents` | Web upload |
| `GET` | `/review-queue?client_id=&status=` | Entries awaiting review |
| `GET` | `/documents/{id}`, `/documents/{id}/file` | Extraction details; original file (auth required) |
| `PATCH` | `/entries/{id}` | Edit fields on a proposed entry |
| `POST` | `/entries/{id}/approve` | Approve → post to ledger |
| `POST` | `/entries/{id}/reject` | Reject with reason |
| `GET` | `/clients/{id}/ledger?from=&to=` | Approved entries |
| `GET` | `/clients/{id}/export?format=xlsx` | Export ledger |
| `GET` | `/clients/{id}/summary?period=week` | Owner summary data |

## Repository structure

```
kuwenta/
├── apps/
│   ├── api/                      # Python package shared by API and worker
│   │   ├── kuwenta/
│   │   │   ├── main.py           # FastAPI app
│   │   │   ├── config.py         # settings from env
│   │   │   ├── models.py         # SQLAlchemy models
│   │   │   ├── schemas.py        # Pydantic schemas
│   │   │   ├── routers/          # auth, clients, documents, review, ledger, webhooks
│   │   │   ├── pipeline/         # ocr, structuring, categorize, confidence, process
│   │   │   ├── prompts/          # versioned LLM prompt + JSON schema
│   │   │   ├── services/         # intake, messenger, summary, seed, serialize
│   │   │   ├── worker.py         # extraction worker
│   │   │   └── cli.py            # init-db, demo, send-summaries
│   │   ├── migrations/           # Alembic
│   │   ├── tests/                # pytest
│   │   └── Dockerfile
│   └── web/                      # Next.js dashboard + owner upload page
│       ├── app/                  # /login, /review, /clients, /clients/[id], /upload/[token]
│       ├── components/
│       ├── lib/api.ts
│       └── Dockerfile
├── workers/extraction/           # worker Dockerfile (code lives in apps/api/kuwenta)
├── evals/
│   ├── datasets/receipts_v1/     # sample documents + labels.json
│   └── run_evals.py              # field-level accuracy report
├── infra/main.bicep              # Azure starting point
├── .github/workflows/ci.yml      # tests, evals, web build
├── docker-compose.yml
└── README.md
```

## Getting started

### Option A: quickest (no Docker, no Azure)

Needs Python 3.12+ and Node 20+.

```bash
# API + worker
cd apps/api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # set AUTH_SECRET; everything else is optional
python -m kuwenta.cli demo           # creates SQLite DB, demo firm, 6 sample documents
python -m kuwenta.worker --once      # processes them
uvicorn kuwenta.main:app --reload    # http://localhost:8000/docs

# Web (new terminal)
cd apps/web
npm install
npm run dev                          # http://localhost:3000
```

Sign in with `demo@example.com` / `demo-password-123`. Keep `python -m kuwenta.worker` running in a third terminal to process new uploads.

Without Azure keys, the local fallback reads `.txt` files directly and parses them with rules. To read real photos and PDFs, add `DOCINTEL_ENDPOINT` and `DOCINTEL_KEY` (or `pip install pytesseract pillow` plus the Tesseract binary for a rough offline option). Add the `AOAI_*` settings to switch structuring to Azure OpenAI.

### Option B: Docker (PostgreSQL + Azurite)

```bash
docker compose up --build
docker compose exec api python -m kuwenta.cli demo
```

Open http://localhost:3000.

### Messenger

1. Create a Meta app with Messenger and a test Page.
2. Set `MESSENGER_VERIFY_TOKEN`, `MESSENGER_PAGE_TOKEN`, `MESSENGER_APP_SECRET`.
3. Expose the API (e.g. `ngrok http 8000`) and set the webhook to `https://<tunnel>/webhooks/messenger`, subscribed to `messages`.
4. The owner sends their business's link code (shown on the client page, e.g. `KW-1A2B3C`) to the Page, then sends photos.
5. Weekly summaries: run `python -m kuwenta.cli send-summaries` on a schedule (e.g. a Container Apps job every Monday).

### Tests and evals

```bash
cd apps/api && python -m pytest -q
cd ../.. && python evals/run_evals.py --dataset evals/datasets/receipts_v1
```

The bundled eval set is 6 clean text samples, there to prove the harness works. Accuracy on real photos will be lower. Build a real eval set from consented pilot documents before you quote any accuracy number.

## Configuration

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `BLOB_CONNECTION_STRING` | Azure Blob / Azurite connection |
| `BLOB_CONTAINER` | Container for original documents |
| `STORAGE_BACKEND` | `local` (disk) or `azure` (Blob) |
| `CORS_ORIGINS` | Comma-separated web origins allowed to call the API |
| `DOCINTEL_ENDPOINT` / `DOCINTEL_KEY` | Azure AI Document Intelligence |
| `AOAI_ENDPOINT` / `AOAI_KEY` / `AOAI_DEPLOYMENT` | Azure OpenAI |
| `MESSENGER_VERIFY_TOKEN` / `MESSENGER_PAGE_TOKEN` / `MESSENGER_APP_SECRET` | Messenger webhook + signature check |
| `AUTH_SECRET` | JWT signing key, 32+ random characters |
| `CONFIDENCE_AUTO_FLAG` | Below this, a field is highlighted for review (default `0.85`) |

Full list with defaults: `apps/api/.env.example`.

Never commit `.env`. In Azure, use Key Vault + managed identity instead of keys where possible.

## Security, privacy and compliance

Kuwenta holds financial records of businesses and, on some receipts, personal information. Treat it as sensitive from day one.

- **Philippine Data Privacy Act of 2012 (RA 10173):** Kuwenta acts as a personal information *processor* on behalf of the accountant/business. Before launch, confirm current National Privacy Commission obligations (registration, DPO, breach notification, data sharing agreements) with a lawyer.
- **Agreements:** data processing agreement with each firm; clear terms on who owns the data (the client business does).
- **Encryption:** TLS everywhere; encryption at rest for Postgres and Blob; private containers, short-lived SAS URLs.
- **Access:** firm-scoped queries (built), audit log of views/edits/approvals/exports (built); row-level security, roles and MFA (to do before paid launch).
- **AI data handling:** use Azure OpenAI with data not used for model training; don't log full document contents in plain-text logs.
- **Messenger:** verify webhook signatures; tell owners in plain language what happens to what they send.
- **Retention:** configurable per firm; deletion on request; backups with tested restore.
- **Tax rules:** Kuwenta organizes records; it does **not** give tax advice or file returns. Any report formats meant for local filing are built and verified *with* partner accountants, and labeled for accountant review.

## Quality and accuracy

- **Human approval gate:** no entry is posted without review in v1.
- **Field-level confidence:** combines OCR confidence, schema validation, arithmetic checks (line items sum to total, VAT math) and LLM self-consistency.
- **Deterministic checks first:** dates in range, totals reconcile, duplicate hash/near-duplicate detection, plausible amounts per client history.
- **Eval set:** a labeled set of real (consented) and synthetic Philippine receipts, invoices and handwritten sales pages. Track field accuracy per document type on every prompt/model change.
- **Prompt and model versioning:** stored on each `extraction` row so any entry can be traced to the exact pipeline that produced it.

## Metrics

| Metric | Target (initial) |
|---|---|
| Field-level extraction accuracy (amount, date, vendor) | ≥ 95% on printed receipts |
| Share of entries approved with no edits | ≥ 70% by end of pilot |
| Median reviewer time per document | < 15 seconds |
| Encoding hours saved per client / month (self-reported) | Measure in pilot |
| Document → review-ready latency (p90) | < 2 minutes |
| AI cost per document | Well under price per client ÷ docs per client |
| Pilot → paid conversion | ≥ 2 of first 5 firms |

## Validation plan

Validate before building the full MVP:

1. **Interviews (week 1–2):** 10–15 bookkeepers / small accounting firms serving MSMEs.
   - How do clients send you documents today?
   - How many hours per client per month go to encoding?
   - What software do you post entries into?
   - What would make you trust an AI-extracted entry?
   - What would you pay per client per month to cut encoding time in half?
2. **Landing page + pilot offer:** pitch page with a pilot sign-up form. Goal: 3 firms commit to a pilot.
3. **Concierge test:** for one firm, process a week of real documents with a rough script plus manual cleanup. Measure accuracy and time saved before building the dashboard.
4. **Go / no-go:** continue if firms report meaningful time savings and at least one agrees to pay after the pilot.

## Roadmap

| Phase | Timeline | Outcome |
|---|---|---|
| 0. Validate | Weeks 1–3 | Interviews, landing page, 3 pilot commitments |
| 1. MVP | Weeks 4–10 | Web upload + Messenger intake, extraction, review queue, ledger, export |
| 2. Pilot | Weeks 11–18 | 3–5 firms, ~50 client businesses, weekly accuracy reviews |
| 3. Paid launch | Month 5–6 | Pricing live, onboarding self-serve, Viber intake |
| 4. Expand | Month 7+ | Inventory, vendor memory, accounting-software exports, second vertical |

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Handwritten / damaged documents extract poorly | Human review gate; ask owner to retake via chat when confidence is low; track per-type accuracy |
| Accountants don't trust AI output | Side-by-side original view, confidence highlights, audit trail, never auto-post in v1 |
| Owners don't send documents consistently | Chat-based intake, gentle reminders, weekly summary as the reward for sending |
| Tax/reporting rules change | Don't hard-code filing logic; build report templates with partner accountants; label outputs for accountant review |
| Low willingness to pay | Charge accountants (not micro-owners); price against hours saved; validate before building |
| AI cost spikes | Route simple printed receipts to cheaper models; cache vendor categorizations; monitor cost per document |
| Data breach | Least privilege, RLS, encryption, MFA, audit logs, incident plan |
| Platform dependency (Meta) | Web upload always available; add Viber; keep intake adapters swappable |

## Open questions

- Which accounting software do target firms post into most often, and what import formats do they accept?
- Per-client pricing vs. per-document pricing: which do accountants prefer?
- Which business types produce the most documents and the most encoding pain?
- Should owners eventually get their own paid tier, or stay bundled through the accountant?

---

*Status: MVP code, pre-validation. Pricing, targets and timelines are hypotheses to test, not commitments.*
