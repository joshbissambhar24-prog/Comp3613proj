"""Sprint 3 administrator web dashboard for listing approval and campaigns.

Every state-changing action takes the admin identity from the validated session
cookie and uses the existing services/Observer. Never trust X-User-Id form data.
"""
from __future__ import annotations

import secrets

from fastapi import Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.dependencies.auth import AdminDep
from app.services import boards, campaigns
from . import router, templates


_MESSAGES = {
    "published": "Listing published. Verified alumni were notified through the Observer.",
    "published-warning": "Listing published, but one or more notification deliveries failed; check the logs.",
    "rejected": "Listing rejected. No publication notification was sent.",
    "campaign-created": "Campaign draft saved. Review it before sending.",
    "campaign-sent": "Campaign sent to the verified-alumni in-app audience.",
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
async def admin_home_view(request: Request, user: AdminDep):
    """Manage pending listings and campaign drafts in a usable web interface."""
    pending = boards.list_pending()
    campaigns_list = campaigns.list_campaigns()
    alert = request.query_params.get("status", "")
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "user": user,
            "pending": pending,
            "campaigns": campaigns_list,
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
    listing_id: int, request: Request, user: AdminDep, csrf_token: str = Form(...)
):
    _require_csrf(request, csrf_token)
    result = boards.reject_listing(user.id, listing_id)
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
