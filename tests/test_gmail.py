"""Tests for the Gmail client: threading, MIME composition, attachments, drafts."""

import os

import pytest

from inboxai.tools.gmail import (
    AttachmentError,
    build_mime_message,
    validate_attachment,
)
from tests.conftest import decode_raw_message, make_gmail_message


# ------------------------------------------------------- Part A.3: threading
def test_reply_uses_rfc_message_id_for_threading(gmail_client, fake_service):
    """In-Reply-To / References must use the RFC Message-ID, not the Gmail id."""
    ok = gmail_client.send_reply("m1", "Sure, here is my GitHub.")
    assert ok is True

    assert len(fake_service.sent) == 1
    sent = fake_service.sent[0]
    # Threaded onto the original conversation.
    assert sent["threadId"] == "thread-1"

    msg = decode_raw_message(sent["raw"])
    # The header must be the Message-ID value, NOT the internal "m1".
    assert msg["In-Reply-To"] == "<orig-123@mail.acme.com>"
    assert "<orig-123@mail.acme.com>" in msg["References"]
    assert msg["In-Reply-To"] != "m1"
    assert msg["Subject"].startswith("Re: ")


def test_reply_appends_to_existing_references_chain(gmail_client, fake_service):
    fake_service.messages["m2"] = make_gmail_message(
        "m2",
        message_id_header="<third@mail.acme.com>",
        references="<first@mail> <second@mail>",
    )
    gmail_client.send_reply("m2", "Replying again")
    msg = decode_raw_message(fake_service.sent[0]["raw"])
    refs = msg["References"]
    assert "<first@mail>" in refs and "<second@mail>" in refs
    assert refs.endswith("<third@mail.acme.com>")


def test_reply_subject_not_double_prefixed(gmail_client, fake_service):
    # Original already starts with "Re: " -> should not become "Re: Re: ".
    gmail_client.send_reply("m1", "ok")
    msg = decode_raw_message(fake_service.sent[0]["raw"])
    assert not msg["Subject"].startswith("Re: Re:")


# ---------------------------------------------------------- get_email / parse
def test_get_email_parses_body_and_message_id(gmail_client):
    email = gmail_client.get_email("m1")
    assert email.id == "m1"
    assert "GitHub" in email.content
    assert email.message_id_header == "<orig-123@mail.acme.com>"
    assert email.thread_id == "thread-1"


def test_search_emails(gmail_client, fake_service):
    fake_service.messages["m9"] = make_gmail_message("m9", subject="Interview")
    results = gmail_client.search_emails("from:jane@acme.com")
    assert fake_service.last_query == "from:jane@acme.com"
    assert {e.id for e in results} == {"m1", "m9"}


# ------------------------------------------------ Phase 2: MIME / attachments
def test_build_mime_plain_only():
    msg = build_mime_message(
        to=["careers@company.com"],
        subject="Application - Backend Intern",
        body_text="Hello, please find my resume attached.",
    )
    assert msg["To"] == "careers@company.com"
    assert msg["Subject"] == "Application - Backend Intern"
    # multipart/mixed -> alternative (text + optional html) + attachments
    assert msg.get_content_subtype() == "mixed"


def test_build_mime_with_html_and_cc_bcc():
    msg = build_mime_message(
        to=["a@x.com", "b@x.com"],
        subject="Hi",
        body_text="plain",
        body_html="<p>rich</p>",
        cc=["cc@x.com"],
        bcc=["bcc@x.com"],
    )
    assert msg["To"] == "a@x.com, b@x.com"
    assert msg["Cc"] == "cc@x.com"
    assert msg["Bcc"] == "bcc@x.com"
    as_string = msg.as_string()
    assert "text/plain" in as_string and "text/html" in as_string


def test_build_mime_with_attachment(tmp_path):
    f = tmp_path / "resume.pdf"
    f.write_bytes(b"%PDF-1.4 fake resume bytes")
    msg = build_mime_message(
        to=["careers@company.com"],
        subject="Application",
        body_text="See attached.",
        attachments=[str(f)],
    )
    as_string = msg.as_string()
    assert "Content-Disposition" in as_string
    assert "resume.pdf" in as_string


def test_validate_attachment_missing():
    with pytest.raises(AttachmentError):
        validate_attachment("/no/such/file/here.pdf")


def test_validate_attachment_too_large(tmp_path, monkeypatch):
    f = tmp_path / "big.bin"
    f.write_bytes(b"x")
    monkeypatch.setattr(os.path, "getsize", lambda p: 999 * 1024 * 1024)
    with pytest.raises(AttachmentError):
        validate_attachment(str(f))


def test_validate_attachment_ok(tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("hello")
    abspath, name, mime = validate_attachment(str(f))
    assert name == "doc.txt"
    assert mime == "text/plain"
    assert os.path.isabs(abspath)


# ----------------------------------------------------------- send_email/draft
def test_send_email_returns_ids(gmail_client, fake_service, tmp_path):
    f = tmp_path / "resume.pdf"
    f.write_bytes(b"%PDF fake")
    result = gmail_client.send_email(
        to=["careers@company.com"],
        subject="Application - Intern",
        body_text="Hi, my resume is attached.",
        attachments=[str(f)],
    )
    assert result["status"] == "sent"
    assert result["message_id"] == "sent-msg-id"
    # The attachment made it into the raw payload.
    msg = decode_raw_message(fake_service.sent[0]["raw"])
    assert "resume.pdf" in msg.as_string()


def test_create_and_send_draft(gmail_client, fake_service):
    created = gmail_client.create_draft(
        to=["careers@company.com"],
        subject="Application",
        body_text="Body",
    )
    assert created["draft_id"] == "draft-1"
    assert created["status"] == "draft_created"
    assert len(fake_service.drafts_created) == 1

    sent = gmail_client.send_draft(created["draft_id"])
    assert sent["status"] == "sent"
    assert fake_service.drafts_sent[0]["id"] == "draft-1"
