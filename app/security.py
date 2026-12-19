from datetime import datetime, timedelta, timezone
import secrets

import jwt
from passlib.context import CryptContext

from app.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"

ROLES = ("client", "sales", "technical", "manager", "admin")

STAFF_ROLES = ("sales", "technical", "manager", "admin")

PERMISSIONS: dict[str, set[str]] = {
    "client": {
        "portal.client",
        "enquiry.create",
        "enquiry.view_own",
        "quote.view_own",
        "quote.respond_own",
        "consent.update_own",
        "assistant.use",
    },
    "sales": {
        "portal.staff",
        "enquiry.view_all",
        "enquiry.review",
        "enquiry.assign",
        "quote.create",
        "quote.edit_draft",
        "quote.submit_approval",
        "quote.send",
        "dashboard.view",
        "followup.manage",
        "customer.view",
    },
    "technical": {
        "portal.staff",
        "enquiry.view_all",
        "enquiry.technical_review",
        "product.view",
        "compliance.view",
        "dashboard.view",
    },
    "manager": {
        "portal.staff",
        "enquiry.view_all",
        "enquiry.review",
        "enquiry.assign",
        "enquiry.technical_review",
        "quote.create",
        "quote.edit_draft",
        "quote.submit_approval",
        "quote.approve",
        "quote.send",
        "dashboard.view",
        "forecast.view",
        "followup.manage",
        "customer.view",
        "job.manage",
        "audit.view",
        "data_quality.view",
    },
    "admin": {
        "portal.staff",
        "enquiry.view_all",
        "enquiry.review",
        "enquiry.assign",
        "enquiry.technical_review",
        "quote.create",
        "quote.edit_draft",
        "quote.submit_approval",
        "quote.approve",
        "quote.send",
        "dashboard.view",
        "forecast.view",
        "followup.manage",
        "customer.view",
        "job.manage",
        "audit.view",
        "data_quality.view",
        "data_quality.run",
        "user.manage",
        "product.manage",
        "rules.manage",
    },
}


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(subject: str, role: str, extra: dict | None = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": subject, "role": role, "exp": expire}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def has_permission(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, set())


def is_staff(role: str) -> bool:
    return role in STAFF_ROLES
