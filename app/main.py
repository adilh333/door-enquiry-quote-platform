from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.database import init_db
from app.routers import api, pages
from app.seed import seed_if_empty

BASE_DIR = Path(__file__).resolve().parent

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description=(
        "Secure enquiry, quotation, dashboard and forecasting platform for a "
        "door manufacturer. Demonstration data is synthetic."
    ),
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.state.templates = templates

app.include_router(pages.router)
app.include_router(api.router, prefix="/api/v1")


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    seed_if_empty()


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@app.exception_handler(401)
async def unauthorised_handler(request: Request, _exc):
    if request.url.path.startswith("/api/"):
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)
