"""Sprint 3 alumni UI: authenticated browser forms and real Observer delivery."""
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
def alumni_client(test_session, monkeypatch):
    monkeypatch.setenv("ENV", "development")  # HTTP Basic gate is for Render only
    for module in (
        accounts, board_auth, boards, campaigns, notification_observer,
        notifications, recipient_policy,
    ):
        monkeypatch.setattr(module, "engine", test_session.bind)
    monkeypatch.setattr(notifications, "subject", NotificationSubject())
    monkeypatch.setattr(
        notifications,
        "_persistence_observer",
        RetryObserver(InAppNotificationObserver(), max_attempts=3),
    )

    def test_db():
        with Session(test_session.bind) as session:
            yield session

    app.dependency_overrides[get_session] = test_db
    for user_id, role, verified in ((1, "admin", 1), (2, "alumni", 1), (3, "alumni", 0)):
        test_session.add(User(
            id=user_id, username=f"sprint3_{user_id}",
            email=f"sprint3_{user_id}@example.com", password="unused-test-hash",
            role=role, email_verified=verified, display_name=f"Test User {user_id}",
        ))
    test_session.commit()
    client = TestClient(app)
    yield client, test_session
    client.close()
    app.dependency_overrides.pop(get_session, None)


def signed_in(client, user_id):
    client.cookies.set("access_token", create_access_token({"sub": str(user_id), "role": "alumni"}))


def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "Signed-in form must contain a CSRF token"
    return match.group(1)


def test_verified_alumnus_can_submit_pending_listing(alumni_client):
    client, _ = alumni_client
    signed_in(client, 2)
    page = client.get("/app")
    assert page.status_code == 200
    assert "Submit an opportunity" in page.text
    response = client.post("/app/listings", data={
        "csrf_token": csrf(page.text), "kind": "job",
        "title": "Junior software engineer", "body": "Apply to the graduate programme.",
    }, follow_redirects=False)
    assert response.status_code == 303
    assert "status=submitted" in response.headers["location"]
    assert "Junior software engineer" in client.get("/app").text
    assert "pending" in client.get("/app").text
    # The pending listing is not yet on the public board.
    assert all(x["title"] != "Junior software engineer" for x in boards.browse_published())


def test_unverified_cannot_browse_or_submit(alumni_client):
    client, session = alumni_client
    session.add(Listing(
        author_id=1, kind="job", title="Private published opportunity",
        body="Should only be shown to verified alumni", status="published",
        created_at="2026-11-28T00:00:00Z",
    ))
    session.commit()
    # Obtain a valid CSRF token from a verified user's visible form first.
    # Then switch to an unverified account in the same browser session to
    # test authorization rather than failing early on a missing CSRF token.
    signed_in(client, 2)
    valid_csrf = csrf(client.get("/app").text)
    signed_in(client, 3)
    page = client.get("/app")
    assert page.status_code == 200
    assert "Verification required" in page.text
    assert "Private published opportunity" not in page.text
    assert 'name="csrf_token"' not in page.text
    # Attackers cannot impersonate a verified user via the old X-User-Id header.
    denied = client.post("/app/listings", headers={"X-User-Id": "2"}, data={
        "csrf_token": valid_csrf, "kind": "job",
        "title": "Impersonated posting", "body": "Should not be accepted",
    }, follow_redirects=False)
    assert denied.status_code == 303
    assert "verify-required" in denied.headers["location"]
    assert "Impersonated posting" not in client.get("/app").text


def test_missing_csrf_is_rejected(alumni_client):
    client, _ = alumni_client
    signed_in(client, 2)
    response = client.post("/app/listings", data={
        "csrf_token": "not-valid", "kind": "event",
        "title": "Campus networking", "body": "Join our alumni night",
    }, follow_redirects=False)
    assert response.status_code == 403


def test_observer_notification_appears_in_alumni_dashboard(alumni_client):
    client, _ = alumni_client
    signed_in(client, 2)
    created = boards.submit_listing(2, kind="event", title="Alumni networking", body="Join us on campus")
    assert created["ok"] is True
    published = boards.publish_listing(1, created["listing"]["id"])
    assert published["ok"] is True
    assert published["notification_failures"] == 0
    page = client.get("/app")
    assert "Observer notifications" in page.text
    assert "Alumni networking" in page.text
    assert "listing:" in page.text


def test_display_escapes_untrusted_listing_html(alumni_client):
    client, session = alumni_client
    session.add(Listing(
        author_id=1, kind="job", title="<script>alert(1)</script>",
        body="Potential XSS <img src=x onerror=alert(2)>", status="published",
        created_at="2026-11-28T00:00:00Z",
    ))
    session.commit()
    signed_in(client, 2)
    page = client.get("/app")
    assert "&lt;script&gt;" in page.text
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;img" in page.text
