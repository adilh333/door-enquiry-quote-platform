from __future__ import annotations

from datetime import date, timedelta
import json

from sqlalchemy.orm import Session

from app.audit import write_audit
from app.models import Enquiry, PricingRule, Product, Quote, QuoteLine, User, utcnow


VAT_RATE = 0.20


class QuoteError(ValueError):
    pass


def next_reference(prefix: str, db: Session, model, field: str = "reference") -> str:
    count = db.query(model).count() + 1
    return f"{prefix}-{count:05d}"


def match_product(db: Session, enquiry: Enquiry) -> Product | None:
    query = db.query(Product).filter(
        Product.is_active.is_(True),
        Product.door_type == enquiry.door_type,
    )
    if enquiry.fire_rating:
        query = query.filter(Product.fire_rating == enquiry.fire_rating)
    products = query.all()
    if not products and enquiry.fire_rating:
        products = (
            db.query(Product)
            .filter(Product.is_active.is_(True), Product.door_type == enquiry.door_type)
            .all()
        )
    if not products:
        return None
    if enquiry.width_mm and enquiry.height_mm:
        fitting = [
            p
            for p in products
            if p.min_width_mm <= enquiry.width_mm <= p.max_width_mm
            and p.min_height_mm <= enquiry.height_mm <= p.max_height_mm
        ]
        if fitting:
            return fitting[0]
    return products[0]


def _rule_applies(rule: PricingRule, enquiry: Enquiry, quantity: int) -> bool:
    try:
        condition = json.loads(rule.condition_json or "{}")
    except json.JSONDecodeError:
        return False
    if "min_quantity" in condition and quantity < int(condition["min_quantity"]):
        return False
    if "max_quantity" in condition and quantity > int(condition["max_quantity"]):
        return False
    if "door_type" in condition and enquiry.door_type != condition["door_type"]:
        return False
    if "fire_rating" in condition and enquiry.fire_rating != condition["fire_rating"]:
        return False
    if "min_area_m2" in condition and enquiry.width_mm and enquiry.height_mm:
        area = (enquiry.width_mm / 1000) * (enquiry.height_mm / 1000)
        if area < float(condition["min_area_m2"]):
            return False
    return True


def price_enquiry(db: Session, enquiry: Enquiry) -> dict:
    if not enquiry.door_type or not enquiry.quantity:
        raise QuoteError("Enquiry is missing door type or quantity")
    product = match_product(db, enquiry)
    if product is None:
        raise QuoteError("No matching product rule for this enquiry")

    unit = float(product.base_price)
    notes: list[str] = [f"Matched product {product.sku} ({product.name})."]
    if enquiry.width_mm and enquiry.height_mm:
        in_range = (
            product.min_width_mm <= enquiry.width_mm <= product.max_width_mm
            and product.min_height_mm <= enquiry.height_mm <= product.max_height_mm
        )
        if not in_range:
            unit *= 1.18
            notes.append("Non-standard size surcharge of 18% applied from pricing rules.")

    quantity = int(enquiry.quantity)
    rules = (
        db.query(PricingRule)
        .filter(PricingRule.is_active.is_(True))
        .order_by(PricingRule.priority.asc())
        .all()
    )
    discount = 0.0
    lead_time = product.lead_time_days
    if quantity >= 20:
        lead_time += 7
        notes.append("Lead time extended by 7 days for quantities of 20 or more.")
    if enquiry.fire_rating in {"FD60", "FD90"}:
        lead_time += 5
        notes.append("Lead time extended by 5 days for higher fire ratings.")

    subtotal = round(unit * quantity, 2)
    for rule in rules:
        if not _rule_applies(rule, enquiry, quantity):
            continue
        if rule.rule_type == "quantity_discount" and rule.adjustment_type == "percent":
            discount += round(subtotal * (rule.adjustment_value / 100.0), 2)
            notes.append(f"Applied {rule.name}: {rule.adjustment_value}% quantity discount.")
        elif rule.rule_type == "surcharge" and rule.adjustment_type == "percent":
            extra = round(subtotal * (rule.adjustment_value / 100.0), 2)
            subtotal += extra
            notes.append(f"Applied {rule.name}: {rule.adjustment_value}% surcharge.")
        elif rule.rule_type == "surcharge" and rule.adjustment_type == "fixed":
            subtotal += rule.adjustment_value
            notes.append(f"Applied {rule.name}: £{rule.adjustment_value:.2f} surcharge.")

    taxable = max(subtotal - discount, 0)
    vat = round(taxable * VAT_RATE, 2)
    total = round(taxable + vat, 2)
    return {
        "product": product,
        "unit_price": round(unit, 2),
        "quantity": quantity,
        "subtotal": round(subtotal, 2),
        "discount": round(discount, 2),
        "vat": vat,
        "total": total,
        "lead_time_days": lead_time,
        "notes": " ".join(notes),
    }


