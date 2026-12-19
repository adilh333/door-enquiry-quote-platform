# Door enquiry and quote platform

A runnable demonstration of a secure enquiry, quotation and decision-support platform for a **UK door manufacturer**. It is a portfolio project for an AI, data analytics and digital platform role. It is **not** a live company system.

Seed customers, enquiries, quotes and jobs are **synthetic** and labelled as such.

## What it demonstrates

- Separate **client** and **staff** portals on one FastAPI website
- Authentication with hashed passwords and JWT cookies
- Role-based permissions for client, sales, technical/design, manager and admin
- A 24/7 enquiry assistant with an approved question flow, guardrails and escalation
- A quotation workflow: enquiry → staff review → draft quote from rules → approval → sent, with an audit trail
- A management dashboard for pipeline, conversion, workload, lead times, waste and non-conformance
- Forecasting of enquiry volume, door demand and workload, with walk-forward backtesting against naive baselines
- A data repository with products, rules, customers, enquiries, quotes and jobs, plus data-quality checks
- Consent-led follow-up and customer segmentation
- KTP-style planning artefacts in [`docs/`](docs/)

## Architecture

```mermaid
flowchart LR
    subgraph Clients
      C[Client browser]
      S[Staff browser]
    end

    subgraph App[FastAPI application]
      P[HTML portals]
      API[JSON API /api/v1]
      AUTH[Auth and RBAC]
      AS[Enquiry assistant]
      Q[Quotation rules]
      D[Dashboard and alerts]
      F[Forecasting and backtest]
      DQ[Data-quality checks]
    end

    DB[(SQLite locally / Postgres-ready)]

    C --> P
    S --> P
    P --> AUTH
    API --> AUTH
    AUTH --> AS
    AUTH --> Q
    AUTH --> D
    AUTH --> F
    AUTH --> DQ
    AS --> DB
    Q --> DB
    D --> DB
    F --> DB
    DQ --> DB
```

More detail: [`docs/architecture.md`](docs/architecture.md).

## Quick start

Python 3.12 is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/generate_seed.py --reset
python scripts/generate_gantt.py
uvicorn app.main:app --reload --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

If the database is empty, the app also seeds synthetic data on startup when `SEED_ON_STARTUP=true`.

### Docker

```bash
cp .env.example .env
docker compose up --build
```

### Postgres

Set `DATABASE_URL` to a SQLAlchemy Postgres URL, for example:

```text
postgresql+psycopg://user:password@localhost:5432/door_platform
```

Install a Postgres driver before using that URL. Local development uses SQLite.

## Demo accounts

Local demonstration only. Password for every account: `DemoPass123!`

| Role | Email |
| --- | --- |
| Client | `client@example.com` |
| Sales | `sales@example.com` |
| Technical / design | `technical@example.com` |
| Manager | `manager@example.com` |
| Admin | `admin@example.com` |

## Enquiry assistant

The default assistant is a **deterministic rule-based flow** and needs no API key. It asks for door type, fire rating, dimensions, quantity, site and deadline, then writes a structured summary.

Guardrails:

- no binding prices or discounts
- no compliance or certification promises
- out-of-scope requests are refused
- complex or high-risk cases are escalated with a reason

Optional language-model support: set `LLM_API_KEY` (and optionally `LLM_API_BASE` and `LLM_MODEL`) in `.env`. The model may help interpret free text. Slot checks, guardrails and escalation remain in application code. If the model call fails, the rule-based flow continues.

## Tests

```bash
pytest -q
```

The suite covers authentication, permissions, the assistant, quotation workflow, forecasting and data quality.

## Planning artefacts

| Document | Purpose |
| --- | --- |
| [`docs/project-plan.md`](docs/project-plan.md) | Work packages and Mermaid Gantt chart |
| [`docs/gantt.png`](docs/gantt.png) | Generated Gantt image |
| [`docs/risk-register.md`](docs/risk-register.md) | Likelihood, impact, mitigation and owner |
| [`docs/requirements-and-process-map.md`](docs/requirements-and-process-map.md) | Current versus future enquiry-to-quote process |
| [`docs/testing-and-pilot-plan.md`](docs/testing-and-pilot-plan.md) | Staged testing and pilot |
| [`docs/knowledge-transfer-guide.md`](docs/knowledge-transfer-guide.md) | Role-based staff training |

