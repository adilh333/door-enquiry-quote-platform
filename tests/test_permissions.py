from app.models import Enquiry, Quote
from tests.conftest import api_token, login


def test_client_cannot_open_staff_portal(client):
    login(client, "client@example.com")
    response = client.get("/staff")
    assert response.status_code == 403


def test_staff_cannot_open_client_portal(client):
    login(client, "sales@example.com")
    response = client.get("/client")
    assert response.status_code == 403


def test_client_cannot_see_another_customers_enquiry(client, db):
    login(client, "client@example.com")
    other = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-2").one()
    response = client.get(f"/client/enquiries/{other.id}")
    assert response.status_code == 404


def test_client_api_lists_only_own_enquiries(client):
    token = api_token(client, "client@example.com")
    response = client.get("/api/v1/enquiries", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    refs = {row["reference"] for row in response.json()}
    assert "ENQ-TEST-1" in refs
    assert "ENQ-TEST-2" not in refs


def test_technical_cannot_create_quote(client, db):
    token = api_token(client, "technical@example.com")
    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    response = client.post(
        f"/api/v1/quotes/{enquiry.id}/draft",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_sales_cannot_approve_quote(client, db):
    sales = api_token(client, "sales@example.com")
    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    created = client.post(
        f"/api/v1/quotes/{enquiry.id}/draft",
        headers={"Authorization": f"Bearer {sales}"},
    )
    assert created.status_code == 200
    quote_id = created.json()["id"]
    submitted = client.post(
        f"/api/v1/quotes/{quote_id}/submit",
        headers={"Authorization": f"Bearer {sales}"},
    )
    assert submitted.status_code == 200
    approve = client.post(
        f"/api/v1/quotes/{quote_id}/approve",
        headers={"Authorization": f"Bearer {sales}"},
    )
    assert approve.status_code == 403


def test_manager_can_approve_and_sales_can_send(client, db):
    sales = api_token(client, "sales@example.com")
    manager = api_token(client, "manager@example.com")
    enquiry = db.query(Enquiry).filter(Enquiry.reference == "ENQ-TEST-1").one()
    created = client.post(
        f"/api/v1/quotes/{enquiry.id}/draft",
        headers={"Authorization": f"Bearer {sales}"},
    )
    quote_id = created.json()["id"]
    client.post(f"/api/v1/quotes/{quote_id}/submit", headers={"Authorization": f"Bearer {sales}"})
    approved = client.post(
        f"/api/v1/quotes/{quote_id}/approve",
        headers={"Authorization": f"Bearer {manager}"},
    )
    assert approved.status_code == 200
    sent = client.post(
        f"/api/v1/quotes/{quote_id}/send",
        headers={"Authorization": f"Bearer {sales}"},
    )
    assert sent.status_code == 200
    db.expire_all()
    quote = db.get(Quote, quote_id)
    assert quote.status == "sent"


def test_sales_cannot_view_forecasts(client):
    token = api_token(client, "sales@example.com")
    response = client.get("/api/v1/forecasts", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_admin_can_run_data_quality(client):
    token = api_token(client, "admin@example.com")
    response = client.post("/api/v1/data-quality/run", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


def test_manager_cannot_manage_users_page(client):
    login(client, "manager@example.com")
    response = client.get("/staff/users")
    assert response.status_code == 403


def test_client_cannot_access_dashboard_api(client):
    token = api_token(client, "client@example.com")
    response = client.get("/api/v1/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
