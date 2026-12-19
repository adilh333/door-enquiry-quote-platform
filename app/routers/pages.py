from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session, joinedload

from app.audit import write_audit
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, get_current_user_optional
from app.models import (
    AuditLog,
    ComplianceRule,
    Customer,
    DataQualityIssue,
    Enquiry,
    EnquiryMessage,
    FollowUp,
    Job,
    PricingRule,
    Product,
    Quote,
    User,
    utcnow,
)
from app.security import (
    create_access_token,
    has_permission,
    is_staff,
    new_csrf_token,
    verify_password,
)
from app.services.alerts import build_alerts
from app.services.assistant import AssistantState, handle_message, start_conversation
from app.services.dashboard import dashboard_metrics
from app.services.data_quality import run_data_quality_checks
from app.services.forecasting import run_forecasts
from app.services.quoting import (
    QuoteError,
    approve_quote,
    create_draft_quote,
    next_reference,
    respond_to_quote,
    send_quote,
    submit_for_approval,
)

router = APIRouter()


def _templates(request: Request):
    return request.app.state.templates


def _csrf_ok(request: Request, token: str | None) -> bool:
    settings = get_settings()
    cookie = request.cookies.get(settings.csrf_cookie_name)
    return bool(cookie and token and cookie == token)


def _render(request: Request, name: str, context: dict, user: User | None = None, status_code: int = 200):
    settings = get_settings()
    csrf = request.cookies.get(settings.csrf_cookie_name) or new_csrf_token()
    payload = {
        "request": request,
        "user": user,
        "app_name": settings.app_name,
        "csrf_token": csrf,
        "has_permission": (lambda perm: has_permission(user.role, perm) if user else False),
        **context,
    }
    response = _templates(request).TemplateResponse(name, payload, status_code=status_code)
    if not request.cookies.get(settings.csrf_cookie_name):
        response.set_cookie(settings.csrf_cookie_name, csrf, httponly=False, samesite="lax")
    return response


def _login_redirect(user: User) -> RedirectResponse:
    if user.role == "client":
        return RedirectResponse("/client", status_code=303)
    return RedirectResponse("/staff", status_code=303)


@router.get("/", response_class=HTMLResponse)
def home(request: Request, user: User | None = Depends(get_current_user_optional)):
    if user:
        return _login_redirect(user)
    return _render(request, "home.html", {"title": "Home"})


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, user: User | None = Depends(get_current_user_optional)):
    if user:
        return _login_redirect(user)
    return _render(request, "login.html", {"title": "Sign in", "error": None})


@router.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not _csrf_ok(request, csrf_token):
        return _render(request, "login.html", {"title": "Sign in", "error": "Invalid form token. Please retry."}, status_code=400)
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return _render(
            request,
            "login.html",
            {"title": "Sign in", "error": "Those credentials were not recognised."},
            status_code=401,
        )
    settings = get_settings()
    token = create_access_token(user.email, user.role, extra={"uid": user.id})
    write_audit(db, action="auth.login", entity_type="user", entity_id=user.id, actor=user)
    db.commit()
    response = _login_redirect(user)
    response.set_cookie(
        settings.cookie_name,
        token,
        httponly=True,
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
    )
    return response


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form("")):
    settings = get_settings()
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(settings.cookie_name)
    return response


