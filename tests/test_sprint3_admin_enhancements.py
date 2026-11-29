"""Sprint 3 enhancements: admin decision history and cancellable drafts."""
from __future__ import annotations

from app.services import boards, campaigns, notifications
from test_sprint3_admin_ui import admin_client, signed_in, csrf


def test_cancel_draft_uses_admin_session_and_no_observer_send(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    token = csrf(client.get("/admin").text)
    created = campaigns.create_draft(1, subject="Unused draft", body="This is only a draft")
    campaign_id = created["campaign"]["id"]
    response = client.post(f"/admin/campaigns/{campaign_id}/cancel", data={"csrf_token": token}, follow_redirects=False)
    assert response.status_code == 303
    assert "campaign-cancelled" in response.headers["location"]
    assert campaigns.list_campaigns()[0]["status"] == "cancelled"
    assert campaigns.send_campaign(1, campaign_id)["ok"] is False
    assert notifications.inbox(2) == []
    assert "Cancelled draft" in client.get("/admin").text


def test_cancellation_denied_to_alumni_and_invalid_csrf(admin_client):
    client, _ = admin_client
    created = campaigns.create_draft(1, subject="Private draft", body="Still unsent")
    campaign_id = created["campaign"]["id"]
    signed_in(client, 2)
    denied = client.post(f"/admin/campaigns/{campaign_id}/cancel", data={"csrf_token":"bogus"}, follow_redirects=False)
    assert denied.status_code == 401
    signed_in(client, 1)
    invalid = client.post(f"/admin/campaigns/{campaign_id}/cancel", data={"csrf_token":"bogus"}, follow_redirects=False)
    assert invalid.status_code == 403
    assert campaigns.list_campaigns()[0]["status"] == "draft"


def test_recent_decision_history_shows_final_status(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    listing_id = boards.list_pending()[0]["id"]
    assert boards.reject_listing(1, listing_id)["ok"]
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Recent publication decisions" in page.text
    assert "Graduate internship" in page.text
    assert "rejected" in page.text


def test_filter_pending_by_kind_and_query(admin_client):
    client, _ = admin_client
    signed_in(client, 1)
    page = client.get("/admin?kind=event&q=internship")
    assert page.status_code == 200
    assert "Showing 0 of 1 pending listings" in page.text
    assert "Graduate internship" not in page.text
