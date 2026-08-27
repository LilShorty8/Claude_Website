"""
backend/main.py — the multi-tenant lead-capture backend.

Run locally:
    cd backend
    pip install -r requirements.txt
    uvicorn main:app --reload

Public JSON API (called by the static sites, CORS-open):
    GET  /api/v1/config/{business_id}      public business info for the widget
    POST /api/v1/leads                     capture a contact-form submission
    POST /api/v1/chat                      one AI-receptionist chat turn
    GET  /api/v1/bookings/slots            available appointment slots
    POST /api/v1/bookings                  request an appointment
    GET  /widget.js                        the embeddable widget script

Owner dashboard (cookie session):
    GET/POST /dashboard/login
    GET      /dashboard
    POST     /dashboard/leads/{id}/status
    GET      /dashboard/logout
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import Cookie, Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

import secrets

from fastapi import Header

import db
import notify
import receptionist
from config import ADMIN_TOKEN, IS_LOCAL, PUBLIC_BASE_URL, SESSION_SECRET

_HERE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(_HERE / "templates"))

app = FastAPI(title="Two Toned Web — Lead Backend", version="1.0")

# Static sites are hosted on arbitrary domains (Netlify/CF), so the public API is
# CORS-open. The dashboard is same-origin and cookie-protected, so this is fine.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    # Loud warnings if insecure defaults are used on a non-local deployment.
    if not IS_LOCAL:
        if SESSION_SECRET == "dev-insecure-change-me":
            print("!! WARNING: SESSION_SECRET is the insecure default in production. "
                  "Set a strong SESSION_SECRET env var.")
        if ADMIN_TOKEN == "dev-admin-token":
            print("!! WARNING: ADMIN_TOKEN is the insecure default in production. "
                  "Set a strong ADMIN_TOKEN env var.")


# --------------------------------------------------------------------------- #
#  Public JSON API                                                            #
# --------------------------------------------------------------------------- #

class LeadIn(BaseModel):
    business_id: str
    name: str = ""
    phone: str = ""
    email: str = ""
    detail: str = ""
    source: str = "form"


class ChatIn(BaseModel):
    business_id: str
    session_id: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)


class BookingIn(BaseModel):
    business_id: str
    name: str = ""
    phone: str = ""
    service: str = ""
    slot_start: str = ""
    notes: str = ""


def _require_business(business_id: str) -> dict[str, Any]:
    biz = db.get_business(business_id)
    if not biz:
        raise HTTPException(status_code=404, detail="Unknown business_id")
    return biz


@app.get("/api/v1/config/{business_id}")
def get_config(business_id: str) -> dict[str, Any]:
    biz = _require_business(business_id)
    # Only expose public-safe fields.
    return {
        "business_id": biz["id"],
        "name": biz["name"],
        "phone": biz.get("phone", ""),
        "hours": biz.get("hours", ""),
    }


@app.post("/api/v1/leads")
def post_lead(lead: LeadIn) -> dict[str, Any]:
    biz = _require_business(lead.business_id)
    if not (lead.phone or lead.email):
        raise HTTPException(status_code=400, detail="A phone or email is required.")
    lead_id = db.add_lead(
        lead.business_id,
        name=lead.name,
        phone=lead.phone,
        email=lead.email,
        detail=lead.detail,
        source=lead.source or "form",
    )
    notify.notify_new_lead(biz, lead.model_dump())
    return {"ok": True, "lead_id": lead_id}


@app.post("/api/v1/chat")
def post_chat(payload: ChatIn) -> dict[str, Any]:
    biz = _require_business(payload.business_id)
    try:
        result = receptionist.chat(biz, payload.session_id, payload.message)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    return {"ok": True, **result}


def _generate_slots(days: int = 5, per_day: tuple[int, ...] = (9, 11, 13, 15)) -> list[str]:
    """Next `days` business days, at the given hours (local naive ISO strings)."""
    slots: list[str] = []
    now = datetime.now()
    day = now.date()
    added_days = 0
    # Start from tomorrow so we never offer a slot in the past.
    day = day + timedelta(days=1)
    while added_days < days:
        if day.weekday() < 5:  # Mon-Fri
            for hour in per_day:
                slots.append(datetime(day.year, day.month, day.day, hour, 0).isoformat(timespec="minutes"))
            added_days += 1
        day = day + timedelta(days=1)
    return slots


@app.get("/api/v1/bookings/slots")
def get_slots(business_id: str) -> dict[str, Any]:
    _require_business(business_id)
    taken = db.booked_slots(business_id)
    available = [s for s in _generate_slots() if s not in taken]
    return {"ok": True, "slots": available}


@app.post("/api/v1/bookings")
def post_booking(payload: BookingIn) -> dict[str, Any]:
    biz = _require_business(payload.business_id)
    if not payload.slot_start:
        raise HTTPException(status_code=400, detail="slot_start is required.")
    if not payload.phone:
        raise HTTPException(status_code=400, detail="A phone number is required.")
    if payload.slot_start in db.booked_slots(payload.business_id):
        raise HTTPException(status_code=409, detail="That time was just taken. Pick another.")
    booking_id = db.add_booking(
        payload.business_id,
        name=payload.name,
        phone=payload.phone,
        service=payload.service,
        slot_start=payload.slot_start,
        notes=payload.notes,
    )
    # A booking is also a lead — notify the owner.
    notify.notify_new_lead(
        biz,
        {
            "source": "booking",
            "name": payload.name,
            "phone": payload.phone,
            "detail": f"{payload.service or 'Service'} @ {payload.slot_start} — {payload.notes}".strip(),
        },
    )
    return {"ok": True, "booking_id": booking_id}


# --------------------------------------------------------------------------- #
#  Admin API — used by the pipeline to register businesses                    #
# --------------------------------------------------------------------------- #

class BusinessIn(BaseModel):
    business_id: str
    name: str
    phone: str = ""
    email: str = ""
    address: str = ""
    hours: str = ""
    services: str = "AC repair, heating, installation, maintenance, emergency service"
    faq: str = ""


def _check_admin(x_admin_token: Optional[str]) -> None:
    if not x_admin_token or not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(status_code=401, detail="Bad or missing admin token")


@app.post("/api/v1/admin/businesses")
def register_business(
    payload: BusinessIn,
    x_admin_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """
    Register or update a business. Called by build_site.py so the business lands
    in the SAME backend the generated site will call. Returns a generated
    dashboard password only when the business is newly created.
    """
    _check_admin(x_admin_token)
    existing = db.get_business(payload.business_id)
    password = None if existing else secrets.token_urlsafe(9)
    db.upsert_business(
        payload.business_id,
        payload.name,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        hours=payload.hours,
        services=payload.services,
        faq=payload.faq,
        password=password,
    )
    return {
        "ok": True,
        "business_id": payload.business_id,
        "created": existing is None,
        "password": password,  # None when the business already existed
        "dashboard_url": f"{PUBLIC_BASE_URL.rstrip('/')}/dashboard/login",
    }


# --------------------------------------------------------------------------- #
#  Embeddable widget                                                          #
# --------------------------------------------------------------------------- #

@app.get("/widget.js")
def widget_js() -> Response:
    js = (_HERE / "static" / "widget.js").read_text(encoding="utf-8")
    return Response(content=js, media_type="application/javascript")


# --------------------------------------------------------------------------- #
#  Owner dashboard (cookie session)                                           #
# --------------------------------------------------------------------------- #

_COOKIE = "ttw_session"


def _sign(business_id: str) -> str:
    sig = hmac.new(SESSION_SECRET.encode(), business_id.encode(), hashlib.sha256).hexdigest()
    return f"{business_id}:{sig}"


def _verify_cookie(token: Optional[str]) -> Optional[str]:
    if not token or ":" not in token:
        return None
    business_id, sig = token.rsplit(":", 1)
    expected = hmac.new(SESSION_SECRET.encode(), business_id.encode(), hashlib.sha256).hexdigest()
    return business_id if hmac.compare_digest(sig, expected) else None


def current_business(ttw_session: Optional[str] = Cookie(default=None)) -> dict[str, Any]:
    business_id = _verify_cookie(ttw_session)
    if not business_id:
        raise HTTPException(status_code=303, detail="login", headers={"Location": "/dashboard/login"})
    biz = db.get_business(business_id)
    if not biz:
        raise HTTPException(status_code=303, detail="login", headers={"Location": "/dashboard/login"})
    return biz


@app.exception_handler(HTTPException)
async def _redirect_login(request: Request, exc: HTTPException):
    # Turn the auth guard's 303 into an actual redirect for browser routes.
    if exc.status_code == 303 and "Location" in (exc.headers or {}):
        return RedirectResponse(exc.headers["Location"], status_code=303)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"ok": False, "error": exc.detail}, status_code=exc.status_code)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.get("/dashboard/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/dashboard/login")
def login_submit(
    business_id: str = Form(...),
    password: str = Form(...),
):
    biz = db.get_business(business_id.strip())
    if not biz or not db.verify_password(password, biz.get("password_hash")):
        # Re-render with an error (can't use TemplateResponse without request here).
        return HTMLResponse(
            _login_error_html(business_id),
            status_code=401,
        )
    resp = RedirectResponse("/dashboard", status_code=303)
    resp.set_cookie(
        _COOKIE, _sign(biz["id"]), httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30
    )
    return resp


def _login_error_html(business_id: str) -> str:
    return (
        "<script>alert('Wrong business ID or password.');"
        "location.href='/dashboard/login';</script>"
    )


@app.get("/dashboard/logout")
def logout():
    resp = RedirectResponse("/dashboard/login", status_code=303)
    resp.delete_cookie(_COOKIE)
    return resp


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, biz: dict[str, Any] = Depends(current_business)):
    leads = db.list_leads(biz["id"])
    bookings = db.list_bookings(biz["id"])
    sessions = db.list_recent_sessions(biz["id"])
    new_count = sum(1 for l in leads if l["status"] == "new")
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "biz": biz,
            "leads": leads,
            "bookings": bookings,
            "sessions": sessions,
            "new_count": new_count,
        },
    )


@app.post("/dashboard/leads/{lead_id}/status")
def update_lead_status(
    lead_id: int,
    status: str = Form(...),
    biz: dict[str, Any] = Depends(current_business),
):
    if status not in {"new", "contacted", "won", "lost"}:
        raise HTTPException(status_code=400, detail="Bad status")
    db.set_lead_status(biz["id"], lead_id, status)
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/dashboard/chat/{session_id}", response_class=HTMLResponse)
def view_chat(request: Request, session_id: str, biz: dict[str, Any] = Depends(current_business)):
    msgs = db.get_session_messages(biz["id"], session_id, limit=200)
    return templates.TemplateResponse(
        "chat.html", {"request": request, "biz": biz, "session_id": session_id, "msgs": msgs}
    )


@app.get("/", response_class=PlainTextResponse)
def root():
    return f"Two Toned Web backend is running. Dashboard: {PUBLIC_BASE_URL}/dashboard/login"


@app.get("/healthz")
def healthz():
    return {"ok": True}
