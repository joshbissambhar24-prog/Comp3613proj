"""Stage 04 acceptance tests, adapted from the original enhancement pack."""
import re
from app.models.user import User
from test_sprint3_admin_ui import admin_client, signed_in as admin_login



def csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_admin_manual_eligibility_refuses_external_domain(admin_client):
    client, db=admin_client
    admin_login(client,1)
    page=client.get("/admin/alumni")
    assert page.status_code==200
    denied=client.post("/admin/alumni/3/verify",data={"csrf_token":csrf(page.text)},follow_redirects=False)
    assert denied.status_code==400  # fixture user3@example.com is not institutional
    assert db.get(User,3).email_verified==0


def test_admin_manual_eligibility_approves_institutional_domain(admin_client):
    client, db = admin_client
    db.add(User(id=4, username="alumni4", email="alumni4@my.uwi.edu",
                password="unused-test-hash", role="alumni", email_verified=0,
                display_name="Institutional Test Alum"))
    db.commit()
    admin_login(client, 1)
    page=client.get("/admin/alumni")
    assert "Institutional Test Alum" in page.text
    response=client.post("/admin/alumni/4/verify",data={"csrf_token":csrf(page.text)},follow_redirects=False)
    assert response.status_code==303
    db.expire_all()
    assert db.get(User,4).email_verified == 1
