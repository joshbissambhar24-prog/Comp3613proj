"""Sprint 3 alumni web dashboard backed by the existing UWI Connect services.

The web UI uses the authenticated JWT-cookie user, never a supplied X-User-Id.
The separate classroom HTTP Basic gate remains in app.demo_gate.
"""
from __future__ import annotations

import secrets

from fastapi import Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AuthDep
from app.dependencies.session import SessionDep
from app.models.listing import Listing
from app.services import boards, notifications
from . import router, templates


_MESSAGES = {
    "submitted": "Your listing is awaiting administrator review.",
    "invalid": "Please provide a valid listing type, title and description.",
    "verify-required": "Only verified alumni can submit listings and browse boards.",
}


def _csrf_token(request: Request) -> str:
    token = request.session.get("alumni_form_token")
    if not isinstance(token, str) or len(token) < 24:
        token = secrets.token_urlsafe(32)
        request.session["alumni_form_token"] = token
    return token


def _require_csrf(request: Request, supplied: str) -> None:
    expected = request.session.get("alumni_form_token", "")
    if not isinstance(expected, str) or not secrets.compare_digest(expected, supplied):
        raise HTTPException(status_code=403, detail="Invalid form token")


@router.get("/app", response_class=HTMLResponse, name="user_home_view")
async def user_home_view(request: Request, user: AuthDep, db: SessionDep):
    """Show actual published listings, own submissions and Observer notifications."""
    if user.role == "admin":
        return RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)

    verified = user.role == "alumni" and bool(user.email_verified)
    kind = request.query_params.get("kind", "all")
    if kind not in {"all", "job", "event"}:
        kind = "all"
    published = boards.browse_published(kind=None if kind == "all" else kind) if verified else []
    submitted = db.exec(
        select(Listing).where(Listing.author_id == user.id).order_by(Listing.id.desc())
    ).all()
    inbox = notifications.inbox(user.id) if verified else []
    status_code = request.query_params.get("status", "")

    return templates.TemplateResponse(
        request=request,
        name="app.html",
        context={
            "user": user,
            "verified": verified,
            "published": published,
            "submissions": submitted,
            "inbox": inbox,
            "kind": kind,
            "csrf_token": _csrf_token(request),
            "notice": _MESSAGES.get(status_code, ""),
        },
    )


@router.post("/app/listings")
async def submit_listing_ui(
    request: Request,
    user: AuthDep,
    csrf_token: str = Form(...),
    kind: str = Form(...),
    title: str = Form(...),
    body: str = Form(...),
):
    """Submit a pending job/event through the existing service as the signed-in user."""
    _require_csrf(request, csrf_token)
    if user.role != "alumni":
        raise HTTPException(status_code=403, detail="Alumni access only")
    if not user.email_verified:
        return RedirectResponse("/app?status=verify-required", status_code=303)
    title, body = title.strip(), body.strip()
    if kind not in {"job", "event"} or not (3 <= len(title) <= 120) or not (5 <= len(body) <= 2000):
        return RedirectResponse("/app?status=invalid", status_code=303)
    result = boards.submit_listing(user.id, kind=kind, title=title, body=body)
    return RedirectResponse(
        "/app?status=submitted" if result.get("ok") else "/app?status=invalid",
        status_code=303,
    )