## Mapping to the role duties

The job description asks for an AI-enabled platform covering enquiry capture, quotation, data, follow-up and operational decisions. This repository maps those duties as follows.

| Duty | Where it appears |
| --- | --- |
| 1. Personal development and KTP training | Out of scope for the software; noted in the project plan as a mobilisation task |
| 2. Project plan, Gantt, risk register, progress records | [`docs/project-plan.md`](docs/project-plan.md), [`docs/gantt.png`](docs/gantt.png), [`docs/risk-register.md`](docs/risk-register.md) |
| 3. Process mapping and requirements | [`docs/requirements-and-process-map.md`](docs/requirements-and-process-map.md) |
| 4. Secure website, portals, authentication, permissions, APIs | Client and staff portals, JWT auth, RBAC, `/api/v1`, permission tests |
| 5. 24/7 AI enquiry assistant | Approved flow, summaries, guardrails, escalation; rule-based fallback and optional LLM |
| 6. Data repository, integration structure, quality checks, product and compliance rules | SQL schema, seed generator, Data page, quality checks |
| 7. Live dashboards and operational indicators | Management dashboard: pipeline, conversion, workload, lead times, waste, NCR |
| 8. Forecasting and decision support | Forecasts page with backtesting, pressure-point and lead-time alerts, suggested actions |
| 9. Staged testing and piloting | Automated tests, CI, [`docs/testing-and-pilot-plan.md`](docs/testing-and-pilot-plan.md) |
| 10. Controlled release, segmentation, consent-led follow-up | Customer segments, consent controls, follow-up blocked without consent |
| 11. Training, guides and knowledge transfer | [`docs/knowledge-transfer-guide.md`](docs/knowledge-transfer-guide.md) |
| 12. Benefits, evaluation and dissemination | Proposed success measures in the project plan; honest limitations below |

## Screenshots

Captured from the running local app with synthetic data:

| Screen | File |
| --- | --- |
| Home | [`docs/screenshots/home.png`](docs/screenshots/home.png) |
| Sign in and demo accounts | [`docs/screenshots/login.png`](docs/screenshots/login.png) |
| Client portal | [`docs/screenshots/client_portal.png`](docs/screenshots/client_portal.png) |
| Assistant summary | [`docs/screenshots/assistant_summary.png`](docs/screenshots/assistant_summary.png) |
| Price guardrail | [`docs/screenshots/assistant_price_guardrail.png`](docs/screenshots/assistant_price_guardrail.png) |
| Staff dashboard | [`docs/screenshots/dashboard.png`](docs/screenshots/dashboard.png) |
| Forecast backtest | [`docs/screenshots/forecasts.png`](docs/screenshots/forecasts.png) |
| Quote sent with audit trail | [`docs/screenshots/quote_sent_audit.png`](docs/screenshots/quote_sent_audit.png) |
| Data repository | [`docs/screenshots/data_repository.png`](docs/screenshots/data_repository.png) |

Recreate them with the app running: `python scripts/capture_screenshots.py` (requires Playwright).

## Limitations

- Demonstration software, not a production deployment. HTTPS, secret rotation, backups and a production identity store are not included.
- SQLite is the default local database. Concurrent write load is limited.
- All operational history is synthetic. Forecast accuracy on real demand is unknown.
- Forecasting is univariate and illustrative. It does not model promotions, holidays or capacity calendars in detail.
- The assistant is a controlled flow, not an open-ended adviser. Optional LLM use is not evaluated here.
- Draft prices come from a small catalogue. They are indicative until a manager approves a quote.
- There is no live ERP, CAD or shop-floor integration.
- The platform does not certify fire performance or Building Regulations compliance.
- GDPR features are a starting point: consent flags, a privacy notice and consent-led follow-up. A live system would also need retention rules, subject-access export and a recorded lawful basis for each purpose.

## Licence

This repository is a portfolio demonstration. Use and adapt it with attribution if it helps your own learning.
