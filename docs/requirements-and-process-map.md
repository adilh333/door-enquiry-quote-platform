# Requirements and process map

## Stakeholders

- Customers and specifiers who raise door enquiries
- Sales staff who qualify demand and issue quotations
- Technical and design staff who review fire rating, size and site constraints
- Production staff who need a reliable view of workload and lead time
- Managers who approve quotes and act on dashboard alerts
- Administrators who maintain users, products, rules and data quality

## Current process (as-is)

Typical current flow in a door manufacturer that still relies on inboxes and spreadsheets:

```mermaid
flowchart TD
    A[Customer emails or phones] --> B[Sales copies details into a spreadsheet or CRM note]
    B --> C{Enough information?}
    C -->|No| D[Sales chases missing size, rating, quantity or site]
    D --> C
    C -->|Yes| E[Technical review if fire-rated or non-standard]
    E --> F[Sales builds a quote from memory, old quotes or a price list]
    F --> G[Informal approval]
    G --> H[Quote emailed as a PDF]
    H --> I[Follow-up depends on who remembers]
    I --> J[Won jobs passed to production with partial information]
```

Pain points:

- Enquiries arrive outside office hours and wait until the next working day.
- Requirements are incomplete, so quoting waits on clarification.
- Pricing and fire-rating knowledge sits with a few people.
- Managers cannot see pipeline, conversion, workload or quality in one place.
- Follow-up is inconsistent and consent is rarely recorded.

## Future process (to-be)

```mermaid
flowchart TD
    A[Customer signs in to the client portal] --> B[24/7 assistant uses the approved question flow]
    B --> C[Structured enquiry summary]
    C --> D{High risk or unclear?}
    D -->|Yes| E[Escalate to staff with a reason]
    D -->|No| F[Sales queue]
    E --> F
    F --> G[Sales review]
    G --> H[Technical review when fire rating, size or site requires it]
    H --> I[Draft quote from product and pricing rules]
    I --> J[Manager approval]
    J --> K[Quote sent to the client portal]
    K --> L{Customer decision}
    L -->|Accept| M[Job record for planning]
    L -->|Decline| N[Closed lost with reason]
    M --> O[Dashboard and forecasts update]
    C --> P[Consent recorded for follow-up]
```

## Functional requirements

1. Separate client and staff portals on one website.
2. Authentication with hashed passwords and role-based permissions for client, sales, technical, manager and admin.
3. Clients can create enquiries, view their own records, update consent and respond to sent quotes.
4. Staff can review, assign, technically assess and progress enquiries.
5. The assistant collects door type, fire rating, dimensions, quantity, site and deadline, then writes a structured summary.
6. The assistant refuses binding prices, compliance promises and out-of-scope requests.
7. Complex or high-risk cases escalate with a reason.
8. Draft quotes are calculated from products and pricing rules and remain indicative until approved.
9. Quote states: draft, pending approval, approved, sent, accepted or rejected, with an audit trail.
10. Managers see pipeline, conversion, workload, lead times, waste and non-conformance.
11. Forecasts cover enquiry volume, door demand and workload, with backtesting against naive baselines.
12. Alerts identify pressure points and suggest practical actions.
13. The data repository holds products, rules, customers, enquiries, quotes and jobs, with quality checks.
14. Customer segmentation and consent-led follow-up are recorded.
15. Demonstration data is synthetic and labelled.

## Non-functional requirements

- Local run with SQLite; Postgres-ready connection string.
- No secrets in source control.
- Permission tests in CI.
- UK English in the interface and documentation.
- Clear limitations: this is a demonstration platform, not a certified fire-safety or pricing system.

## Out of scope for Version 1

- Live ERP, CAD or machine integration
- Automated production scheduling
- Payment collection
- Certified compliance assessment
