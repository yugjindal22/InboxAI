"""Tests for the sending service: signature, dedup, logging, dry_run."""

import pytest

from inboxai import sending
from inboxai.config import Settings, Signature
from inboxai.models import SendEmailRequest
from inboxai.store import SendStore


@pytest.fixture
def settings(tmp_path):
    return Settings(
        data_dir=str(tmp_path),
        signature=Signature(name="Yug Jindal", email="yug@example.com", github="github.com/yug"),
    )


@pytest.fixture
def store():
    return SendStore(":memory:")


@pytest.fixture
def captured_gmail(monkeypatch):
    calls = {"send": [], "draft": []}

    def fake_send(**kwargs):
        calls["send"].append(kwargs)
        return {"message_id": "sent-1", "thread_id": "thr-1", "status": "sent"}

    def fake_draft(**kwargs):
        calls["draft"].append(kwargs)
        return {"draft_id": "draft-1", "message_id": "dm-1", "thread_id": "thr-1"}

    monkeypatch.setattr(sending.gmail, "send_email", fake_send)
    monkeypatch.setattr(sending.gmail, "create_draft", fake_draft)
    return calls


def _req(**kw):
    base = dict(
        to=["careers@acme.com"],
        subject="Application - Backend Intern",
        body_text="Hello, please find my resume attached.",
        company="Acme",
        role="Backend Intern",
    )
    base.update(kw)
    return SendEmailRequest(**base)


def test_send_appends_signature_and_logs(settings, store, captured_gmail):
    result = sending.compose(_req(), as_draft=False, store=store, settings=settings)
    assert result.status == "sent"
    assert result.message_id == "sent-1"
    assert result.send_log_id is not None

    # Signature was appended to the body actually sent.
    sent_body = captured_gmail["send"][0]["body_text"]
    assert "Yug Jindal" in sent_body
    assert "github.com/yug" in sent_body

    # Logged as sent.
    row = store.get_send(result.send_log_id)
    assert row["status"] == "sent"
    assert row["company"] == "Acme"


def test_dry_run_renders_without_sending(settings, store, captured_gmail):
    result = sending.compose(_req(dry_run=True), as_draft=False, store=store, settings=settings)
    assert result.status == "dry_run"
    assert result.dry_run is True
    assert "To: careers@acme.com" in result.preview
    assert "Application - Backend Intern" in result.preview
    # Nothing sent, nothing logged.
    assert captured_gmail["send"] == []
    assert store.list_sends() == []


def test_duplicate_is_blocked(settings, store, captured_gmail):
    first = sending.compose(_req(), as_draft=False, store=store, settings=settings)
    assert first.status == "sent"
    second = sending.compose(_req(), as_draft=False, store=store, settings=settings)
    assert second.status == "duplicate"
    assert second.duplicate is True
    # Only the first one actually sent.
    assert len(captured_gmail["send"]) == 1


def test_duplicate_force_overrides(settings, store, captured_gmail):
    sending.compose(_req(), as_draft=False, store=store, settings=settings)
    forced = sending.compose(_req(force=True), as_draft=False, store=store, settings=settings)
    assert forced.status == "sent"
    assert len(captured_gmail["send"]) == 2


def test_create_draft_path(settings, store, captured_gmail):
    result = sending.compose(_req(), as_draft=True, store=store, settings=settings)
    assert result.status == "draft_created"
    assert result.draft_id == "draft-1"
    assert len(captured_gmail["draft"]) == 1
    assert store.get_send(result.send_log_id)["status"] == "draft"


def test_invalid_attachment_errors_and_logs_failed(settings, store, captured_gmail):
    result = sending.compose(
        _req(attachments=["/no/such/file.pdf"]),
        as_draft=False,
        store=store,
        settings=settings,
    )
    assert result.status == "error"
    assert "not found" in result.error.lower()
    assert captured_gmail["send"] == []
    assert store.get_send(result.send_log_id)["status"] == "failed"


def test_valid_attachment_sends(settings, store, captured_gmail, tmp_path):
    f = tmp_path / "resume.pdf"
    f.write_bytes(b"%PDF fake")
    result = sending.compose(
        _req(attachments=[str(f)]), as_draft=False, store=store, settings=settings
    )
    assert result.status == "sent"
    assert captured_gmail["send"][0]["attachments"] == [str(f)]
