"""Tests for templating and LLM-backed target extraction / reply classification."""

from inboxai import intelligence
from inboxai.models import ApplicationTarget, ReplyClassification
from inboxai.templates import TemplateStore, render_string
from tests.conftest import FakeLLM


# ----------------------------------------------------------------- templates
def test_render_string_fills_and_reports_missing():
    text = "Hi {{company}}, I want the {{role}} role. {{hook}}"
    rendered, missing = render_string(text, {"company": "Acme", "role": "Intern"})
    assert "Acme" in rendered and "Intern" in rendered
    assert missing == ["hook"]
    # Unfilled placeholder is left visible.
    assert "{{hook}}" in rendered


def test_template_store_render_builtin():
    store = TemplateStore()
    result = store.render(
        "application",
        {
            "company": "Acme",
            "role": "Backend Intern",
            "my_name": "Yug",
            "hook": "I love distributed systems.",
        },
    )
    assert result.subject == "Application - Backend Intern at Acme"
    assert "Yug" in result.body_text
    assert result.missing_vars == []


def test_template_store_add_and_persist(tmp_path):
    path = str(tmp_path / "templates.json")
    store = TemplateStore(path)
    store.add("custom", "Hello {{company}}", "Body for {{role}}")
    # New store reading the same file sees the custom template.
    reloaded = TemplateStore(path)
    result = reloaded.render("custom", {"company": "Globex", "role": "SRE"})
    assert result.subject == "Hello Globex"
    assert "SRE" in result.body_text


# ------------------------------------------------------------- extraction
def test_extract_application_target_uses_llm():
    target = ApplicationTarget(
        email="careers@acme.com",
        company="Acme",
        role="Backend Engineer",
        subject_requirement="Application - Backend Engineer",
        must_include=["GitHub link"],
    )
    llm = FakeLLM(classification=target)
    result = intelligence.extract_application_target(
        "Email careers@acme.com to apply. Include your GitHub.", llm=llm
    )
    assert result.email == "careers@acme.com"
    assert "GitHub link" in result.must_include


def test_extract_application_target_regex_fallback_when_llm_blank():
    # LLM returns an empty target -> fall back to regex email detection.
    llm = FakeLLM(classification=ApplicationTarget())
    result = intelligence.extract_application_target(
        "Send your resume to jobs@globex.io please.", llm=llm
    )
    assert result.email == "jobs@globex.io"


# --------------------------------------------------------- classification
def test_classify_reply_interview():
    llm = FakeLLM(
        classification=ReplyClassification(
            category="interview", summary="They want to schedule a call"
        )
    )
    result = intelligence.classify_reply("Are you free Tuesday for a call?", llm=llm)
    assert result.category == "interview"


def test_classify_reply_normalizes_unknown_category():
    llm = FakeLLM(classification=ReplyClassification(category="weird_category"))
    result = intelligence.classify_reply("hello", llm=llm)
    assert result.category == "other"
