from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_permission
from app.models import Enquiry, Quote, User
from app.security import create_access_token, has_permission, verify_password
from app.services.alerts import build_alerts
from app.services.assistant import AssistantState, handle_message, start_conversation
from app.services.dashboard import dashboard_metrics
from app.services.data_quality import run_data_quality_checks
from app.services.forecasting import run_forecasts
from app.services.quoting import (
    QuoteError,
    approve_quote,
    create_draft_quote,
    respond_to_quote,
    send_quote,
    submit_for_approval,
)

router = APIRouter()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AssistantMessage(BaseModel):
    message: str


@router.post("/auth/login")
def api_login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(user.email, user.role, extra={"uid": user.id})
    return {"access_token": token, "token_type": "bearer", "role": user.role, "name": user.full_name}


@router.get("/me")
def api_me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "customer_id": user.customer_id,
    }


@router.get("/enquiries")
def api_enquiries(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Enquiry)
    if user.role == "client":
        query = query.filter(Enquiry.customer_id == user.customer_id)
    elif not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    rows = query.order_by(Enquiry.created_at.desc()).limit(200).all()
    return [
        {
            "id": e.id,
            "reference": e.reference,
            "status": e.status,
            "door_type": e.door_type,
            "quantity": e.quantity,
            "risk_level": e.risk_level,
            "escalated": e.escalated,
        }
        for e in rows
    ]


@router.get("/enquiries/{enquiry_id}")
def api_enquiry_detail(
    enquiry_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    if user.role == "client" and enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=403, detail="Permission denied")
    if user.role != "client" and not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    return {
        "id": enquiry.id,
        "reference": enquiry.reference,
        "status": enquiry.status,
        "summary": enquiry.summary,
        "door_type": enquiry.door_type,
        "fire_rating": enquiry.fire_rating,
        "width_mm": enquiry.width_mm,
        "height_mm": enquiry.height_mm,
        "quantity": enquiry.quantity,
        "site_address": enquiry.site_address,
        "deadline": enquiry.deadline.isoformat() if enquiry.deadline else None,
        "escalated": enquiry.escalated,
        "escalation_reason": enquiry.escalation_reason,
        "risk_level": enquiry.risk_level,
    }


@router.post("/assistant/start")
def api_assistant_start(
    user: User = Depends(require_permission("assistant.use")), db: Session = Depends(get_db)
):
    from app.models import EnquiryMessage
    from app.services.quoting import next_reference

    state, greeting = start_conversation()
    enquiry = Enquiry(
        reference=next_reference("ENQ", db, Enquiry),
        customer_id=user.customer_id,
        created_by_id=user.id,
        status="assistant_in_progress",
        source="assistant",
        assistant_state_json=state.to_json(),
    )
    db.add(enquiry)
    db.flush()
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender="assistant", content=greeting))
    db.commit()
    return {"enquiry_id": enquiry.id, "reference": enquiry.reference, "reply": greeting}


@router.post("/assistant/{enquiry_id}/message")
def api_assistant_message(
    enquiry_id: int,
    payload: AssistantMessage,
    user: User = Depends(require_permission("assistant.use")),
    db: Session = Depends(get_db),
):
    from datetime import date

    from app.models import EnquiryMessage
    from app.audit import write_audit

    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry or enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    state = AssistantState.from_json(enquiry.assistant_state_json)
    state, reply = handle_message(state, payload.message)
    enquiry.assistant_state_json = state.to_json()
    enquiry.door_type = state.door_type
    enquiry.fire_rating = state.fire_rating
    enquiry.width_mm = state.width_mm
    enquiry.height_mm = state.height_mm
    enquiry.quantity = state.quantity
    enquiry.site_address = state.site
    if state.deadline:
        enquiry.deadline = date.fromisoformat(state.deadline)
    enquiry.summary = reply if state.complete or state.escalated else enquiry.summary
    enquiry.risk_level = state.risk_level
    enquiry.escalated = state.escalated
    enquiry.escalation_reason = state.escalation_reason
    if state.complete or state.escalated:
        enquiry.status = "escalated" if state.escalated else "submitted"
        enquiry.summary = (
            f"Door type: {state.door_type}\nFire rating: {state.fire_rating}\n"
            f"Dimensions: {state.width_mm} x {state.height_mm} mm\n"
            f"Quantity: {state.quantity}\nSite: {state.site}\nDeadline: {state.deadline}"
        )
        if state.follow_up_consent is not None and user.customer:
            user.customer.follow_up_consent = state.follow_up_consent
        write_audit(
            db,
            action="enquiry.submitted" if not state.escalated else "enquiry.escalated",
            entity_type="enquiry",
            entity_id=enquiry.id,
            details=enquiry.escalation_reason or enquiry.reference,
            actor=user,
        )
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender="customer", content=payload.message))
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender="assistant", content=reply))
    db.commit()
    return {
        "reply": reply,
        "complete": state.complete,
        "escalated": state.escalated,
        "status": enquiry.status,
        "summary": enquiry.summary,
    }


@router.post("/quotes/{enquiry_id}/draft")
def api_create_draft(
    enquiry_id: int,
    user: User = Depends(require_permission("quote.create")),
    db: Session = Depends(get_db),
):
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    try:
        quote = create_draft_quote(db, enquiry, user)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": quote.id, "reference": quote.reference, "status": quote.status, "total": quote.total}


@router.post("/quotes/{quote_id}/submit")
def api_submit_quote(
    quote_id: int,
    user: User = Depends(require_permission("quote.submit_approval")),
    db: Session = Depends(get_db),
):
    quote = db.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        submit_for_approval(db, quote, user)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": quote.id, "status": quote.status}


@router.post("/quotes/{quote_id}/approve")
def api_approve_quote(
    quote_id: int,
    user: User = Depends(require_permission("quote.approve")),
    db: Session = Depends(get_db),
):
    quote = db.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        approve_quote(db, quote, user)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": quote.id, "status": quote.status}


@router.post("/quotes/{quote_id}/send")
def api_send_quote(
    quote_id: int,
    user: User = Depends(require_permission("quote.send")),
    db: Session = Depends(get_db),
):
    quote = db.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        send_quote(db, quote, user)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": quote.id, "status": quote.status}


@router.post("/quotes/{quote_id}/respond")
def api_respond_quote(
    quote_id: int,
    accept: bool,
    user: User = Depends(require_permission("quote.respond_own")),
    db: Session = Depends(get_db),
):
    quote = db.get(Quote, quote_id)
    if not quote or quote.enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        respond_to_quote(db, quote, user, accept=accept)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": quote.id, "status": quote.status}


@router.get("/dashboard")
def api_dashboard(
    user: User = Depends(require_permission("dashboard.view")), db: Session = Depends(get_db)
):
    return dashboard_metrics(db)


@router.get("/forecasts")
def api_forecasts(
    user: User = Depends(require_permission("forecast.view")), db: Session = Depends(get_db)
):
    return run_forecasts(db)


@router.get("/alerts")
def api_alerts(
    user: User = Depends(require_permission("dashboard.view")), db: Session = Depends(get_db)
):
    return build_alerts(db)


@router.post("/data-quality/run")
def api_run_dq(
    user: User = Depends(require_permission("data_quality.run")), db: Session = Depends(get_db)
):
    issues = run_data_quality_checks(db)
    return {"count": len(issues), "issues": [{"check": i.check_name, "message": i.message} for i in issues]}
