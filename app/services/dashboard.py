from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import Customer, Enquiry, Job, Quote


def dashboard_metrics(db: Session) -> dict:
    enquiries = db.query(Enquiry).all()
    quotes = db.query(Quote).all()
    jobs = db.query(Job).all()
    customers = db.query(Customer).all()

    pipeline = Counter(e.status for e in enquiries)
    quote_status = Counter(q.status for q in quotes)

    submitted = [e for e in enquiries if e.status != "assistant_in_progress"]
    won = [e for e in enquiries if e.status == "closed_won"]
    lost = [e for e in enquiries if e.status == "closed_lost"]
    decided = len(won) + len(lost)
    conversion = round((len(won) / decided) * 100, 1) if decided else 0.0

    open_workload = sum(
        (e.quantity or 0)
        for e in enquiries
        if e.status in {"submitted", "in_review", "technical_review", "ready_to_quote", "quoted", "escalated"}
    )

    completed_jobs = [j for j in jobs if j.lead_time_days is not None]
    avg_lead = (
        round(sum(j.lead_time_days or 0 for j in completed_jobs) / len(completed_jobs), 1)
        if completed_jobs
        else 0.0
    )
    waste_jobs = [j for j in jobs if j.waste_pct is not None]
    avg_waste = (
        round(sum(j.waste_pct or 0 for j in waste_jobs) / len(waste_jobs), 2) if waste_jobs else 0.0
    )
    ncr_total = sum(j.ncr_count for j in jobs)

    weekly = defaultdict(int)
    for enquiry in enquiries:
        week = enquiry.created_at.date() - timedelta(days=enquiry.created_at.weekday())
        weekly[week.isoformat()] += 1
    weekly_points = [{"week": k, "count": weekly[k]} for k in sorted(weekly)[-16:]]

    segments = Counter(c.segment for c in customers)
    consent_rate = (
        round(100 * sum(1 for c in customers if c.follow_up_consent) / len(customers), 1)
        if customers
        else 0.0
    )

    sent_quotes = [q for q in quotes if q.status in {"sent", "accepted", "rejected"}]
    quote_value = round(sum(q.total for q in quotes if q.status in {"accepted", "sent"}), 2)

    return {
        "enquiry_count": len(enquiries),
        "open_enquiries": sum(
            1
            for e in enquiries
            if e.status
            in {"submitted", "in_review", "technical_review", "ready_to_quote", "quoted", "escalated"}
        ),
        "pipeline": dict(pipeline),
        "quote_status": dict(quote_status),
        "conversion_pct": conversion,
        "won": len(won),
        "lost": len(lost),
        "submitted": len(submitted),
        "open_workload_doors": open_workload,
        "avg_lead_time_days": avg_lead,
        "avg_waste_pct": avg_waste,
        "ncr_total": ncr_total,
        "job_count": len(jobs),
        "weekly_enquiries": weekly_points,
        "segments": dict(segments),
        "follow_up_consent_rate": consent_rate,
        "quote_value_gbp": quote_value,
        "sent_quotes": len(sent_quotes),
        "as_of": date.today().isoformat(),
    }
