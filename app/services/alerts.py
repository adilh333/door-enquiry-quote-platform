from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import Enquiry, Job, Quote
from app.services.forecasting import weekly_series, backtest_series

WEEKLY_CAPACITY_DOORS = 80
LEAD_TIME_TARGET_DAYS = 28
WASTE_TARGET_PCT = 6.0
NCR_TARGET_PER_JOB = 0.4


def build_alerts(db: Session) -> list[dict]:
    alerts: list[dict] = []
    series = weekly_series(db)
    demand_values = [v for _, v in series["demand_doors"]]
    enquiry_values = [v for _, v in series["enquiry_volume"]]
    workload_values = [v for _, v in series["workload"]]

    demand_bt = backtest_series(demand_values)
    enquiry_bt = backtest_series(enquiry_values)
    workload_bt = backtest_series(workload_values)

    demand_forecast = demand_bt["models"][demand_bt["best_model"]]["forecast"]
    workload_forecast = workload_bt["models"][workload_bt["best_model"]]["forecast"]
    enquiry_forecast = enquiry_bt["models"][enquiry_bt["best_model"]]["forecast"]

    peak_demand = max(demand_forecast) if demand_forecast else 0
    if peak_demand > WEEKLY_CAPACITY_DOORS * 0.85:
        alerts.append(
            {
                "severity": "high" if peak_demand > WEEKLY_CAPACITY_DOORS else "medium",
                "area": "demand",
                "title": "Forecast demand approaching weekly capacity",
                "detail": (
                    f"Selected model {demand_bt['best_model']} forecasts a peak of "
                    f"{peak_demand:.0f} doors against capacity of {WEEKLY_CAPACITY_DOORS}."
                ),
                "action": (
                    "Review overtime or a second shift for fire-door lines, and "
                    "ask sales to flag long-lead items before promising dates."
                ),
            }
        )

    peak_enquiries = max(enquiry_forecast) if enquiry_forecast else 0
    recent_enquiries = enquiry_values[-4:] if enquiry_values else [0]
    recent_avg = sum(recent_enquiries) / max(len(recent_enquiries), 1)
    if peak_enquiries > recent_avg * 1.25 and peak_enquiries >= 4:
        alerts.append(
            {
                "severity": "medium",
                "area": "enquiry_volume",
                "title": "Enquiry volume expected to rise",
                "detail": (
                    f"Forecast peak of {peak_enquiries:.1f} enquiries per week "
                    f"versus a recent average of {recent_avg:.1f}."
                ),
                "action": (
                    "Roster extra sales cover for first response and keep the "
                    "assistant escalation queue under daily review."
                ),
            }
        )

    peak_workload = max(workload_forecast) if workload_forecast else 0
    if peak_workload > WEEKLY_CAPACITY_DOORS * 0.8:
        alerts.append(
            {
                "severity": "medium",
                "area": "workload",
                "title": "Workshop workload pressure point",
                "detail": f"Workload forecast peaks at {peak_workload:.0f} door-equivalents.",
                "action": (
                    "Sequence accepted jobs by deadline, and hold non-urgent "
                    "internal doors if fire-door slots are tight."
                ),
            }
        )

    jobs = db.query(Job).all()
    completed = [j for j in jobs if j.lead_time_days]
    if completed:
        avg_lead = sum(j.lead_time_days or 0 for j in completed) / len(completed)
        if avg_lead > LEAD_TIME_TARGET_DAYS:
            alerts.append(
                {
                    "severity": "high",
                    "area": "lead_time",
                    "title": "Average lead time above target",
                    "detail": (
                        f"Completed jobs average {avg_lead:.1f} days against a "
                        f"{LEAD_TIME_TARGET_DAYS}-day target."
                    ),
                    "action": (
                        "Identify jobs waiting on technical review, and split "
                        "standard FD30 work from bespoke sizes in the weekly plan."
                    ),
                }
            )

    waste_jobs = [j for j in jobs if j.waste_pct is not None]
    if waste_jobs:
        avg_waste = sum(j.waste_pct or 0 for j in waste_jobs) / len(waste_jobs)
        if avg_waste > WASTE_TARGET_PCT:
            alerts.append(
                {
                    "severity": "medium",
                    "area": "waste",
                    "title": "Waste above the operating target",
                    "detail": f"Average recorded waste is {avg_waste:.1f}% (target {WASTE_TARGET_PCT}%).",
                    "action": (
                        "Check cutting lists on non-standard widths and confirm "
                        "dimensions at technical review before manufacture."
                    ),
                }
            )

    ncr_total = sum(j.ncr_count for j in jobs)
    if jobs and (ncr_total / len(jobs)) > NCR_TARGET_PER_JOB:
        alerts.append(
            {
                "severity": "high",
                "area": "non_conformance",
                "title": "Non-conformance rate above target",
                "detail": (
                    f"{ncr_total} NCRs across {len(jobs)} jobs "
                    f"({ncr_total / len(jobs):.2f} per job)."
                ),
                "action": (
                    "Hold a short quality stand-up on the top defect type and "
                    "require photo evidence at goods-in for ironmongery."
                ),
            }
        )

    stale = (
        db.query(Enquiry)
        .filter(Enquiry.status.in_(["submitted", "in_review", "escalated"]))
        .all()
    )
    overdue = [
        e
        for e in stale
        if e.created_at and e.created_at.date() <= date.today() - timedelta(days=3)
    ]
    if overdue:
        alerts.append(
            {
                "severity": "medium",
                "area": "pipeline",
                "title": "Enquiries waiting more than three days",
                "detail": f"{len(overdue)} enquiries are still awaiting review.",
                "action": "Assign owners in the staff queue and clear escalations first.",
            }
        )

    pending_quotes = db.query(Quote).filter(Quote.status == "pending_approval").count()
    if pending_quotes:
        alerts.append(
            {
                "severity": "low",
                "area": "quotes",
                "title": "Quotes waiting for manager approval",
                "detail": f"{pending_quotes} quote(s) are pending approval.",
                "action": "A manager should approve or return drafts before sales send them.",
            }
        )

    if not alerts:
        alerts.append(
            {
                "severity": "low",
                "area": "operations",
                "title": "No pressure-point threshold breached",
                "detail": "Current forecasts and quality indicators are within configured targets.",
                "action": "Continue weekly review of the dashboard and forecast backtest.",
            }
        )
    return alerts
