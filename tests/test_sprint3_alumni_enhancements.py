"""Sprint 3 enhancements: display-only filters keep access controls intact."""
from __future__ import annotations

from app.models.listing import Listing
from test_sprint3_alumni_ui import alumni_client, signed_in


def _listing(session, title, kind="job", status="published", author_id=1):
    session.add(Listing(author_id=author_id, kind=kind, title=title, body="Relevant alumni opportunity",
                        status=status, created_at="2026-11-29T00:00:00Z"))
    session.commit()


def test_search_and_kind_filter_works_on_published_board(alumni_client):
    client, db = alumni_client
    _listing(db, "Graduate Software Developer", kind="job")
    _listing(db, "Research Symposium", kind="event")
    signed_in(client, 2)
    page = client.get("/app?q=developer&kind=job")
    assert page.status_code == 200
    assert "Graduate Software Developer" in page.text
    assert "Research Symposium" not in page.text
    assert 'name="q"' in page.text
    event_page = client.get("/app?kind=event")
    assert "Research Symposium" in event_page.text
    assert "Graduate Software Developer" not in event_page.text


def test_submission_status_filter_stays_user_scoped(alumni_client):
    client, db = alumni_client
    _listing(db, "My submitted vacancy", kind="job", status="pending", author_id=2)
    _listing(db, "Other user's vacancy", kind="job", status="pending", author_id=1)
    signed_in(client, 2)
    page = client.get("/app?mine=pending")
    assert "My submitted vacancy" in page.text
    assert "Other user&#39;s vacancy" not in page.text
    assert "Other user's vacancy" not in page.text


def test_unverified_search_never_reveals_board(alumni_client):
    client, db = alumni_client
    _listing(db, "Members only internship")
    signed_in(client, 3)
    page = client.get("/app?q=internship&kind=job&updates=campaign")
    assert page.status_code == 200
    assert "Members only internship" not in page.text
    assert "Verification required" in page.text
    assert "No notifications yet" in page.text
