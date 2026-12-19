import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DB = Path(__file__).resolve().parent / "test_platform.db"

os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["SEED_ON_STARTUP"] = "false"
os.environ["LLM_API_KEY"] = ""

from app.config import get_settings

get_settings.cache_clear()

from app.database import Base, SessionLocal, init_db, reset_engine
from app.main import app
from app.models import Customer, Enquiry, Product, User
from app.security import hash_password
from scripts.generate_seed import DEMO_PASSWORD, seed_products, seed_rules


@pytest.fixture()
def db():
    if TEST_DB.exists():
        TEST_DB.unlink()
    reset_engine(os.environ["DATABASE_URL"])
    from app.database import engine as test_engine

    Base.metadata.drop_all(bind=test_engine)
    init_db()
    session = SessionLocal()
    customer = Customer(
        company_name="Test Client Ltd",
        contact_name="Casey Client",
        email="client@example.com",
        segment="main_contractor",
        follow_up_consent=True,
        consent_source="test",
    )
    other = Customer(
        company_name="Other Client Ltd",
        contact_name="Other",
        email="other@example.com",
        segment="architect",
        follow_up_consent=False,
        consent_source="test",
    )
    session.add_all([customer, other])
    session.flush()
    users = [
        User(email="client@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Casey Client", role="client", customer_id=customer.id),
        User(email="otherclient@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Other Client", role="client", customer_id=other.id),
        User(email="sales@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Sam Sales", role="sales"),
        User(email="technical@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Taylor Technical", role="technical"),
        User(email="manager@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Morgan Manager", role="manager"),
        User(email="admin@example.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Avery Admin", role="admin"),
    ]
    session.add_all(users)
    seed_products(session)
    seed_rules(session)
    enquiry = Enquiry(
        reference="ENQ-TEST-1",
        customer_id=customer.id,
        status="ready_to_quote",
        door_type="fire",
        fire_rating="FD30",
        width_mm=926,
        height_mm=2040,
        quantity=4,
        site_address="Birmingham",
        summary="Test enquiry",
    )
    other_enquiry = Enquiry(
        reference="ENQ-TEST-2",
        customer_id=other.id,
        status="submitted",
        door_type="internal",
        fire_rating="none",
        width_mm=826,
        height_mm=2040,
        quantity=2,
        site_address="Leeds",
        summary="Other enquiry",
    )
    session.add_all([enquiry, other_enquiry])
    session.commit()
    try:
        yield session
    finally:
        session.close()
        if TEST_DB.exists():
            TEST_DB.unlink()


@pytest.fixture()
def client(db):
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, email: str) -> TestClient:
    client.get("/login")
    csrf = client.cookies.get("csrf_token")
    response = client.post(
        "/login",
        data={"email": email, "password": DEMO_PASSWORD, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert response.status_code in {303, 302}
    return client


def api_token(client: TestClient, email: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert response.status_code == 200
    return response.json()["access_token"]
