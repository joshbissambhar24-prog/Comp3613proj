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
from app.models.feature_models import OpportunityMetadata
from app.models.feature_models import NotificationRead, ListingDecision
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
    # Filters are display-only and never weaken the verified-alumni check.
    search = request.query_params.get("q", "").strip()[:80]
    mine_filter = request.query_params.get("mine", "all")
    if mine_filter not in {"all", "pending", "published", "rejected"}:
        mine_filter = "all"
    updates_filter = request.query_params.get("updates", "all")
    if updates_filter not in {"all", "listing", "campaign"}:
        updates_filter = "all"

    all_published = boards.browse_published() if verified else []
    published = [row for row in all_published if kind == "all" or row["kind"] == kind]
    if search and verified:
        needle = search.casefold()
        published = [row for row in published if needle in row["title"].casefold() or needle in row["body"].casefold()]

    all_submitted = db.exec(
        select(Listing).where(Listing.author_id == user.id).order_by(Listing.id.desc())
    ).all()
    submitted = [row for row in all_submitted if mine_filter == "all" or row.status == mine_filter]

    all_notifications = notifications.inbox(user.id) if verified else []
    read_ids = {row.notification_id for row in db.exec(
        select(NotificationRead).where(NotificationRead.user_id == user.id)
    ).all()} if verified else set()
    for message in all_notifications:
        message["is_read"] = message["id"] in read_ids
    unread_count = sum(not item["is_read"] for item in all_notifications)
    own_listing_ids = [row.id for row in all_submitted]
    rejection_records = db.exec(select(ListingDecision).where(
        ListingDecision.listing_id.in_(own_listing_ids)
    )).all() if verified and own_listing_ids else []
    decision_reasons = {row.listing_id: row.reason for row in rejection_records}
    inbox = [item for item in all_notifications if updates_filter == "all"
             or (item["event_type"].startswith("listing.") if updates_filter == "listing" else item["event_type"] == "campaign.sent")]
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
            "unread_count": unread_count,
            "decision_reasons": decision_reasons,
            "kind": kind,
            "q": search,
            "mine_filter": mine_filter,
            "updates_filter": updates_filter,
            "total_published": len(all_published),
            "total_submissions": len(all_submitted),
            "total_notifications": len(all_notifications),
            "csrf_token": _csrf_token(request),
            "notice": _MESSAGES.get(status_code, ""),
        },
    )


@router.post("/app/listings")
async def submit_listing_ui(
    request: Request,
    user: AuthDep,
    db: SessionDep,
    csrf_token: str = Form(...),
    kind: str = Form(...),
    title: str = Form(...),
    body: str = Form(...),
    organizer: str = Form(""),
    location: str = Form(""),
    date_or_deadline: str = Form(""),
    application_url: str = Form(""),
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
    if result.get("ok"):
        organizer, location = organizer.strip()[:120], location.strip()[:160]
        date_or_deadline = date_or_deadline.strip()[:80]
        application_url = application_url.strip()[:400]
        if application_url:
            from urllib.parse import urlsplit
            parsed = urlsplit(application_url)
            if parsed.scheme.lower() not in {"https", "http"} or not parsed.netloc or parsed.username or parsed.password:
                application_url = ""  # Never render untrusted javascript/data links.
        metadata = OpportunityMetadata(listing_id=result["listing"]["id"],
                                       organizer=organizer, location=location,
                                       date_or_deadline=date_or_deadline,
                                       application_url=application_url)
        db.add(metadata)
        db.commit()
    return RedirectResponse(
        "/app?status=submitted" if result.get("ok") else "/app?status=invalid",
        status_code=303,
    )
