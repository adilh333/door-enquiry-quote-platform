# Knowledge transfer and training guide

This guide is for staff who will operate the demonstration platform. It uses plain language and role-based tasks.

## Before you start

1. Copy `.env.example` to `.env` and set a local `SECRET_KEY`.
2. Install dependencies and start the app (see the README).
3. Sign in with a demo account. The password is listed on the sign-in page.
4. Remember that seeded customers, enquiries, quotes and jobs are **synthetic**.

## Who does what

| Role | Main tasks |
| --- | --- |
| Client | Start the assistant, submit an enquiry, update consent, accept or decline a sent quote |
| Sales | Review the queue, assign work, create a draft quote, submit it, send it after approval |
| Technical / design | Review fire rating, size and site notes; mark the enquiry ready to quote |
| Manager | Approve quotes, read the dashboard and forecasts, act on alerts |
| Admin | Maintain users, re-run data-quality checks, inspect the audit trail |

## Client: raise an enquiry

1. Sign in as the client.
2. Choose **Start 24/7 enquiry assistant**.
3. Answer the approved questions: door type, fire rating, dimensions, quantity, site, deadline and follow-up consent.
4. Check the summary and reply `confirm`.
5. If the case is high risk, the assistant escalates it. Staff will review it. The assistant will not give a price.

If you ask for a price or a compliance guarantee, the assistant will refuse and return to the question flow.

## Sales: from enquiry to sent quote

1. Open **Enquiries** and filter escalated or submitted items.
2. Open the record, read the summary and transcript, then **Mark in review**.
3. If technical input is needed, wait for technical review or add notes.
4. **Mark ready to quote**, then **Create draft quote from rules**.
5. Check the lines, lead time and notes. Submit for approval.
6. After a manager approves, **Mark as sent**.
7. Do not tell a customer that a draft figure is a final offer.

## Technical: review a case

1. Open enquiries in technical review or any fire-rated / non-standard case.
2. Check fire rating, dimensions and site type against the compliance rules on the Data page.
3. Record technical notes and mark the enquiry ready to quote when the specification is clear.
4. You cannot create or approve prices. That stays with sales and managers.

## Manager: approve and plan

1. Open quotes with status `pending_approval` and approve only after reading the enquiry.
2. Use the dashboard for pipeline, conversion, workload, lead time, waste and non-conformance.
3. Use forecasts to compare models with naive baselines. Treat the forecast as a planning prompt.
4. Read each alert's suggested action and decide whether to roster staff, split work or chase overdue enquiries.
5. Schedule follow-up only where follow-up consent is recorded.

## Admin: keep the repository usable

1. Check **Users** for the correct role on each account.
2. Review products, pricing rules and compliance rules on **Data**.
3. Run data-quality checks after catalogue changes.
4. Use the audit trail to see who drafted, approved or sent a quote.
5. Never put API keys or production passwords in the repository.

## Consent and segmentation

- Follow-up consent and marketing consent are separate.
- The customers page shows segment and consent.
- A follow-up cannot be scheduled without follow-up consent.
- Customers can change consent in the client portal.

## What the system will not do

- It will not certify that a door meets Building Regulations.
- It will not replace a technical review.
- It will not treat a forecast as a production order.
- Optional language-model support, if a key is set, still sits behind the same guardrails.

## Handover checklist

- [ ] Each role has signed in and completed its main task
- [ ] Sales and managers have walked through approval and send
- [ ] Admin has run data-quality checks
- [ ] Staff know where the risk register and process map live
- [ ] A named owner is recorded for pricing rules and consent wording
