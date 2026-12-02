"""Stage 05 acceptance tests, adapted from the original enhancement pack."""
from pathlib import Path
from app.services import accounts



def test_institutional_domain_is_not_a_substring():
    assert accounts.looks_like_uwi_email("alum@my.uwi.edu")
    assert not accounts.looks_like_uwi_email("alumni.fakeuwi@example.com")
    assert not accounts.looks_like_uwi_email("foo@my.uwi.edu.evil.com")
    assert accounts.register("admin@example.com", "dummy", "No admin", role="admin")["ok"] is False


def test_legacy_api_lockout_is_present():
    source = (Path(__file__).resolve().parents[1] / "app/main.py").read_text(encoding="utf-8")
    assert "block_unsafe_legacy_api_in_production" in source
