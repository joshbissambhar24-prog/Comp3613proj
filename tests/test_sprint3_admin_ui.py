"""Sprint 3 administrator UI: approval, campaigns and Observer delivery."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.database import get_session
from app.main import app
from app.models.listing import Listing
from app.models.user import User
from app.services import accounts, board_auth, boards, campaigns, notification_observer
from app.services import notifications, recipient_policy
from app.services.event_bus import NotificationSubject
from app.services.notification_observer import InAppNotificationObserver
from app.services.retry_observer import RetryObserver
from app.utilities.security import create_access_token


@pytest.fixture
def admin_client(test_session, monkeypatch):
    monkeypatch.setenv("ENV", "development")
    for module in (
        accounts, board_auth, boards, campaigns, notification_observer,
        notifications, recipient_policy,
    ):
        monkeypatch.setattr(module, "engine", test_session.bind)
    monkeypatch.setattr(notifications, "subject", NotificationSubject())
    monkeypatch.setattr(
        notifications,
        "_persistence_observer", RetryObserver(InAppNotificationObserver(), max_attempts=3),
    )

    def test_db():
        with Session(test_session.bind) as session:
            yield session

    app.dependency_overrides[get_session] = test_db
    for user_id, role, verified in ((1, "admin", 1), (2, "alumni", 1), (3, "alumni", 0)):
        test_session.add(User(
            id=user_id, username=f"sprint3_admin_{user_id}",
            email=f"sprint3_admin_{user_id}@example.com", password="unused-test-hash",
            role=role, email_verified=verified, display_name=f"Test User {user_id}",
        ))
    test_session.add(Listing(
        author_id=2, kind="job", title="Graduate internship", body="Entry level role",
        status="pending", created_at="2026-11-28T00:00:00Z",
    ))
    test_session.commit()
    client = TestClient(app)
    yield client, test_session
    client.close()
    app.dependency_overrides.pop(get_session, None)


def signed_in(client, user_id):
    client.cookies.set("access_token", create_access_token({"sub": str(user_id), "role": "admin"}))


def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "Admin forms should include a CSRF token"
    return match.group(1)


def test_admin_can_publish_and_notify_verified_alumni(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Graduate internship" in page.text
    listing_id = boards.list_pending()[0]["id"]
    response = client.post(f"/admin/listings/{listing_id}/publish", data={
        "csrf_token": csrf(page.text)
    }, follow_redirects=False)
    assert response.status_code == 303
    assert "status=published" in response.headers["location"]
    assert len(notifications.inbox(2)) == 1
    assert notifications.inbox(3) == []
    assert boards.browse_published()[0]["title"] == "Graduate internship"


def test_admin_campaign_draft_and_send_uses_observer(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    token = csrf(client.get("/admin").text)
    created = client.post("/admin/campaigns", data={
        "csrf_token": token, "subject": "Career development",
        "body": "Alumni opportunities this month.",
    }, follow_redirects=False)
    assert created.status_code == 303
    assert "status=campaign-created" in created.headers["location"]
    drafts = campaigns.list_campaigns()
    assert len(drafts) == 1 and drafts[0]["status"] == "draft"
    sent = client.post(f"/admin/campaigns/{drafts[0]['id']}/send", data={
        "csrf_token": token
    }, follow_redirects=False)
    assert sent.status_code == 303
    assert "status=campaign-sent" in sent.headers["location"]
    assert len(notifications.inbox(2)) == 1
    assert notifications.inbox(2)[0]["event_type"] == "campaign.sent"
    assert notifications.inbox(3) == []
    # Sending the same campaign twice does not notify again.
    repeated = client.post(f"/admin/campaigns/{drafts[0]['id']}/send", data={
        "csrf_token": token
    }, follow_redirects=False)
    assert repeated.status_code == 303
    assert "status=invalid" in repeated.headers["location"]
    assert len(notifications.inbox(2)) == 1


def test_alumni_cannot_access_admin_ui_even_with_spoofed_header(admin_client):
    client, _ = admin_client
    signed_in(client, 2)
    denied = client.get("/admin", headers={"X-User-Id": "1"})
    assert denied.status_code == 401
    denied_action = client.post("/admin/campaigns", headers={"X-User-Id": "1"}, data={
        "csrf_token": "malicious", "subject": "Spoofed campaign", "body": "Should be blocked",
    }, follow_redirects=False)
    assert denied_action.status_code == 401
    assert campaigns.list_campaigns() == []


def test_admin_reject_and_csrf_guard(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    listing_id = boards.list_pending()[0]["id"]
    bad = client.post(f"/admin/listings/{listing_id}/reject", data={
        "csrf_token": "invalid-token"
    }, follow_redirects=False)
    assert bad.status_code == 403
    token = csrf(client.get("/admin").text)
    result = client.post(f"/admin/listings/{listing_id}/reject", data={
        "csrf_token": token
    }, follow_redirects=False)
    assert result.status_code == 303
    assert "status=rejected" in result.headers["location"]
    assert boards.list_pending() == []
    assert notifications.inbox(2) == []
