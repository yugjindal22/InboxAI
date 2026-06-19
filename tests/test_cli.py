"""Smoke tests for the new CLI handlers (job-application engine)."""

from datetime import datetime, timedelta, timezone

from inboxai import main
from inboxai.config import Settings, Signature, set_settings
from inboxai.store import SendStore, set_store
from inboxai.templates import TemplateStore, set_template_store


def test_show_applications(capsys):
    store = SendStore(":memory:")
    store.record_send(company="Acme", role="Intern", recipient="jobs@acme.com", status="sent")
    set_store(store)
    try:
        main.show_applications()
        out = capsys.readouterr().out
        assert "Application tracker" in out
        assert "Acme" in out
    finally:
        set_store(None)  # type: ignore[arg-type]


def test_run_followups_dry_run(capsys, tmp_path):
    store = SendStore(":memory:")
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    store.record_send(
        company="Acme", role="Intern", recipient="jobs@acme.com", status="sent", sent_at=old
    )
    set_store(store)
    set_settings(Settings(data_dir=str(tmp_path), signature=Signature(name="Yug")))
    set_template_store(TemplateStore())
    try:
        main.run_followups(dry_run=True)
        out = capsys.readouterr().out
        assert "DRY RUN" in out
        assert "Acme" in out
    finally:
        set_store(None)  # type: ignore[arg-type]
        set_settings(None)  # type: ignore[arg-type]
        set_template_store(None)
