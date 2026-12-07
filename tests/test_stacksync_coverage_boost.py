"""Additional regression tests for StackSync's existing web workflows.

These tests use the project's existing isolated SQLite fixtures. They do not
modify production source code or contact the live Render site.
"""

import pytest
from sqlmodel import select

from app.models.feature_models import NotificationRead, OpportunityMetadata, VerificationReview
from app.services import accounts, boards, campaigns, notifications
from test_sprint3_admin_ui import (
    admin_client,
    csrf as admin_csrf,
    signed_in as admin_login,
)
from test_sprint3_alumni_ui import (
    alumni_client,
    csrf as alumni_csrf,
    signed_in as alumni_login,
)


def test_admin_verification_reject_requires_meaningful_reason(admin_client):
    client, db = admin_client
    admin_login(client, 1)
    token = admin_csrf(client.get("/admin/alumni").text)

    invalid = client.post(
        "/admin/alumni/3/reject",
        data={"csrf_token": token, "reason": "no"},
        follow_redirects=False,
    )
    assert invalid.status_code == 400
    assert db.exec(select(VerificationReview)).first() is None

    accepted = client.post(
        "/admin/alumni/3/reject",
        data={"csrf_token": token, "reason": "No institutional verification evidence"},
        follow_redirects=False,
    )
    assert accepted.status_code == 303
    db.expire_all()
    review = db.exec(select(VerificationReview).where(VerificationReview.user_id == 3)).one()
    assert review.status == "rejected"
    assert review.reason == "No institutional verification evidence"


def test_admin_verification_repeated_rejection_updates_one_review(admin_client):
    client, db = admin_client
    admin_login(client, 1)
    token = admin_csrf(client.get("/admin/alumni").text)
    for reason in ("Missing university details", "Institutional identity still unconfirmed"):
        result = client.post(
            "/admin/alumni/3/reject",
            data={"csrf_token": token, "reason": reason},
            follow_redirects=False,
        )
        assert result.status_code == 303
    db.expire_all()
    records = db.exec(select(VerificationReview).where(VerificationReview.user_id == 3)).all()
    assert len(records) == 1
    assert records[0].reason == "Institutional identity still unconfirmed"


def test_admin_verify_missing_user_or_admin_target_returns_404(admin_client):
    client, _ = admin_client
    admin_login(client, 1)
    token = admin_csrf(client.get("/admin/alumni").text)
    for user_id in (999999, 1):
        result = client.post(
            f"/admin/alumni/{user_id}/verify",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        assert result.status_code == 404


def test_admin_verification_invalid_csrf_returns_403(admin_client):
    client, db = admin_client
    admin_login(client, 1)
    result = client.post(
        "/admin/alumni/3/reject",
        data={"csrf_token": "invalid", "reason": "Needs institutional evidence"},
        follow_redirects=False,
    )
    assert result.status_code == 403
    assert db.exec(select(VerificationReview)).first() is None


def test_read_notification_not_found_and_bad_csrf(alumni_client):
    client, _ = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)
    missing = client.post(
        "/app/notifications/999999/read",
        data={"csrf_token": token}, follow_redirects=False,
    )
    assert missing.status_code == 404
    invalid = client.post(
        "/app/notifications/999999/read",
        data={"csrf_token": "invalid"}, follow_redirects=False,
    )
    assert invalid.status_code == 403


def test_mark_single_notification_read_twice_is_idempotent(alumni_client):
    client, db = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)
    added = boards.submit_listing(2, kind="job", title="One notification", body="Test posting for read status")
    assert added["ok"]
    assert boards.publish_listing(1, added["listing"]["id"])["ok"]
    message_id = notifications.inbox(2)[0]["id"]

    for _ in range(2):
        result = client.post(
            f"/app/notifications/{message_id}/read",
            data={"csrf_token": token}, follow_redirects=False,
        )
        assert result.status_code == 303
    db.expire_all()
    records = db.exec(select(NotificationRead).where(NotificationRead.user_id == 2)).all()
    assert len(records) == 1
    assert records[0].notification_id == message_id


def test_mark_all_read_is_idempotent_across_both_event_types(alumni_client):
    client, db = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)

    posted = boards.submit_listing(2, kind="job", title="Multiple notifications", body="A graduate role to publish")
    assert posted["ok"]
    assert boards.publish_listing(1, posted["listing"]["id"])["ok"]
    draft = campaigns.create_draft(1, subject="Graduate careers event", body="Join a virtual alumni careers event")
    assert draft["ok"]
    assert campaigns.send_campaign(1, draft["campaign"]["id"])["ok"]
    assert len(notifications.inbox(2)) == 2

    for _ in range(2):
        result = client.post(
            "/app/notifications/read-all",
            data={"csrf_token": token}, follow_redirects=False,
        )
        assert result.status_code == 303
    db.expire_all()
    assert len(db.exec(select(NotificationRead).where(NotificationRead.user_id == 2)).all()) == 2
    assert "0 unread" in client.get("/app").text


def test_unverified_alumnus_cannot_mark_all_read(alumni_client):
    client, _ = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)
    alumni_login(client, 3)
    blocked = client.post(
        "/app/notifications/read-all",
        data={"csrf_token": token}, follow_redirects=False,
    )
    assert blocked.status_code == 403


def test_admin_cannot_mark_alumni_notifications_read(alumni_client):
    client, _ = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)
    alumni_login(client, 1)
    blocked = client.post(
        "/app/notifications/read-all",
        data={"csrf_token": token}, follow_redirects=False,
    )
    assert blocked.status_code == 403


def test_verification_policy_missing_admin_and_alumni_states():
    assert accounts.require_verified_alumni(None) == "unknown user"
    assert accounts.require_verified_alumni({"role": "admin", "email_verified": 0}) is None
    assert accounts.require_verified_alumni({"role": "alumni", "email_verified": 0}) == "email not verified"
    assert accounts.require_verified_alumni({"role": "alumni", "email_verified": 1}) is None


@pytest.mark.parametrize("url,expected", [
    ("javascript:alert(1)", ""),
    ("https://user:pass@example.com/jobs", ""),
    ("https:///missing-host", ""),
    ("https://example.com/jobs", "https://example.com/jobs"),
])
def test_opportunity_url_rejects_unsafe_links(alumni_client, url, expected):
    client, db = alumni_client
    alumni_login(client, 2)
    token = alumni_csrf(client.get("/app").text)
    result = client.post(
        "/app/listings",
        data={
            "csrf_token": token,
            "kind": "job",
            "title": "Graduate developer position",
            "body": "An example job opportunity for testing",
            "application_url": url,
        },
        follow_redirects=False,
    )
    assert result.status_code == 303
    assert "status=submitted" in result.headers["location"]
    db.expire_all()
    metadata = db.exec(select(OpportunityMetadata)).one()
    assert metadata.application_url == expected
