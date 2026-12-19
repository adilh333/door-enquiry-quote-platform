# Testing and pilot plan

## Objectives

Show that Version 1 is usable, permission-safe and honest about what the assistant and forecasts can do, before a wider staff release.

## Test types

| Type | What is checked | Evidence |
| --- | --- | --- |
| Functional | Enquiry capture, review, draft quote, approval, send, customer response | Automated tests and a scripted walkthrough |
| Permission / security | Clients cannot open staff pages or other customers' enquiries; sales cannot approve; technical cannot price | `tests/test_permissions.py` and `tests/test_auth.py` |
| Assistant | Approved flow, structured summary, price and compliance refusals, out-of-scope refusal, escalation | `tests/test_assistant.py` |
| Data quality | Invalid prices, missing consent timestamps, incomplete enquiries | `tests/test_data_quality.py` and the admin quality run |
| Forecasting | Walk-forward backtest against naive last, seasonal naive and moving average | `tests/test_forecasting.py` and the forecasts page |
| Usability | A client can finish an enquiry; sales can progress it; a manager can approve | Pilot observation notes |
| Performance | Seeded dashboard and forecast pages return within a few seconds on a local machine | Informal timing during the pilot |

## Automated checks

```bash
pytest -q
```

CI runs the same suite on every push and pull request.

## Pilot design

1. **Dry run (internal):** admin, sales, technical and manager demo accounts complete one standard enquiry and one escalated FD60 hospital enquiry.
2. **Early adopters:** two sales users, one technical reviewer and one manager use the staff portal for two weeks on synthetic or anonymised cases.
3. **Client sample:** a small number of trusted customers try the assistant and comment on wording.
4. **Review:** log defects, confusing labels, false escalations and any wording that sounds like a promise.

## Entry criteria

- Demo accounts and synthetic seed data load cleanly.
- Permission tests pass.
- Assistant guardrail tests pass.
- Privacy notice and consent controls are visible.

## Exit criteria for Version 1

- No open high-severity permission or data-leak defects.
- Sales can produce a draft quote from a complete enquiry without editing the database.
- Managers can approve and sales can mark a quote sent.
- Forecast page shows backtest metrics against naive baselines.
- Training guide has been walked through with at least one person in each staff role.

## Issue handling

Record each issue with date, role, steps, expected result, actual result, severity and owner. Fix permission and guardrail defects before adding features. Re-run the automated suite after each fix.

## Pilot questions for staff

- Could you find the next action without help?
- Did the assistant summary save clarification time?
- Were any alerts useful enough to change the week's plan?
- Which rule or product was missing from the catalogue?
