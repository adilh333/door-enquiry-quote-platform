# Architecture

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

The assistant uses a deterministic approved flow by default. If `LLM_API_KEY` is set, a language model may help interpret free text, but slot validation, guardrails and escalation stay in application code.
