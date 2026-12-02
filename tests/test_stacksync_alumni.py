"""Stage 03 acceptance tests, adapted from the original enhancement pack."""
import re
from sqlmodel import select
from app.models.listing import Listing
from app.models.user import User
from app.models.feature_models import SavedOpportunity, EventRsvp
from test_sprint3_alumni_ui import alumni_client, signed_in as alumni_login



def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def add_published(db, kind="job", title="Graduate role"):
    item=Listing(author_id=1, kind=kind, title=title, body="Safe demonstration listing body",
                 status="published", created_at="2026-11-30T10:00:00Z")
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def test_opportunity_details_and_saved_bookmarks(alumni_client):
    client, db = alumni_client
    item=add_published(db)
    alumni_login(client, 2)
    listing=client.get(f"/app/opportunities/{item.id}")
    assert listing.status_code==200 and "Graduate role" in listing.text
    r=client.post(f"/app/opportunities/{item.id}/save",
                  data={"csrf_token":csrf(listing.text)},follow_redirects=False)
    assert r.status_code==303
    assert "Graduate role" in client.get("/app/saved").text
    assert len(db.exec(select(SavedOpportunity).where(SavedOpportunity.user_id==2)).all())==1
    r=client.post(f"/app/opportunities/{item.id}/save",
                  data={"csrf_token":csrf(client.get(f'/app/opportunities/{item.id}').text)},follow_redirects=False)
    assert r.status_code==303
    assert db.exec(select(SavedOpportunity).where(SavedOpportunity.user_id==2)).first() is None


def test_private_opportunity_not_visible_to_unverified(alumni_client):
    client, db=alumni_client
    item=add_published(db)
    alumni_login(client, 3)
    assert client.get(f"/app/opportunities/{item.id}").status_code==403
    assert client.get("/app/saved").status_code==403


def test_event_demo_rsvp_idempotent(alumni_client):
    client, db=alumni_client
    item=add_published(db,kind="event",title="Alumni meetup")
    alumni_login(client,2)
    page=client.get(f"/app/opportunities/{item.id}")
    for _ in range(2):
        response=client.post(f"/app/opportunities/{item.id}/rsvp",
                             data={"csrf_token":csrf(page.text)},follow_redirects=False)
        assert response.status_code==303
    assert len(db.exec(select(EventRsvp).where(EventRsvp.user_id==2)).all())==1
    assert "RSVP recorded" in client.get(f"/app/opportunities/{item.id}").text


def test_profile_update_changes_only_own_profile(alumni_client):
    client, db=alumni_client
    alumni_login(client,2)
    token=csrf(client.get("/app/profile").text)
    result=client.post("/app/profile",data={"csrf_token":token,"display_name":"Alumni Tester",
                                           "headline":"Software engineer","bio":"Synthetic example",
                                           "interests":"Programming"},follow_redirects=False)
    assert result.status_code==303
    assert "Software engineer" in client.get("/app/profile").text
    db.expire_all()
    assert db.get(User,2).display_name=="Alumni Tester"
    assert db.get(User,3).display_name!="Alumni Tester"