def create_draft_quote(db: Session, enquiry: Enquiry, actor: User) -> Quote:
    if enquiry.status not in {"ready_to_quote", "in_review", "technical_review", "quoted"}:
        raise QuoteError("Enquiry is not ready for quotation")
    priced = price_enquiry(db, enquiry)
    version = (max((q.version for q in enquiry.quotes), default=0) + 1)
    quote = Quote(
        reference=next_reference("QT", db, Quote),
        enquiry_id=enquiry.id,
        version=version,
        status="draft",
        subtotal=priced["subtotal"],
        discount=priced["discount"],
        vat=priced["vat"],
        total=priced["total"],
        lead_time_days=priced["lead_time_days"],
        valid_until=date.today() + timedelta(days=30),
        notes=priced["notes"] + " Draft figures are indicative until approved.",
        created_by_id=actor.id,
    )
    db.add(quote)
    db.flush()
    product: Product = priced["product"]
    line = QuoteLine(
        quote_id=quote.id,
        product_id=product.id,
        description=f"{product.name} ({enquiry.width_mm} x {enquiry.height_mm} mm, {enquiry.fire_rating})",
        quantity=priced["quantity"],
        unit_price=priced["unit_price"],
        line_total=round(priced["unit_price"] * priced["quantity"], 2),
    )
    db.add(line)
    enquiry.status = "quoted"
    enquiry.updated_at = utcnow()
    write_audit(
        db,
        action="quote.draft_created",
        entity_type="quote",
        entity_id=quote.id,
        details=f"{quote.reference} drafted from rules for {enquiry.reference}",
        actor=actor,
    )
    return quote


def submit_for_approval(db: Session, quote: Quote, actor: User) -> Quote:
    if quote.status != "draft":
        raise QuoteError("Only draft quotes can be submitted for approval")
    quote.status = "pending_approval"
    quote.updated_at = utcnow()
    write_audit(
        db,
        action="quote.submitted_for_approval",
        entity_type="quote",
        entity_id=quote.id,
        details=quote.reference,
        actor=actor,
    )
    return quote


def approve_quote(db: Session, quote: Quote, actor: User) -> Quote:
    if quote.status != "pending_approval":
        raise QuoteError("Only quotes pending approval can be approved")
    quote.status = "approved"
    quote.approved_by_id = actor.id
    quote.updated_at = utcnow()
    write_audit(
        db,
        action="quote.approved",
        entity_type="quote",
        entity_id=quote.id,
        details=quote.reference,
        actor=actor,
    )
    return quote


def send_quote(db: Session, quote: Quote, actor: User) -> Quote:
    if quote.status != "approved":
        raise QuoteError("Only approved quotes can be sent")
    quote.status = "sent"
    quote.sent_at = utcnow()
    quote.updated_at = utcnow()
    write_audit(
        db,
        action="quote.sent",
        entity_type="quote",
        entity_id=quote.id,
        details=quote.reference,
        actor=actor,
    )
    return quote


def respond_to_quote(db: Session, quote: Quote, actor: User, accept: bool) -> Quote:
    if quote.status != "sent":
        raise QuoteError("Only sent quotes can be accepted or declined")
    quote.status = "accepted" if accept else "rejected"
    quote.updated_at = utcnow()
    enquiry = quote.enquiry
    enquiry.status = "closed_won" if accept else "closed_lost"
    enquiry.updated_at = utcnow()
    write_audit(
        db,
        action="quote.accepted" if accept else "quote.rejected",
        entity_type="quote",
        entity_id=quote.id,
        details=quote.reference,
        actor=actor,
    )
    return quote
