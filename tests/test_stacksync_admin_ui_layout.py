"""Regression checks for admin moderation layout and retained form wiring."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'app/templates/admin.html'


def test_search_has_readable_label_and_short_placeholder():
    content = SOURCE.read_text(encoding='utf-8')
    assert '<span>Search listings</span>' in content
    assert 'placeholder="Job title or keyword"' in content
    assert 'Find a pending listing' not in content
    assert 'grid-template-columns:minmax(0,1fr)' in content


def test_accessible_filter_form_keeps_query_fields():
    content = SOURCE.read_text(encoding='utf-8')
    assert 'action="/admin" method="get"' in content
    assert 'name="q" maxlength="80"' in content
    assert 'name="kind"' in content
    assert 'type="submit">Apply filters</button>' in content


def test_approval_and_rejection_actions_are_unchanged():
    content = SOURCE.read_text(encoding='utf-8')
    assert 'action="/admin/listings/{{ item.id }}/publish" method="post"' in content
    assert 'action="/admin/listings/{{ item.id }}/reject" method="post"' in content
    assert content.count('name="csrf_token" value="{{ csrf_token|e }}"') >= 2
    assert 'name="reason" minlength="5" maxlength="500"' in content


def test_rejection_details_are_collapsible_and_not_preopened():
    content = SOURCE.read_text(encoding='utf-8')
    assert '<details class="reject-disclosure">' in content
    assert '<summary>Reject listing</summary>' in content
    assert '<details class="reject-disclosure" open' not in content
    assert '<div class="decision-actions">' in content
