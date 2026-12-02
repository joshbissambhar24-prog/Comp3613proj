"""Administrator-side account eligibility review for classroom demonstration.

NOT a substitute for actual verification of control over an institutional mailbox.
"""
from datetime import datetime, timezone
from fastapi import Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AdminDep
from app.dependencies.session import SessionDep
from app.models.user import User
from app.models.feature_models import VerificationReview
from app.routers import router, templates
from app.routers.admin_home import _require_csrf, _csrf_token
from app.services.accounts import looks_like_uwi_email


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@router.get("/admin/alumni", response_class=HTMLResponse)
async def alumni_verification_queue(request: Request, user: AdminDep, db: SessionDep):
    pending = db.exec(select(User).where(User.role == "alumni", User.email_verified == 0)
                      .order_by(User.id.desc())).all()
    reviews = db.exec(select(VerificationReview)).all()
    return templates.TemplateResponse(request=request, name="alumni-verification.html", context={
        "user": user, "pending": pending,
        "reviews": {entry.user_id: entry for entry in reviews},
        "csrf_token": _csrf_token(request),
        "notice": request.query_params.get("notice", ""),
    })


@router.post("/admin/alumni/{user_id}/verify")
async def admin_manual_verify(user_id: int, request: Request, user: AdminDep,
                              db: SessionDep, csrf_token: str = Form(...)):
    _require_csrf(request, csrf_token)
    target = db.get(User, user_id)
    if target is None or target.role != "alumni":
        raise HTTPException(status_code=404, detail="Alumnus not found")
    if not looks_like_uwi_email(str(target.email)):
        raise HTTPException(status_code=400, detail="Institutional domain required")
    target.email_verified = 1  # Classroom manual review only; NOT mailbox ownership proof.
    db.add(target)
    prior = db.exec(select(VerificationReview).where(VerificationReview.user_id == user_id)).first()
    if prior is None:
        prior = VerificationReview(user_id=user_id, admin_id=user.id, status="approved",
                                   reason="Manual demonstration review", reviewed_at=_now())
    prior.admin_id, prior.status, prior.reason, prior.reviewed_at = (
        user.id, "approved", "Manual demonstration review", _now()
    )
    db.add(prior)
    db.commit()
    return RedirectResponse("/admin/alumni?notice=manual-approval-recorded", status_code=303)


@router.post("/admin/alumni/{user_id}/reject")
async def admin_reject_eligibility(user_id: int, request: Request, user: AdminDep,
                                  db: SessionDep, csrf_token: str = Form(...),
                                  reason: str = Form(...)):
    _require_csrf(request, csrf_token)
    target = db.get(User, user_id)
    if target is None or target.role != "alumni":
        raise HTTPException(status_code=404, detail="Alumnus not found")
    reason = reason.strip()
    if not (5 <= len(reason) <= 400):
        raise HTTPException(status_code=400, detail="Reason must be 5–400 characters")
    prior = db.exec(select(VerificationReview).where(VerificationReview.user_id == user_id)).first()
    if prior is None:
        prior = VerificationReview(user_id=user_id, admin_id=user.id, status="rejected",
                                   reason=reason, reviewed_at=_now())
    prior.admin_id, prior.status, prior.reason, prior.reviewed_at = user.id, "rejected", reason, _now()
    db.add(prior)
    db.commit()
    return RedirectResponse("/admin/alumni?notice=review-rejected", status_code=303)
