"""Tests for inbox intelligence: reply triage, follow-ups, search."""

from datetime import datetime, timedelta, timezone

from inboxai import inbox
from inboxai.config import Settings, Signature
from inboxai.models import ReplyClassification
from inboxai.store import SendStore
from inboxai.templates import TemplateStore, set_template_store
from inboxai.tools.gmail import Email


def _reply_email(thread_id="thr-1", sender="Jane <jane@acme.com>"):
    return Email(
        id="r1",
        sender=sender,
        subject="Re: Application - Backend Intern",
        content="We'd like to invite you to interview next week.",
        date="d",
        thread_id=thread_id,
    )


def test_triage_links_reply_to_application_by_thread():
    store = SendStore(":memory:")
    sid = store.record_send(
        company="Acme",
        role="Backend Intern",
        recipient="jane@acme.com",
        status="sent",
        gmail_thread_id="thr-1",
        sent_at="2026-06-10T00:00:00+00:00",
    )

    def fake_search(q, n):
        return [_reply_email()]

    def fake_classify(body, subject, sender, llm=None):
        return ReplyClassification(category="interview", summary="Interview invite")

    result = inbox.triage_replies(store=store, search_fn=fake_search, classify_fn=fake_classify)
    assert result["linked"] == 1
    assert result["actionable_count"] == 1
    assert store.get_send(sid)["reply_category"] == "interview"


def test_triage_links_by_sender_when_no_thread():
    store = SendStore(":memory:")
    store.record_send(company="Acme", recipient="jane@acme.com", status="sent")

    def fake_search(q, n):
        return [_reply_email(thread_id="other-thread")]

    def fake_classify(body, subject, sender, llm=None):
        return ReplyClassification(category="rejection")

    result = inbox.triage_replies(store=store, search_fn=fake_search, classify_fn=fake_classify)
    assert result["linked"] == 1
    assert result["actionable_count"] == 0  # rejection isn't actionable


def test_triage_ignores_unrelated_mail():
    store = SendStore(":memory:")

    def fake_search(q, n):
        return [_reply_email(thread_id="x", sender="random@nowhere.com")]

    result = inbox.triage_replies(
        store=store,
        search_fn=fake_search,
        classify_fn=lambda **k: ReplyClassification(category="other"),
    )
    assert result["linked"] == 0


def test_search_email_returns_dicts():
    def fake_search(q, n):
        return [_reply_email()]

    out = inbox.search_email("from:jane@acme.com", search_fn=fake_search)
    assert out[0]["sender"].startswith("Jane")
    assert "snippet" in out[0]


# --------------------------------------------------------------- followups
def _settings(tmp_path):
    return Settings(
        data_dir=str(tmp_path),
        signature=Signature(name="Yug"),
        followup_after_days=5,
        max_followups=1,
    )


def test_process_followups_sends_one_nudge(tmp_path):
    set_template_store(TemplateStore())
    store = SendStore(":memory:")
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    sid = store.record_send(
        company="Acme",
        role="Backend Intern",
        recipient="jobs@acme.com",
        status="sent",
        gmail_thread_id="thr-1",
        sent_at=old,
    )
    sent = []

    def fake_send(**kwargs):
        sent.append(kwargs)
        return {"message_id": "fu-1", "thread_id": "thr-1"}

    result = inbox.process_followups(store=store, settings=_settings(tmp_path), send_fn=fake_send)
    assert result["followups_sent"] == 1
    assert sent[0]["thread_id"] == "thr-1"
    assert "Yug" in sent[0]["body_text"]
    # Follow-up count incremented -> won't nudge again (cap=1).
    assert store.get_send(sid)["followup_count"] == 1
    again = inbox.process_followups(store=store, settings=_settings(tmp_path), send_fn=fake_send)
    assert again["followups_sent"] == 0
    set_template_store(None)


def test_process_followups_dry_run(tmp_path):
    set_template_store(TemplateStore())
    store = SendStore(":memory:")
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    store.record_send(
        company="Acme", role="Eng", recipient="jobs@acme.com", status="sent", sent_at=old
    )

    result = inbox.process_followups(
        store=store, settings=_settings(tmp_path), send_fn=lambda **k: {}, dry_run=True
    )
    assert result["dry_run"] is True
    assert result["results"][0]["status"] == "dry_run"
    assert "preview" in result["results"][0]
    set_template_store(None)


def test_process_followups_never_nudges_after_reply(tmp_path):
    set_template_store(TemplateStore())
    store = SendStore(":memory:")
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    sid = store.record_send(company="Acme", recipient="jobs@acme.com", status="sent", sent_at=old)
    store.record_reply(sid, "interview")

    result = inbox.process_followups(
        store=store, settings=_settings(tmp_path), send_fn=lambda **k: {}
    )
    assert result["candidates"] == 0
    set_template_store(None)
