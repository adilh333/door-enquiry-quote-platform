from app.models import AuditLog, Enquiry, Quote
from app.services.quoting import QuoteError, create_draft_quote, send_quote
from tests.conftest import api_token


def test_draft_quote_uses_product_rules(db):
    from app.models import User

    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    sales = db.query(User).filter(User.email == "sales@example.com").one()
    quote = create_draft_quote(db, enquiry, sales)
    db.commit()
    assert quote.status == "draft"
    assert quote.total > 0
    assert quote.lines
    assert "indicative" in quote.notes.lower()


def test_cannot_send_unapproved_quote(db):
    from app.models import User

    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    sales = db.query(User).filter(User.email == "sales@example.com").one()
    quote = create_draft_quote(db, enquiry, sales)
    db.commit()
    try:
        send_quote(db, quote, sales)
        assert False, "expected QuoteError"
    except QuoteError:
        pass


def test_quote_workflow_writes_audit_trail(client, db):
    sales = api_token(client, "sales@example.com")
    manager = api_token(client, "manager@example.com")
    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    created = client.post(f"/api/v1/quotes/{enquiry.id}/draft", headers={"Authorization": f"Bearer {sales}"})
    quote_id = created.json()["id"]
    client.post(f"/api/v1/quotes/{quote_id}/submit", headers={"Authorization": f"Bearer {sales}"})
    client.post(f"/api/v1/quotes/{quote_id}/approve", headers={"Authorization": f"Bearer {manager}"})
    client.post(f"/api/v1/quotes/{quote_id}/send", headers={"Authorization": f"Bearer {sales}"})
    db.expire_all()
    actions = [
        row.action
        for row in db.query(AuditLog).filter(AuditLog.entity_type == "quote", AuditLog.entity_id == quote_id)
    ]
    assert "quote.draft_created" in actions
    assert "quote.submitted_for_approval" in actions
    assert "quote.approved" in actions
    assert "quote.sent" in actions
    quote = db.get(Quote, quote_id)
    assert quote.status == "sent"
