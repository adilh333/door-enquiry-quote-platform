from app.config import get_settings
from app.database import SessionLocal
from app.models import User


def seed_if_empty() -> None:
    settings = get_settings()
    if not settings.seed_on_startup:
        return
    db = SessionLocal()
    try:
        empty = db.query(User).count() == 0
    finally:
        db.close()
    if empty:
        from scripts.generate_seed import generate

        generate(reset=False, seed=settings.synthetic_data_seed)