@router.get("/client", response_class=HTMLResponse)
def client_home(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(status_code=403, detail="Client portal only")
    enquiries = (
        db.query(Enquiry)
        .filter(Enquiry.customer_id == user.customer_id)
        .order_by(Enquiry.created_at.desc())
        .all()
    )
    quotes = (
        db.query(Quote)
        .join(Enquiry)
        .filter(Enquiry.customer_id == user.customer_id, Quote.status.in_(["sent", "accepted", "rejected"]))
        .all()
    )
    return _render(
        request,
        "client/home.html",
        {"title": "Client portal", "enquiries": enquiries, "quotes": quotes, "customer": user.customer},
        user,
    )


@router.post("/client/assistant/start")
def client_assistant_start(
    request: Request,
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client" or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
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
    return RedirectResponse(f"/client/assistant/{enquiry.id}", status_code=303)


@router.get("/client/assistant/{enquiry_id}", response_class=HTMLResponse)
def client_assistant(
    enquiry_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(status_code=403, detail="Client portal only")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry or enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    messages = (
        db.query(EnquiryMessage)
        .filter(EnquiryMessage.enquiry_id == enquiry.id)
        .order_by(EnquiryMessage.created_at.asc())
        .all()
    )
    return _render(
        request,
        "client/assistant.html",
        {"title": enquiry.reference, "enquiry": enquiry, "messages": messages},
        user,
    )


@router.post("/client/assistant/{enquiry_id}")
def client_assistant_message(
    enquiry_id: int,
    request: Request,
    message: str = Form(...),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client" or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry or enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    state = AssistantState.from_json(enquiry.assistant_state_json)
    state, reply = handle_message(state, message)
    enquiry.assistant_state_json = state.to_json()
    enquiry.door_type = state.door_type
    enquiry.fire_rating = state.fire_rating
    enquiry.width_mm = state.width_mm
    enquiry.height_mm = state.height_mm
    enquiry.quantity = state.quantity
    enquiry.site_address = state.site
    if state.deadline:
        enquiry.deadline = date.fromisoformat(state.deadline)
    enquiry.risk_level = state.risk_level
    enquiry.escalated = state.escalated
    enquiry.escalation_reason = state.escalation_reason
    enquiry.updated_at = utcnow()
    if state.complete or (state.escalated and state.retries >= 3):
        enquiry.status = "escalated" if state.escalated else "submitted"
        enquiry.summary = (
            f"Door type: {state.door_type}\nFire rating: {state.fire_rating}\n"
            f"Dimensions: {state.width_mm} x {state.height_mm} mm\n"
            f"Quantity: {state.quantity}\nSite: {state.site}\nDeadline: {state.deadline}"
        )
        if user.customer and state.follow_up_consent is not None:
            user.customer.follow_up_consent = bool(state.follow_up_consent)
            user.customer.consent_updated_at = utcnow()
            user.customer.consent_source = "assistant"
        write_audit(
            db,
            action="enquiry.escalated" if state.escalated else "enquiry.submitted",
            entity_type="enquiry",
            entity_id=enquiry.id,
            details=enquiry.escalation_reason or enquiry.reference,
            actor=user,
        )
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender="customer", content=message))
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender="assistant", content=reply))
    db.commit()
    return RedirectResponse(f"/client/assistant/{enquiry.id}", status_code=303)


