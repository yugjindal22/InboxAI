"""Tests for the rate-limited send queue and bounce detection."""

from datetime import datetime, timedelta, timezone

import pytest

from inboxai import bounce, queue, sending
from inboxai.config import Settings, Signature
from inboxai.models import SendEmailRequest
from inboxai.store import SendStore
from inboxai.tools.gmail import Email


@pytest.fixture
def settings(tmp_path):
    return Settings(
        data_dir=str(tmp_path),
        signature=Signature(name="Yug"),
        max_sends_per_hour=2,
        min_spacing_seconds=120,
        max_spacing_seconds=120,  # deterministic spacing
    )


@pytest.fixture
def store():
    return SendStore(":memory:")


@pytest.fixture
def fake_send(monkeypatch):
    calls = []
    monkeypatch.setattr(
        sending.gmail,
        "send_email",
        lambda **k: calls.append(k) or {"message_id": "m", "thread_id": "t"},
    )
    return calls


def _req(company, role="Intern"):
    return SendEmailRequest(
        to=[f"jobs@{company}.com"],
        subject=f"Application - {role}",
        body_text="Hi",
        company=company,
        role=role,
    )


def test_enqueue_spaces_items(settings, store):
    fixed = lambda lo, hi: 120  # noqa: E731 - deterministic spacing
    now = "2026-06-19T10:00:00+00:00"
    a = queue.enqueue_send(_req("Acme"), store=store, settings=settings, rng=fixed, now=now)
    b = queue.enqueue_send(_req("Globex"), store=store, settings=settings, rng=fixed, now=now)
    # Second item is scheduled after the first (no bursting).
    assert b["due_at"] > a["due_at"]
    assert store.pending_queue_count() == 2


def test_process_due_respects_rate_limit(settings, store, fake_send):
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    # Three due items, but max_sends_per_hour=2.
    for c in ("Acme", "Globex", "Initech"):
        store.enqueue(_req(c).model_dump(), due_at=past)

    result = queue.process_due_sends(store=store, settings=settings)
    assert result["sent"] == 2
    assert result["rate_limited"] == 1
    assert result["pending_remaining"] == 1
    assert len(fake_send) == 2


def test_process_due_skips_outside_window(tmp_path, store, fake_send):
    s = Settings(
        data_dir=str(tmp_path),
        send_window_start_hour=9,
        send_window_end_hour=17,
    )
    # 03:00 local is outside 9-17.
    night = datetime.now().astimezone().replace(hour=3, minute=0).astimezone(timezone.utc)
    store.enqueue(_req("Acme").model_dump(), due_at=night.isoformat())
    result = queue.process_due_sends(store=store, settings=s, now=night.isoformat())
    assert result["status"] == "outside_send_window"
    assert fake_send == []


# ----------------------------------------------------------------- bounce
def test_is_bounce():
    assert bounce.is_bounce("Mail Delivery Subsystem <mailer-daemon@google.com>", "x")
    assert bounce.is_bounce("someone@x.com", "Delivery Status Notification (Failure)")
    assert not bounce.is_bounce("jane@acme.com", "Re: your application")


def test_extract_failed_recipients():
    body = "Your message to careers@acme.com was not delivered. mailer-daemon@google.com"
    addrs = bounce.extract_failed_recipients(body)
    assert "careers@acme.com" in addrs
    assert all("mailer-daemon" not in a for a in addrs)


def test_process_bounces_marks_send(store):
    sid = store.record_send(company="Acme", recipient="careers@acme.com", status="sent")

    def fake_search(query, max_results):
        return [
            Email(
                id="b1",
                sender="mailer-daemon@google.com",
                subject="Delivery Status Notification (Failure)",
                content="Your message to careers@acme.com was not delivered.",
                date="d",
            )
        ]

    result = bounce.process_bounces(store=store, search_fn=fake_search)
    assert result["bounced_marked"] == 1
    assert store.get_send(sid)["status"] == "bounced"
