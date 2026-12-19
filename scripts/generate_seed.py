#!/usr/bin/env python3
"""Generate clearly labelled synthetic seed data for local demonstration.

All customers, enquiries, quotes and jobs produced by this script are fictional.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.database import Base, SessionLocal, init_db, reset_engine
from app.models import (
    AuditLog,
    ComplianceRule,
    Customer,
    Enquiry,
    EnquiryMessage,
    FollowUp,
    Job,
    PricingRule,
    Product,
    Quote,
    QuoteLine,
    User,
)
from app.security import hash_password
from app.services.data_quality import run_data_quality_checks

DEMO_PASSWORD = "DemoPass123!"

DEMO_USERS = [
    ("client@example.com", "Alex Client", "client"),
    ("sales@example.com", "Sam Sales", "sales"),
    ("technical@example.com", "Taylor Technical", "technical"),
    ("manager@example.com", "Morgan Manager", "manager"),
    ("admin@example.com", "Avery Admin", "admin"),
]

SEGMENTS = [
    "main_contractor",
    "architect",
    "housing_association",
    "facilities_manager",
    "builders_merchant",
]

DOOR_TYPES = ["fire", "internal", "external", "acoustic", "security", "glazed", "composite"]
FIRE_RATINGS = {
    "fire": ["FD30", "FD60", "FD90"],
    "internal": ["none"],
    "external": ["none", "FD30"],
    "acoustic": ["none", "FD30"],
    "security": ["none", "FD30"],
    "glazed": ["none", "FD30"],
    "composite": ["none"],
}

TOWNS = [
    "Birmingham",
    "Coventry",
    "Wolverhampton",
    "Leicester",
    "Nottingham",
    "Manchester",
    "Leeds",
    "Bristol",
    "Cardiff",
    "Sheffield",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def seed_products(db) -> None:
    products = [
        ("FD30-INT", "FD30 internal fire doorset", "fire", "FD30", 726, 926, 2040, 2100, 285.0, 21),
        ("FD60-INT", "FD60 internal fire doorset", "fire", "FD60", 726, 926, 2040, 2100, 410.0, 28),
        ("FD90-INT", "FD90 internal fire doorset", "fire", "FD90", 726, 926, 2040, 2100, 560.0, 35),
        ("INT-FLUSH", "Internal flush door", "internal", "none", 626, 926, 1981, 2040, 95.0, 14),
        ("EXT-HARD", "External hardwood door", "external", "none", 762, 1000, 1981, 2100, 340.0, 28),
        ("EXT-FD30", "External FD30 doorset", "external", "FD30", 762, 1000, 1981, 2100, 455.0, 30),
        ("AC-44", "Acoustic door 44 dB", "acoustic", "none", 726, 926, 2040, 2100, 390.0, 25),
        ("SEC-SR2", "Security door SR2", "security", "none", 826, 1000, 2040, 2100, 620.0, 32),
        ("GLZ-INT", "Internal glazed door", "glazed", "none", 726, 926, 2040, 2100, 310.0, 24),
        ("CMP-EXT", "Composite external door", "composite", "none", 838, 1000, 2032, 2100, 480.0, 26),
    ]
    for sku, name, door_type, fire, min_w, max_w, min_h, max_h, price, lead in products:
        db.add(
            Product(
                sku=sku,
                name=name,
                door_type=door_type,
                fire_rating=fire,
                min_width_mm=min_w,
                max_width_mm=max_w,
                min_height_mm=min_h,
                max_height_mm=max_h,
                base_price=price,
                lead_time_days=lead,
                notes="Synthetic catalogue item for demonstration.",
            )
        )


def seed_rules(db) -> None:
    db.add_all(
        [
            PricingRule(
                name="Quantity discount 10+",
                rule_type="quantity_discount",
                condition_json='{"min_quantity": 10, "max_quantity": 24}',
                adjustment_type="percent",
                adjustment_value=5,
                priority=10,
            ),
            PricingRule(
                name="Quantity discount 25+",
                rule_type="quantity_discount",
                condition_json='{"min_quantity": 25}',
                adjustment_type="percent",
                adjustment_value=8,
                priority=11,
            ),
            PricingRule(
                name="FD60 handling surcharge",
                rule_type="surcharge",
                condition_json='{"fire_rating": "FD60"}',
                adjustment_type="percent",
                adjustment_value=4,
                priority=20,
            ),
            PricingRule(
                name="FD90 handling surcharge",
                rule_type="surcharge",
                condition_json='{"fire_rating": "FD90"}',
                adjustment_type="percent",
                adjustment_value=7,
                priority=21,
            ),
            ComplianceRule(
                name="Fire door certification pack",
                description="Fire-rated doorsets require a certification pack and technical review. The assistant must not confirm compliance.",
                door_type="fire",
                severity="high",
                requires_technical_review=True,
            ),
            ComplianceRule(
                name="FD60 and FD60+ site constraints",
                description="Higher fire ratings on healthcare, education or heritage sites need technical sign-off before quotation.",
                fire_rating="FD60",
                severity="high",
                requires_technical_review=True,
            ),
            ComplianceRule(
                name="Non-standard leaf size",
                description="Leaves outside the published size range need design review.",
                severity="review",
                requires_technical_review=True,
            ),
        ]
    )


def seed_demo_users(db, client_customer: Customer) -> dict[str, User]:
    users = {}
    for email, name, role in DEMO_USERS:
        user = User(
            email=email,
            password_hash=hash_password(DEMO_PASSWORD),
            full_name=name,
            role=role,
            customer_id=client_customer.id if role == "client" else None,
        )
        db.add(user)
        users[role] = user
    db.flush()
    return users


def generate(reset: bool = False, seed: int = 42) -> None:
    settings = get_settings()
    rng = random.Random(seed)
    if reset:
        reset_engine(settings.database_url)
        from app.database import engine as seed_engine

        Base.metadata.drop_all(bind=seed_engine)
    init_db()
    db = SessionLocal()
    try:
        if db.query(User).count() and not reset:
            print("Database already contains users; pass --reset to rebuild synthetic data.")
            return

        seed_products(db)
        seed_rules(db)

        customers: list[Customer] = []
        demo_customer = Customer(
            company_name="Northbridge Fit-Out Ltd (synthetic)",
            contact_name="Alex Client",
            email="client@example.com",
            phone="0121 000 0100",
            segment="main_contractor",
            marketing_consent=False,
            follow_up_consent=True,
            consent_updated_at=_utcnow(),
            consent_source="demo_seed",
            notes="SYNTHETIC demo customer linked to the client portal account.",
        )
        db.add(demo_customer)
        db.flush()
        customers.append(demo_customer)

        for i in range(1, 36):
            consent = rng.random() < 0.55
            customer = Customer(
                company_name=f"Synthetic Customer {i:02d} Ltd",
                contact_name=f"Contact {i:02d}",
                email=f"customer{i:02d}@synthetic.example",
                phone=f"0121 000 {1000 + i}",
                segment=rng.choice(SEGMENTS),
                marketing_consent=consent and rng.random() < 0.4,
                follow_up_consent=consent,
                consent_updated_at=_utcnow() - timedelta(days=rng.randint(1, 200)) if consent else None,
                consent_source="synthetic_seed" if consent else "none",
                notes="SYNTHETIC record. Not a real organisation.",
            )
            db.add(customer)
            customers.append(customer)
        db.flush()

        users = seed_demo_users(db, demo_customer)
        sales = users["sales"]
        manager = users["manager"]
        technical = users["technical"]

        products = db.query(Product).all()
        today = date.today()
        start = today - timedelta(weeks=52)

        enquiry_n = 0
        quote_n = 0
        job_n = 0

        for week in range(52):
            week_start = start + timedelta(weeks=week)
            seasonal = 1.0 + 0.35 * (1 if week_start.month in {3, 4, 5, 9, 10} else 0)
            volume = max(1, int(rng.gauss(4.2 * seasonal, 1.1)))
            for _ in range(volume):
                enquiry_n += 1
                customer = rng.choice(customers)
                door_type = rng.choice(DOOR_TYPES)
                fire_rating = rng.choice(FIRE_RATINGS[door_type])
                width = rng.choice([726, 826, 838, 926, 1000, 1100])
                height = rng.choice([1981, 2040, 2100, 2400])
                quantity = rng.choice([1, 2, 4, 6, 8, 12, 18, 24, 30, 40])
                created = datetime.combine(
                    week_start + timedelta(days=rng.randint(0, 6)),
                    datetime.min.time(),
                    tzinfo=timezone.utc,
                ) + timedelta(hours=rng.randint(8, 17))
                deadline = created.date() + timedelta(days=rng.randint(10, 70))
                escalated = fire_rating in {"FD60", "FD90"} or quantity >= 25 or width >= 1100
                status_roll = rng.random()
                if created.date() > today - timedelta(days=10):
                    status = rng.choice(["submitted", "in_review", "escalated", "technical_review"])
                elif status_roll < 0.18:
                    status = "closed_lost"
                elif status_roll < 0.62:
                    status = "closed_won"
                else:
                    status = rng.choice(["quoted", "ready_to_quote", "in_review"])

                enquiry = Enquiry(
                    reference=f"ENQ-{enquiry_n:05d}",
                    customer_id=customer.id,
                    created_by_id=users["client"].id if customer.id == demo_customer.id else None,
                    assigned_to_id=sales.id if status != "submitted" else None,
                    status="escalated" if escalated and status in {"submitted", "in_review"} else status,
                    source=rng.choice(["assistant", "staff", "email"]),
                    door_type=door_type,
                    fire_rating=fire_rating,
                    width_mm=width,
                    height_mm=height,
                    quantity=quantity,
                    site_address=f"{rng.choice(TOWNS)} site (synthetic)",
                    deadline=deadline,
                    notes="SYNTHETIC enquiry generated for demonstration.",
                    summary=(
                        f"Door type: {door_type}\nFire rating: {fire_rating}\n"
                        f"Dimensions: {width} x {height} mm\nQuantity: {quantity}"
                    ),
                    risk_level="high" if escalated else "low",
                    escalated=escalated,
                    escalation_reason="Synthetic high-risk flag" if escalated else "",
                    created_at=created,
                    updated_at=created + timedelta(days=1),
                )
                db.add(enquiry)
                db.flush()
                db.add(
                    EnquiryMessage(
                        enquiry_id=enquiry.id,
                        sender="assistant",
                        content="SYNTHETIC: structured enquiry captured by the demonstration assistant.",
                        created_at=created,
                    )
                )

                if status in {"quoted", "closed_won", "closed_lost"} or (
                    status == "ready_to_quote" and rng.random() < 0.3
                ):
                    product = next(
                        (
                            p
                            for p in products
                            if p.door_type == door_type and p.fire_rating == fire_rating
                        ),
                        products[0],
                    )
                    quote_n += 1
                    unit = product.base_price
                    subtotal = round(unit * quantity, 2)
                    discount = round(subtotal * 0.05, 2) if quantity >= 10 else 0
                    vat = round((subtotal - discount) * 0.2, 2)
                    total = round(subtotal - discount + vat, 2)
                    q_status = {
                        "quoted": rng.choice(["draft", "pending_approval", "approved", "sent"]),
                        "closed_won": "accepted",
                        "closed_lost": "rejected",
                        "ready_to_quote": "draft",
                    }.get(status, "draft")
                    quote = Quote(
                        reference=f"QT-{quote_n:05d}",
                        enquiry_id=enquiry.id,
                        version=1,
                        status=q_status,
                        subtotal=subtotal,
                        discount=discount,
                        vat=vat,
                        total=total,
                        lead_time_days=product.lead_time_days + (7 if quantity >= 20 else 0),
                        valid_until=created.date() + timedelta(days=30),
                        notes="SYNTHETIC quotation generated from catalogue rules.",
                        created_by_id=sales.id,
                        approved_by_id=manager.id if q_status in {"approved", "sent", "accepted", "rejected"} else None,
                        sent_at=created + timedelta(days=3) if q_status in {"sent", "accepted", "rejected"} else None,
                        created_at=created + timedelta(days=2),
                        updated_at=created + timedelta(days=3),
                    )
                    db.add(quote)
                    db.flush()
                    db.add(
                        QuoteLine(
                            quote_id=quote.id,
                            product_id=product.id,
                            description=f"{product.name} {width}x{height}",
                            quantity=quantity,
                            unit_price=unit,
                            line_total=round(unit * quantity, 2),
                        )
                    )
                    db.add(
                        AuditLog(
                            actor_id=sales.id,
                            actor_email=sales.email,
                            action="quote.draft_created",
                            entity_type="quote",
                            entity_id=quote.id,
                            details=f"SYNTHETIC {quote.reference}",
                            created_at=quote.created_at,
                        )
                    )

                    if q_status == "accepted":
                        job_n += 1
                        planned_start = created.date() + timedelta(days=7)
                        lead = product.lead_time_days + rng.randint(-3, 12)
                        planned_end = planned_start + timedelta(days=lead)
                        actual_end = planned_end + timedelta(days=rng.randint(-2, 6))
                        db.add(
                            Job(
                                reference=f"JOB-{job_n:05d}",
                                quote_id=quote.id,
                                status="complete",
                                planned_start=planned_start,
                                planned_end=planned_end,
                                actual_end=actual_end,
                                lead_time_days=max((actual_end - created.date()).days, 1),
                                waste_pct=round(rng.uniform(2.0, 9.5), 2),
                                ncr_count=rng.choice([0, 0, 0, 1, 1, 2]),
                                doors_completed=quantity,
                                created_at=created + timedelta(days=5),
                            )
                        )

                if customer.follow_up_consent and rng.random() < 0.25:
                    db.add(
                        FollowUp(
                            customer_id=customer.id,
                            enquiry_id=enquiry.id,
                            consent_basis="follow_up_consent",
                            scheduled_for=created.date() + timedelta(days=14),
                            status=rng.choice(["scheduled", "completed", "cancelled"]),
                            notes="SYNTHETIC consent-led follow-up.",
                        )
                    )

        db.add(
            AuditLog(
                actor_id=users["admin"].id,
                actor_email=users["admin"].email,
                action="seed.generated",
                entity_type="system",
                details="Synthetic demonstration data generated. Not real customer records.",
            )
        )
        db.commit()
        run_data_quality_checks(db)
        print(
            f"Seeded synthetic data: {enquiry_n} enquiries, {quote_n} quotes, {job_n} jobs. "
            f"Demo password for all demo accounts: {DEMO_PASSWORD}"
        )
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic seed data")
    parser.add_argument("--reset", action="store_true", help="Drop and rebuild the database")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate(reset=args.reset, seed=args.seed)


if __name__ == "__main__":
    main()
