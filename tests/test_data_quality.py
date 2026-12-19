from app.models import Customer, Product
from app.services.data_quality import run_data_quality_checks


def test_quality_checks_flag_invalid_product(db):
    product = db.query(Product).first()
    product.base_price = -1
    db.commit()
    issues = run_data_quality_checks(db)
    names = {issue.check_name for issue in issues}
    assert "invalid_price" in names


def test_quality_checks_flag_consent_without_timestamp(db):
    customer = db.query(Customer).filter(Customer.email == "client@example.com").one()
    customer.follow_up_consent = True
    customer.consent_updated_at = None
    db.commit()
    issues = run_data_quality_checks(db)
    assert any(issue.check_name == "consent_timestamp_missing" for issue in issues)


def test_follow_up_requires_consent(client, db):
    from tests.conftest import login
    from app.models import Customer

    login(client, "sales@example.com")
    csrf = client.cookies.get("csrf_token")
    customer = db.query(Customer).filter(Customer.email == "other@example.com").one()
    response = client.post(
        "/staff/follow-ups",
        data={
            "customer_id": customer.id,
            "scheduled_for": "2026-12-30",
            "notes": "Should be blocked",
            "csrf_token": csrf,
        },
    )
    assert response.status_code == 400
