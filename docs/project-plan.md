# Project plan

This is a KTP-style delivery plan for a secure enquiry, quotation and decision-support platform for a door manufacturer. Dates are an indicative 24-month associate plan for demonstration. They are not a live company schedule.

## Purpose

Improve how customer enquiries are captured, how quotations are prepared and approved, and how managers see pipeline, workload, lead times, waste and non-conformance. Embed a 24/7 assistant that clarifies requirements and escalates complex cases, without giving binding prices or compliance promises.

## Work packages

| ID | Work package | Outcome |
| --- | --- | --- |
| WP1 | Mobilise | Personal development plan, access, ways of working, baseline measures |
| WP2 | Process mapping and requirements | Current and future enquiry-to-quote maps, agreed requirements |
| WP3 | Data repository | Schema for products, rules, customers, enquiries, quotes and jobs; quality checks |
| WP4 | Secure portals and APIs | Client and staff portals, authentication, role permissions, audit trail |
| WP5 | AI enquiry assistant | Approved question flows, summaries, guardrails, escalation |
| WP6 | Quotation workflow | Draft from rules, approval, send, customer response |
| WP7 | Dashboards | Pipeline, conversion, workload, lead times, waste, non-conformance |
| WP8 | Forecasting and decision support | Demand, enquiry-volume and workload forecasts with backtesting and alerts |
| WP9 | Testing and pilot | Functional, usability, data-quality, security and performance tests |
| WP10 | Release, training and evaluation | Version 1 and 2, knowledge transfer, benefits review |

## Gantt chart

```mermaid
gantt
    title Door enquiry and quote platform — indicative KTP plan
    dateFormat  YYYY-MM-DD
    axisFormat  %b %Y

    section Mobilise
    Personal development plan and setup     :wp1, 2026-01-05, 21d
    Process mapping and requirements        :wp2, 2026-01-19, 42d

    section Build
    Data repository and quality checks      :wp3, 2026-02-16, 49d
    Secure portals, auth and APIs           :wp4, 2026-03-02, 70d
    AI enquiry assistant and guardrails     :wp5, 2026-04-13, 56d
    Quotation workflow and audit trail      :wp6, 2026-05-11, 42d
    Dashboards and operational indicators   :wp7, 2026-06-08, 42d
    Forecasting and decision support        :wp8, 2026-07-06, 49d

    section Embed
    Staged testing and pilot                :wp9, 2026-08-17, 42d
    Version 1 controlled release            :wp10, 2026-09-21, 28d
    Training and knowledge transfer         :wp11, 2026-10-05, 42d
    Version 2 improvements and evaluation   :wp12, 2026-11-02, 56d
    Final report and dissemination          :wp13, 2026-12-14, 28d
```

A generated chart image is stored at [gantt.png](gantt.png). Recreate it with `python scripts/generate_gantt.py`.

## Governance

- Local Management Committee reviews progress, risks and benefits at agreed intervals.
- Sales, technical/design, production and management staff join requirements workshops.
- Selected customers review the client portal and assistant wording.
- Changes to pricing rules, compliance wording and consent text need a named business owner.

## Success measures (proposed)

- Time from complete enquiry to approved quote.
- Share of enquiries captured with a structured summary.
- Escalation rate and time to first staff response on high-risk cases.
- Forecast error versus a naive baseline, reviewed monthly.
- Waste and non-conformance trends on completed jobs.
- Staff able to operate, monitor and update the system without the associate present.

## Records

Keep a task schedule, decision log, risk register, test log and training attendance. This repository holds the demonstration versions of those artefacts.
