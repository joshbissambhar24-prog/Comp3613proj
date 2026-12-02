"""Stage 02 acceptance tests, adapted from the original enhancement pack."""
import re
from sqlmodel import select
from app.models.feature_models import ListingDecision, NotificationRead
from app.services import boards, notifications
from test_sprint3_alumni_ui import alumni_client, signed_in as alumni_login
from test_sprint3_admin_ui import admin_client, signed_in as admin_login



def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_rejection_reason_generates_only_author_notice(admin_client):
    client, db=admin_client
    admin_login(client,1)
    listing_id=boards.list_pending()[0]["id"]
    page=client.get("/admin")
    result=client.post(f"/admin/listings/{listing_id}/reject",data={
        "csrf_token":csrf(page.text),"reason":"Insufficient opportunity details"},follow_redirects=False)
    assert result.status_code==303
    decision=db.exec(select(ListingDecision).where(ListingDecision.listing_id==listing_id)).one()
    assert decision.reason=="Insufficient opportunity details"
    assert notifications.inbox(2)[0]["event_type"]=="listing.rejected"
    assert notifications.inbox(3)==[]


def test_notification_read_marking(alumni_client):
    client, db=alumni_client
    alumni_login(client,2)
    created=boards.submit_listing(2,kind="job",title="Notification example",body="Test job announcement")
    assert created["ok"]
    assert boards.publish_listing(1,created["listing"]["id"])["ok"]
    page=client.get("/app")
    assert "unread" in page.text and "Mark read" in page.text
    msg=notifications.inbox(2)[0]
    result=client.post(f"/app/notifications/{msg['id']}/read",
                       data={"csrf_token":csrf(page.text)},follow_redirects=False)
    assert result.status_code==303
    assert db.exec(select(NotificationRead).where(NotificationRead.user_id==2)).first() is not None
    assert "0 unread" in client.get("/app").text
