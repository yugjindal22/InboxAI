"""Tests for summarization helpers and grounded smart-reply generation."""

from inboxai.tools import summarise_email
from inboxai.tools.gmail import Email
from inboxai.tools.summarise_email import (
    generate_smart_reply,
    summarize_for_reply,
    summarize_informative,
)


def _emails():
    return [
        Email("e1", "a@x.com", "Subject A", "Body A content", "d"),
        Email("e2", "b@x.com", "Subject B", "Body B content", "d"),
    ]


def test_summarize_informative(fake_llm):
    out = summarize_informative(_emails(), llm=fake_llm)
    assert len(out) == 2
    assert all(item["summary"] == "This is a generated reply." for item in out)
    assert out[0]["id"] == "e1"


def test_summarize_for_reply_includes_full_body(fake_llm):
    out = summarize_for_reply(_emails(), llm=fake_llm)
    assert len(out) == 2
    # Full content is passed to the model for reply context.
    assert "Body A content" in fake_llm.invocations[0]


def test_generate_smart_reply_grounded(monkeypatch, fake_llm, sample_email):
    monkeypatch.setattr(summarise_email, "get_email", lambda eid: sample_email, raising=False)
    reply = generate_smart_reply("m1", llm=fake_llm, email=sample_email)
    assert reply == "This is a generated reply."
    assert "share your GitHub profile" in fake_llm.last_prompt
