from sqlalchemy.orm import Session

from app.models import (
    Customer,
    DataQualityIssue,
    Enquiry,
    Job,
    Product,
    Quote,
    User,
    utcnow,
)


def run_data_quality_checks(db: Session) -> list[DataQualityIssue]:
    db.query(DataQualityIssue).filter(DataQualityIssue.resolved.is_(False)).delete()
    issues: list[DataQualityIssue] = []

    def add(check: str, entity: str, entity_id: int | None, severity: str, message: str) -> None:
        issue = DataQualityIssue(
            check_name=check,
            entity_type=entity,
            entity_id=entity_id,
            severity=severity,
            message=message,
            detected_at=utcnow(),
        )
        db.add(issue)
        issues.append(issue)

    emails = [c.email.lower() for c in db.query(Customer).all()]
    if len(emails) != len(set(emails)):
        add("duplicate_customer_email", "customer", None, "high", "Duplicate customer emails found.")

    for customer in db.query(Customer).all():
        if customer.follow_up_consent and not customer.consent_updated_at:
            add(
                "consent_timestamp_missing",
                "customer",
                customer.id,
                "high",
                f"{customer.company_name} has follow-up consent without a timestamp.",
            )
        if not customer.segment:
            add(
                "missing_segment",
                "customer",
                customer.id,
                "medium",
                f"{customer.company_name} has no customer segment.",
            )

    for product in db.query(Product).all():
        if product.min_width_mm >= product.max_width_mm or product.min_height_mm >= product.max_height_mm:
            add(
                "invalid_product_range",
                "product",
                product.id,
                "high",
                f"{product.sku} has an invalid dimension range.",
            )
        if product.base_price <= 0:
            add("invalid_price", "product", product.id, "high", f"{product.sku} has a non-positive price.")

    for enquiry in db.query(Enquiry).all():
        if enquiry.status not in {"assistant_in_progress"}:
            missing = [
                name
                for name, value in {
                    "door_type": enquiry.door_type,
                    "quantity": enquiry.quantity,
                    "site_address": enquiry.site_address,
                }.items()
                if not value
            ]
            if missing:
                add(
                    "incomplete_enquiry",
                    "enquiry",
                    enquiry.id,
                    "medium",
                    f"{enquiry.reference} is missing {', '.join(missing)}.",
                )
        if enquiry.quantity is not None and enquiry.quantity <= 0:
            add(
                "invalid_quantity",
                "enquiry",
                enquiry.id,
                "high",
                f"{enquiry.reference} has a non-positive quantity.",
            )
        if enquiry.width_mm and (enquiry.width_mm < 500 or enquiry.width_mm > 1500):
            add(
                "implausible_width",
                "enquiry",
                enquiry.id,
                "medium",
                f"{enquiry.reference} width {enquiry.width_mm} mm looks implausible.",
            )

    for quote in db.query(Quote).all():
        if not quote.lines:
            add("quote_without_lines", "quote", quote.id, "high", f"{quote.reference} has no lines.")
        if quote.total < 0:
            add("negative_quote_total", "quote", quote.id, "high", f"{quote.reference} has a negative total.")
        if quote.status == "sent" and not quote.sent_at:
            add("sent_without_timestamp", "quote", quote.id, "medium", f"{quote.reference} is sent without sent_at.")

    for job in db.query(Job).all():
        if job.waste_pct is not None and (job.waste_pct < 0 or job.waste_pct > 40):
            add(
                "implausible_waste",
                "job",
                job.id,
                "medium",
                f"{job.reference} waste {job.waste_pct}% is outside 0-40%.",
            )

    for user in db.query(User).all():
        if user.role == "client" and not user.customer_id:
            add(
                "client_without_customer",
                "user",
                user.id,
                "high",
                f"{user.email} is a client without a linked customer.",
            )

    db.commit()
    return issues
