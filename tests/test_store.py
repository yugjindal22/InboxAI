"""Tests for the SQLite send-log / state store."""

from datetime import datetime, timedelta, timezone

from inboxai.store import SendStore, now_iso


def _store():
    return SendStore(":memory:")


def test_record_and_get_send():
    s = _store()
    sid = s.record_send(
        recipient="careers@acme.com",
        subject="Application - Intern",
        company="Acme",
        role="Backend Intern",
        attachments=["/abs/resume.pdf"],
        status="sent",
        gmail_message_id="m1",
        sent_at=now_iso(),
    )
    row = s.get_send(sid)
    assert row["company"] == "Acme"
    assert row["attachments"] == ["/abs/resume.pdf"]
    assert row["status"] == "sent"


def test_has_applied_by_company_role():
    s = _store()
    s.record_send(company="Acme", role="Backend Intern", recipient="jobs@acme.com", status="sent")
    assert s.has_applied(company="Acme", role="Backend Intern") is True
    # Case-insensitive.
    assert s.has_applied(company="acme", role="backend intern") is True
    # Different role -> not a duplicate.
    assert s.has_applied(company="Acme", role="Frontend Intern") is False


def test_has_applied_by_email():
    s = _store()
    s.record_send(company="Acme", recipient="jobs@acme.com", status="draft")
    assert s.has_applied(email="jobs@acme.com") is True
    assert s.has_applied(email="other@x.com") is False


def test_rate_limit_counters():
    s = _store()
    s.record_send(status="sent", sent_at=now_iso())
    s.record_send(status="sent", sent_at=now_iso())
    one_hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert s.count_sent_since(one_hour_ago) == 2
    assert s.last_sent_at() is not None


def test_queue_enqueue_and_due():
    s = _store()
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    s.enqueue({"to": ["a@x.com"], "subject": "hi"}, due_at=past)
    s.enqueue({"to": ["b@x.com"], "subject": "later"}, due_at=future)
    due = s.due_queue_items()
    assert len(due) == 1
    assert due[0]["payload"]["to"] == ["a@x.com"]
    assert s.pending_queue_count() == 2

    s.mark_queue(due[0]["id"], "done", send_id=42)
    assert s.pending_queue_count() == 1


def test_followup_candidates():
    s = _store()
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    recent = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    sid_old = s.record_send(company="Old", status="sent", sent_at=old)
    s.record_send(company="Recent", status="sent", sent_at=recent)
    sid_replied = s.record_send(company="Replied", status="sent", sent_at=old)
    s.record_reply(sid_replied, "interview")

    candidates = s.followup_candidates(after_days=5, max_followups=1)
    ids = {c["id"] for c in candidates}
    assert sid_old in ids
    assert sid_replied not in ids  # already replied -> never nudge

    # Once it has hit the follow-up cap it drops out.
    s.update_send(sid_old, followup_count=1)
    assert sid_old not in {c["id"] for c in s.followup_candidates(5, 1)}
