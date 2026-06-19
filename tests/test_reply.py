"""Tests for reply generation — the core Part A fix is grounding in the body."""

from inboxai.tools import reply_email
from inboxai.tools.reply_email import (
    craft_intelligent_reply,
    draft_reply_suggestions,
    reply_to_email_mcp,
)


def test_craft_reply_is_grounded_in_email_body(fake_llm, sample_email):
    """The fetched email body must appear in the prompt sent to the LLM."""
    reply = craft_intelligent_reply("m1", tone="professional", llm=fake_llm, email=sample_email)
    assert reply == "This is a generated reply."
    # Proof of grounding: the actual body text is in the prompt.
    assert "share your GitHub profile" in fake_llm.last_prompt
    assert "Jane Recruiter" in fake_llm.last_prompt
    # And it is no longer "the id alone".
    assert "Re: Application" in fake_llm.last_prompt


def test_craft_reply_fetches_when_email_not_supplied(monkeypatch, fake_llm, sample_email):
    monkeypatch.setattr(reply_email, "get_email", lambda eid: sample_email)
    reply = craft_intelligent_reply("m1", llm=fake_llm)
    assert "share your GitHub profile" in fake_llm.last_prompt
    assert reply == "This is a generated reply."


def test_draft_reply_suggestions_fetches_once(monkeypatch, fake_llm, sample_email):
    calls = {"n": 0}

    def _get_email(eid):
        calls["n"] += 1
        return sample_email

    monkeypatch.setattr(reply_email, "get_email", _get_email)
    result = draft_reply_suggestions("m1", num_suggestions=3, llm=fake_llm)
    assert result["total_options"] == 3
    # Fetched exactly once and reused across all tone variants.
    assert calls["n"] == 1
    assert {s["tone"] for s in result["suggestions"]} == {
        "professional",
        "friendly",
        "formal",
    }


def test_reply_to_email_mcp_success(monkeypatch, sample_email):
    monkeypatch.setattr(reply_email, "get_email", lambda eid: sample_email)
    monkeypatch.setattr(reply_email, "send_reply", lambda eid, text: True)
    result = reply_to_email_mcp("m1", reply_text="Hello there")
    assert result["status"] == "success"
    assert result["reply_sent"] is True


def test_reply_to_email_mcp_failure(monkeypatch, sample_email):
    monkeypatch.setattr(reply_email, "send_reply", lambda eid, text: False)
    result = reply_to_email_mcp("m1", reply_text="Hello there")
    assert result["status"] == "error"
    assert result["reply_sent"] is False
