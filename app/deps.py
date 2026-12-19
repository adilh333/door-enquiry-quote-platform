from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.security import decode_access_token, has_permission, is_staff


def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth.split(" ", 1)[1]
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except Exception:
        return None
    email = payload.get("sub")
    if not email:
        return None
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    return user


def get_current_user(user: User | None = Depends(get_current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


def require_permission(permission: str):
    def _checker(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user.role, permission):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
        return user

    return _checker


def require_staff(user: User = Depends(get_current_user)) -> User:
    if not is_staff(user.role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access required")
    return user


def require_csrf(request: Request) -> None:
    settings = get_settings()
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("X-CSRF-Token")
    form_token = None
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        # Form token is checked in page routes after parsing; API uses header.
        if header_token and cookie_token and header_token == cookie_token:
            return
        if cookie_token and header_token is None:
            # Page routes validate form field separately.
            return
        if not cookie_token:
            raise HTTPException(status_code=403, detail="CSRF token missing")
        if header_token and header_token != cookie_token:
            raise HTTPException(status_code=403, detail="CSRF token invalid")
