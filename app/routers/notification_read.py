"""Personal read receipts for Observer-delivered in-app notifications."""
from datetime import datetime, timezone
from fastapi import Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlmodel import select
from app.dependencies.auth import AuthDep
from app.dependencies.session import SessionDep
from app.models.notification import Notification
from app.models.feature_models import NotificationRead
from app.routers import router
from app.routers.user_home import _require_csrf


@router.post("/app/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: int, request: Request, user: AuthDep,
                                 db: SessionDep, csrf_token: str = Form(...)):
    _require_csrf(request, csrf_token)
    if user.role != "alumni" or not user.email_verified:
        raise HTTPException(status_code=403, detail="Verified alumni only")
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    existing = db.exec(select(NotificationRead).where(
        NotificationRead.notification_id == notification_id, NotificationRead.user_id == user.id
    )).first()
    if existing is None:
        db.add(NotificationRead(user_id=user.id, notification_id=notification_id,
                                read_at=datetime.now(timezone.utc).isoformat(timespec="seconds")))
        db.commit()
    return RedirectResponse("/app?updates=all", status_code=303)


@router.post("/app/notifications/read-all")
async def mark_all_read(request: Request, user: AuthDep, db: SessionDep,
                        csrf_token: str = Form(...)):
    _require_csrf(request, csrf_token)
    if user.role != "alumni" or not user.email_verified:
        raise HTTPException(status_code=403, detail="Verified alumni only")
    records = db.exec(select(Notification).where(Notification.user_id == user.id)).all()
    existing_ids = {r.notification_id for r in db.exec(
        select(NotificationRead).where(NotificationRead.user_id == user.id)).all()}
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for notification in records:
        if notification.id not in existing_ids:
            db.add(NotificationRead(user_id=user.id, notification_id=notification.id, read_at=stamp))
    db.commit()
    return RedirectResponse("/app?updates=all", status_code=303)