@router.get("/client/enquiries/{enquiry_id}", response_class=HTMLResponse)
def client_enquiry(
    enquiry_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(status_code=403, detail="Client portal only")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry or enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    quotes = [q for q in enquiry.quotes if q.status in {"sent", "accepted", "rejected"}]
    return _render(
        request,
        "client/enquiry.html",
        {"title": enquiry.reference, "enquiry": enquiry, "quotes": quotes},
        user,
    )


@router.post("/client/quotes/{quote_id}/respond")
def client_quote_respond(
    quote_id: int,
    request: Request,
    decision: str = Form(...),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client" or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    quote = db.get(Quote, quote_id)
    if not quote or quote.enquiry.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        respond_to_quote(db, quote, user, accept=decision == "accept")
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(f"/client/enquiries/{quote.enquiry_id}", status_code=303)


@router.post("/client/consent")
def client_consent(
    request: Request,
    follow_up_consent: str = Form("no"),
    marketing_consent: str = Form("no"),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client" or not user.customer or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    user.customer.follow_up_consent = follow_up_consent == "yes"
    user.customer.marketing_consent = marketing_consent == "yes"
    user.customer.consent_updated_at = utcnow()
    user.customer.consent_source = "client_portal"
    write_audit(
        db,
        action="consent.updated",
        entity_type="customer",
        entity_id=user.customer.id,
        details=f"follow_up={user.customer.follow_up_consent}; marketing={user.customer.marketing_consent}",
        actor=user,
    )
    db.commit()
    return RedirectResponse("/client", status_code=303)


@router.get("/staff", response_class=HTMLResponse)
def staff_home(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not is_staff(user.role):
        raise HTTPException(status_code=403, detail="Staff portal only")
    enquiries = db.query(Enquiry).order_by(Enquiry.created_at.desc()).limit(12).all()
    quotes = db.query(Quote).order_by(Quote.created_at.desc()).limit(8).all()
    metrics = dashboard_metrics(db) if has_permission(user.role, "dashboard.view") else None
    alerts = build_alerts(db) if has_permission(user.role, "dashboard.view") else []
    return _render(
        request,
        "staff/home.html",
        {
            "title": "Staff portal",
            "enquiries": enquiries,
            "quotes": quotes,
            "metrics": metrics,
            "alerts": alerts[:4],
        },
        user,
    )


@router.get("/staff/enquiries", response_class=HTMLResponse)
def staff_enquiries(
    request: Request,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    query = db.query(Enquiry).options(joinedload(Enquiry.customer))
    if status:
        query = query.filter(Enquiry.status == status)
    enquiries = query.order_by(Enquiry.created_at.desc()).limit(200).all()
    return _render(
        request,
        "staff/enquiries.html",
        {"title": "Enquiries", "enquiries": enquiries, "status_filter": status},
        user,
    )


@router.get("/staff/enquiries/{enquiry_id}", response_class=HTMLResponse)
def staff_enquiry_detail(
    enquiry_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    messages = (
        db.query(EnquiryMessage)
        .filter(EnquiryMessage.enquiry_id == enquiry.id)
        .order_by(EnquiryMessage.created_at.asc())
        .all()
    )
    audit = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type.in_(["enquiry", "quote"]), AuditLog.entity_id.in_([enquiry.id] + [q.id for q in enquiry.quotes]))
        .order_by(AuditLog.created_at.desc())
        .limit(30)
        .all()
    )
    staff_users = db.query(User).filter(User.role.in_(["sales", "technical", "manager"])).all()
    return _render(
        request,
        "staff/enquiry_detail.html",
        {
            "title": enquiry.reference,
            "enquiry": enquiry,
            "messages": messages,
            "audit": audit,
            "staff_users": staff_users,
        },
        user,
    )


@router.post("/staff/enquiries/{enquiry_id}/review")
def staff_review_enquiry(
    enquiry_id: int,
    request: Request,
    action: str = Form(...),
    notes: str = Form(""),
    assigned_to_id: str = Form(""),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Invalid form token")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    if action == "start_review" and has_permission(user.role, "enquiry.review"):
        enquiry.status = "in_review"
    elif action == "technical" and has_permission(user.role, "enquiry.technical_review"):
        enquiry.status = "technical_review"
        enquiry.technical_notes = notes
    elif action == "ready" and (
        has_permission(user.role, "enquiry.review") or has_permission(user.role, "enquiry.technical_review")
    ):
        enquiry.status = "ready_to_quote"
        if notes:
            enquiry.technical_notes = notes
    elif action == "assign" and has_permission(user.role, "enquiry.assign"):
        enquiry.assigned_to_id = int(assigned_to_id) if assigned_to_id else None
    else:
        raise HTTPException(status_code=403, detail="Permission denied")
    enquiry.updated_at = utcnow()
    write_audit(
        db,
        action=f"enquiry.{action}",
        entity_type="enquiry",
        entity_id=enquiry.id,
        details=notes or enquiry.status,
        actor=user,
    )
    db.commit()
    return RedirectResponse(f"/staff/enquiries/{enquiry.id}", status_code=303)


@router.post("/staff/enquiries/{enquiry_id}/quote")
def staff_create_quote(
    enquiry_id: int,
    request: Request,
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "quote.create") or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    enquiry = db.get(Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    if enquiry.status not in {"ready_to_quote", "in_review", "technical_review", "quoted"}:
        enquiry.status = "ready_to_quote"
    try:
        quote = create_draft_quote(db, enquiry, user)
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(f"/staff/quotes/{quote.id}", status_code=303)


@router.get("/staff/quotes", response_class=HTMLResponse)
def staff_quotes(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    quotes = db.query(Quote).options(joinedload(Quote.enquiry)).order_by(Quote.created_at.desc()).limit(80).all()
    return _render(request, "staff/quotes.html", {"title": "Quotes", "quotes": quotes}, user)


@router.get("/staff/quotes/{quote_id}", response_class=HTMLResponse)
def staff_quote_detail(
    quote_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "enquiry.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied")
    quote = db.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    audit = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type == "quote", AuditLog.entity_id == quote.id)
        .order_by(AuditLog.created_at.asc())
        .all()
    )
    return _render(
        request,
        "staff/quote_detail.html",
        {"title": quote.reference, "quote": quote, "audit": audit},
        user,
    )


@router.post("/staff/quotes/{quote_id}/action")
def staff_quote_action(
    quote_id: int,
    request: Request,
    action: str = Form(...),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Invalid form token")
    quote = db.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        if action == "submit" and has_permission(user.role, "quote.submit_approval"):
            submit_for_approval(db, quote, user)
        elif action == "approve" and has_permission(user.role, "quote.approve"):
            approve_quote(db, quote, user)
        elif action == "send" and has_permission(user.role, "quote.send"):
            send_quote(db, quote, user)
        else:
            raise HTTPException(status_code=403, detail="Permission denied")
        db.commit()
    except QuoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(f"/staff/quotes/{quote.id}", status_code=303)


@router.get("/staff/dashboard", response_class=HTMLResponse)
def staff_dashboard(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "dashboard.view"):
        raise HTTPException(status_code=403, detail="Permission denied")
    metrics = dashboard_metrics(db)
    alerts = build_alerts(db)
    jobs = db.query(Job).order_by(Job.created_at.desc()).limit(12).all()
    return _render(
        request,
        "staff/dashboard.html",
        {"title": "Management dashboard", "metrics": metrics, "alerts": alerts, "jobs": jobs},
        user,
    )


@router.get("/staff/forecasts", response_class=HTMLResponse)
def staff_forecasts(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "forecast.view"):
        raise HTTPException(status_code=403, detail="Permission denied")
    forecasts = run_forecasts(db)
    alerts = build_alerts(db)
    return _render(
        request,
        "staff/forecasts.html",
        {"title": "Forecasting and decision support", "forecasts": forecasts, "alerts": alerts},
        user,
    )


@router.get("/staff/customers", response_class=HTMLResponse)
def staff_customers(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "customer.view"):
        raise HTTPException(status_code=403, detail="Permission denied")
    customers = db.query(Customer).order_by(Customer.company_name.asc()).all()
    follow_ups = db.query(FollowUp).order_by(FollowUp.scheduled_for.desc()).limit(30).all()
    return _render(
        request,
        "staff/customers.html",
        {"title": "Customers and consent", "customers": customers, "follow_ups": follow_ups},
        user,
    )


@router.post("/staff/follow-ups")
def staff_create_follow_up(
    request: Request,
    customer_id: int = Form(...),
    scheduled_for: str = Form(...),
    notes: str = Form(""),
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "followup.manage") or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    if not customer.follow_up_consent:
        raise HTTPException(
            status_code=400,
            detail="Follow-up is consent-led. This customer has not given follow-up consent.",
        )
    db.add(
        FollowUp(
            customer_id=customer.id,
            consent_basis="follow_up_consent",
            scheduled_for=date.fromisoformat(scheduled_for),
            notes=notes,
        )
    )
    write_audit(
        db,
        action="followup.scheduled",
        entity_type="customer",
        entity_id=customer.id,
        details="Consent-led follow-up scheduled",
        actor=user,
    )
    db.commit()
    return RedirectResponse("/staff/customers", status_code=303)


@router.get("/staff/data", response_class=HTMLResponse)
def staff_data(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not (
        has_permission(user.role, "data_quality.view")
        or has_permission(user.role, "product.view")
        or has_permission(user.role, "product.manage")
    ):
        raise HTTPException(status_code=403, detail="Permission denied")
    products = db.query(Product).order_by(Product.sku.asc()).all()
    rules = db.query(PricingRule).order_by(PricingRule.priority.asc()).all()
    compliance = db.query(ComplianceRule).all()
    issues = db.query(DataQualityIssue).order_by(DataQualityIssue.detected_at.desc()).all()
    return _render(
        request,
        "staff/data.html",
        {
            "title": "Data repository",
            "products": products,
            "rules": rules,
            "compliance": compliance,
            "issues": issues,
        },
        user,
    )


@router.post("/staff/data/quality")
def staff_run_quality(
    request: Request,
    csrf_token: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(user.role, "data_quality.run") or not _csrf_ok(request, csrf_token):
        raise HTTPException(status_code=403, detail="Permission denied")
    run_data_quality_checks(db)
    return RedirectResponse("/staff/data", status_code=303)


@router.get("/staff/audit", response_class=HTMLResponse)
def staff_audit(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "audit.view"):
        raise HTTPException(status_code=403, detail="Permission denied")
    entries = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return _render(request, "staff/audit.html", {"title": "Audit trail", "entries": entries}, user)


@router.get("/staff/users", response_class=HTMLResponse)
def staff_users(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not has_permission(user.role, "user.manage"):
        raise HTTPException(status_code=403, detail="Permission denied")
    users = db.query(User).order_by(User.role.asc(), User.email.asc()).all()
    return _render(request, "staff/users.html", {"title": "Users", "users": users}, user)


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request, user: User | None = Depends(get_current_user_optional)):
    return _render(request, "privacy.html", {"title": "Privacy notice"}, user)
