"""Tests for the MCP server tool wrappers (the 4 existing tools must not regress)."""

import asyncio

import pytest

from inboxai import graph as graph_mod
from inboxai import mcp_server, sending
from inboxai.config import Settings, Signature, set_settings
from inboxai.store import SendStore, set_store


def _call(tool):
    """Return the underlying callable for a FastMCP-registered tool."""
    return getattr(tool, "fn", tool)


@pytest.fixture
def isolated_state(tmp_path, monkeypatch):
    """Fresh in-memory store + settings + faked Gmail send/draft."""
    set_store(SendStore(":memory:"))
    set_settings(Settings(data_dir=str(tmp_path), signature=Signature(name="Yug")))
    monkeypatch.setattr(
        sending.gmail, "send_email", lambda **k: {"message_id": "m1", "thread_id": "t1"}
    )
    monkeypatch.setattr(
        sending.gmail, "create_draft", lambda **k: {"draft_id": "d1", "thread_id": "t1"}
    )
    monkeypatch.setattr(
        sending.gmail, "send_draft", lambda draft_id: {"message_id": "m2", "thread_id": "t1"}
    )
    yield
    set_store(None)  # type: ignore[arg-type]
    set_settings(None)  # type: ignore[arg-type]


def test_four_existing_tools_registered():
    tools = asyncio.get_event_loop().run_until_complete(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    assert {
        "summarise_emails_mcp",
        "reply_to_email_mcp",
        "get_email_suggestions",
        "process_inbox_full",
    }.issubset(names)


def test_summarise_tool_passes_time_window(monkeypatch):
    captured = {}

    def fake_process(time_window):
        captured["tw"] = time_window
        return "SUMMARY OUTPUT"

    monkeypatch.setattr(graph_mod, "process_inbox", fake_process)
    result = _call(mcp_server.summarise_emails_mcp)("7d")
    assert captured["tw"] == "7d"
    assert "SUMMARY OUTPUT" in result


def test_process_inbox_full_tool(monkeypatch):
    monkeypatch.setattr(graph_mod, "process_inbox", lambda tw: f"done {tw}")
    # process_inbox_full imports process_inbox at module load; patch that ref too.
    monkeypatch.setattr(mcp_server, "process_inbox", lambda tw: f"done {tw}")
    result = _call(mcp_server.process_inbox_full)("24h")
    assert "done 24h" in result


def test_sending_tools_registered():
    tools = asyncio.get_event_loop().run_until_complete(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    assert {"send_email", "create_draft", "send_draft"}.issubset(names)


def test_send_email_tool_dry_run(isolated_state):
    result = _call(mcp_server.send_email)(
        to=["careers@acme.com"],
        subject="Application - Intern",
        body_text="Hello",
        company="Acme",
        role="Intern",
        dry_run=True,
    )
    assert result["status"] == "dry_run"
    assert "careers@acme.com" in result["preview"]


def test_send_email_tool_sends_and_dedups(isolated_state):
    first = _call(mcp_server.send_email)(
        to=["careers@acme.com"], subject="App", body_text="Hi", company="Acme", role="Intern"
    )
    assert first["status"] == "sent"
    assert first["message_id"] == "m1"
    # Second identical application is blocked.
    second = _call(mcp_server.send_email)(
        to=["careers@acme.com"], subject="App", body_text="Hi", company="Acme", role="Intern"
    )
    assert second["status"] == "duplicate"


def test_create_and_send_draft_tools(isolated_state):
    created = _call(mcp_server.create_draft)(
        to=["careers@acme.com"], subject="App", body_text="Hi", company="Acme", role="Intern"
    )
    assert created["status"] == "draft_created"
    assert created["draft_id"] == "d1"

    sent = _call(mcp_server.send_draft)(
        draft_id=created["draft_id"], send_log_id=created["send_log_id"]
    )
    assert sent["status"] == "sent"


def test_all_engine_tools_registered():
    tools = asyncio.get_event_loop().run_until_complete(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    assert {
        # existing
        "summarise_emails_mcp",
        "reply_to_email_mcp",
        "get_email_suggestions",
        "process_inbox_full",
        # sending
        "send_email",
        "create_draft",
        "send_draft",
        # state/safety
        "enqueue_send",
        "process_due_sends",
        "process_bounces",
        "check_duplicate",
        "list_applications",
        # composition
        "render_template",
        "list_templates",
        "add_template",
        "extract_application_target",
        "get_signature",
        # inbox intelligence
        "search_email",
        "triage_replies",
        "process_followups",
    }.issubset(names)


def test_render_template_tool():
    result = _call(mcp_server.render_template)(
        "application",
        {"company": "Acme", "role": "Intern", "my_name": "Yug", "hook": "I ship fast."},
    )
    assert result["subject"] == "Application - Intern at Acme"
    assert result["missing_vars"] == []


def test_extract_application_target_tool(monkeypatch):
    from inboxai.models import ApplicationTarget

    monkeypatch.setattr(
        mcp_server.intelligence,
        "extract_application_target",
        lambda text: ApplicationTarget(email="careers@acme.com", company="Acme"),
    )
    result = _call(mcp_server.extract_application_target)("apply to careers@acme.com")
    assert result["email"] == "careers@acme.com"
