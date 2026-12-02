"""Sprint 3 administrator web dashboard for listing approval and campaigns.

Every state-changing action takes the admin identity from the validated session
cookie and uses the existing services/Observer. Never trust X-User-Id form data.
"""
from __future__ import annotations

import secrets

from fastapi import Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AdminDep
from app.dependencies.session import SessionDep
from app.models.listing import Listing
from app.models.feature_models import ListingDecision
from app.services import boards, campaigns
from . import router, templates


_MESSAGES = {
    "published": "Listing published. Verified alumni were notified through the Observer.",
    "published-warning": "Listing published, but one or more notification deliveries failed; check the logs.",
    "rejected": "Listing rejected. No publication notification was sent.",
    "campaign-created": "Campaign draft saved. Review it before sending.",
    "campaign-sent": "Campaign sent to the verified-alumni in-app audience.",
    "campaign-cancelled": "Campaign draft cancelled. No notifications were sent.",
    "campaign-warning": "Campaign marked sent, but one or more notification deliveries failed.",
    "invalid": "Action could not be completed. Check the form or listing status.",
}


def _csrf_token(request: Request) -> str:
    token = request.session.get("admin_form_token")
    if not isinstance(token, str) or len(token) < 24:
        token = secrets.token_urlsafe(32)
        request.session["admin_form_token"] = token
    return token


def _require_csrf(request: Request, supplied: str) -> None:
    expected = request.session.get("admin_form_token", "")
    if not isinstance(expected, str) or not secrets.compare_digest(expected, supplied):
        raise HTTPException(status_code=403, detail="Invalid form token")


@router.get("/admin", response_class=HTMLResponse, name="admin_home_view")
async def admin_home_view(request: Request, user: AdminDep, db: SessionDep):
    """Manage pending listings, recent decisions and campaign drafts."""
    all_pending = boards.list_pending()
    search = request.query_params.get("q", "").strip()[:80]
    kind = request.query_params.get("kind", "all")
    if kind not in {"all", "job", "event"}:
        kind = "all"
    pending = [row for row in all_pending if (kind == "all" or row["kind"] == kind)]
    if search:
        needle = search.casefold()
        pending = [row for row in pending if needle in row["title"].casefold() or needle in row["body"].casefold()]

    # Admin-only historical decisions. No schema migration required.
    history = db.exec(
        select(Listing)
        .where(Listing.status.in_(["published", "rejected"]))
        .order_by(Listing.id.desc())
        .limit(25)
    ).all()

    decisions = db.exec(select(ListingDecision)).all()
    decision_reasons = {entry.listing_id: entry.reason for entry in decisions}
    campaigns_list = campaigns.list_campaigns()
    campaign_filter = request.query_params.get("campaign", "all")
    if campaign_filter not in {"all", "draft", "sent", "cancelled"}:
        campaign_filter = "all"
    visible_campaigns = [row for row in campaigns_list
                         if campaign_filter == "all" or row["status"] == campaign_filter]
    alert = request.query_params.get("status", "")
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "user": user,
            "pending": pending,
            "pending_total": len(all_pending),
            "q": search,
            "kind": kind,
            "history": history,
            "decision_reasons": decision_reasons,
            "campaigns": campaigns_list,
            "visible_campaigns": visible_campaigns,
            "campaign_filter": campaign_filter,
            "csrf_token": _csrf_token(request),
            "notice": _MESSAGES.get(alert, ""),
        },
    )


@router.post("/admin/listings/{listing_id}/publish")
async def publish_listing_ui(
    listing_id: int, request: Request, user: AdminDep, csrf_token: str = Form(...)
):
    _require_csrf(request, csrf_token)
    result = boards.publish_listing(user.id, listing_id)
    state = "invalid"
    if result.get("ok"):
        state = "published-warning" if result.get("notification_failures", 0) else "published"
    return RedirectResponse(f"/admin?status={state}", status_code=303)


@router.post("/admin/listings/{listing_id}/reject")
async def reject_listing_ui(
    listing_id: int, request: Request, user: AdminDep, csrf_token: str = Form(...),
    reason: str = Form("")
):
    _require_csrf(request, csrf_token)
    result = boards.reject_listing(user.id, listing_id, reason=reason)
    state = "rejected" if result.get("ok") else "invalid"
    return RedirectResponse(f"/admin?status={state}", status_code=303)


@router.post("/admin/campaigns")
async def create_campaign_ui(
    request: Request,
    user: AdminDep,
    csrf_token: str = Form(...),
    subject: str = Form(...),
    body: str = Form(...),
):
    _require_csrf(request, csrf_token)
    subject, body = subject.strip(), body.strip()
    if not (3 <= len(subject) <= 120) or not (5 <= len(body) <= 2000):
        return RedirectResponse("/admin?status=invalid", status_code=303)
    result = campaigns.create_draft(user.id, subject=subject, body=body)
    state = "campaign-created" if result.get("ok") else "invalid"
    return RedirectResponse(f"/admin?status={state}", status_code=303)


@router.post("/admin/campaigns/{campaign_id}/send")
async def send_campaign_ui(
    campaign_id: int, request: Request, user: AdminDep, csrf_token: str = Form(...)
):
    _require_csrf(request, csrf_token)
    result = campaigns.send_campaign(user.id, campaign_id)
    state = "invalid"
    if result.get("ok"):
        state = "campaign-warning" if result.get("notification_failures", 0) else "campaign-sent"
    return RedirectResponse(f"/admin?status={state}", status_code=303)

@router.post("/admin/campaigns/{campaign_id}/cancel")
async def cancel_campaign_ui(
    campaign_id: int, request: Request, user: AdminDep, csrf_token: str = Form(...)
):
    """Cancel an unsent draft without emitting an Observer notification."""
    _require_csrf(request, csrf_token)
    result = campaigns.cancel_draft(user.id, campaign_id)
    state = "campaign-cancelled" if result.get("ok") else "invalid"
    return RedirectResponse(f"/admin?status={state}", status_code=303)
