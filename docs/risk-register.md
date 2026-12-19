# Risk register

Likelihood and impact are scored Low / Medium / High. Owners are roles, not named individuals.

| ID | Risk | Likelihood | Impact | Mitigation | Owner |
| --- | --- | --- | --- | --- | --- |
| R1 | Staff do not trust assistant summaries and keep using unstructured email | Medium | High | Keep staff review in the workflow; show the transcript beside the summary; pilot with a small sales group | Sales lead |
| R2 | Assistant wording is read as a binding price or compliance promise | Medium | High | Guardrails refuse price and compliance questions; quotes stay draft until manager approval; legal review of customer-facing text | Manager |
| R3 | Role permissions are too wide and a client sees another customer's data | Low | High | Separate portals; enquiry queries scoped to `customer_id`; automated permission tests in CI | Admin |
| R4 | Product or pricing rules are incomplete, so draft quotes are wrong | Medium | High | Technical and sales sign-off of the catalogue; data-quality checks; quotes labelled indicative until approved | Technical lead |
| R5 | Synthetic or migrated data contains duplicates, missing consent timestamps or implausible sizes | Medium | Medium | Seed labels, quality checks, and a clean-up task before any live import | Admin |
| R6 | Follow-up is sent without a recorded consent basis | Medium | High | Consent-led follow-up; scheduling blocked without consent; privacy notice and client consent controls | Manager |
| R7 | Forecasts are treated as commitments and distort production plans | Medium | Medium | Show backtest error against naive baselines; present alerts as prompts for review, not automatic schedules | Manager |
| R8 | Optional LLM key is exposed or the model invents fields | Low | High | Key only in environment variables; rule-based fallback; structured validation after any model output | Admin |
| R9 | Pilot users cannot complete core tasks without the associate | Medium | Medium | Role-based training guide; short operating procedures; shadowing during the pilot | Associate |
| R10 | Scope grows into CAD, ERP or shop-floor integration before Version 1 is stable | High | Medium | Keep Version 1 to enquiry, quote, dashboard and forecast; log integration as Version 2 candidates | Manager |
| R11 | Lead-time or capacity alerts create noise and are ignored | Medium | Medium | Tune thresholds with production; review alerts weekly; retire unused alerts | Production lead |
| R12 | Security controls are sufficient for a demo but weak for production hosting | High | High | Document limitations; plan HTTPS, secret rotation, backups, penetration testing and a production identity store before live use | Admin |

Review this register at each Local Management Committee meeting and after the pilot.
