"""Stage 01 focused source checks (run entire existing suite too)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_public_demo_password_footer_removed():
    landing = (ROOT / "app/templates/landing.html").read_text(encoding="utf-8")
    assert '<footer class="landing-foot">' not in landing


def test_opportunity_navigation_replaces_docs_link():
    base = (ROOT / "app/templates/authenticated-base.html").read_text(encoding="utf-8")
    assert 'href="/app" aria-label="Opportunity hub"' in base


def test_keyboard_focus_has_visible_outline():
    base = (ROOT / "app/templates/base.html").read_text(encoding="utf-8")
    assert ":focus-visible" in base
