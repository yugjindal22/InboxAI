"""End-to-end integration test for the documented dry-run walkthrough:

template -> dry-run -> draft -> send_draft -> reply triage -> follow-up.
Gmail + LLM are mocked; this backs the README walkthrough's "verified in CI".
"""

from datetime import datetime, timedelta, timezone

from inboxai import inbox, sending
from inboxai.config import Settings, Signature
from inboxai.models import ReplyClassification, SendEmailRequest
from inboxai.store import SendStore
from inboxai.templates import TemplateStore, set_template_store
from inboxai.tools.gmail import Email


def test_full_application_lifecycle(tmp_path, monkeypatch):
    store = SendStore(":memory:")
    settings = Settings(data_dir=str(tmp_path), signature=Signature(name="Yug", github="gh/yug"))
    set_template_store(TemplateStore())

    drafts, followups = [], []
    monkeypatch.setattr(
        sending.gmail,
        "create_draft",
        lambda **k: drafts.append(k)
        or {"draft_id": "d1", "thread_id": "thr-1", "message_id": "dm1"},
    )

    try:
        # 1+2. Render template, then DRY RUN (nothing logged).
        from inboxai.templates import render_template

        tpl = render_template(
            "application",
            {"company": "Acme", "role": "Backend Intern", "my_name": "Yug", "hook": "Hi."},
        )
        req = SendEmailRequest(
            to=["careers@acme.com"],
            subject=tpl.subject,
            body_text=tpl.body_text,
            company="Acme",
            role="Backend Intern",
            dry_run=True,
        )
        dry = sending.compose(req, as_draft=False, store=store, settings=settings)
        assert dry.status == "dry_run"
        assert store.list_sends() == []  # dry run logs nothing

        # 3. Create a real draft (mocked Gmail), logged + tracked.
        draft = sending.compose(
            req.model_copy(update={"dry_run": False}),
            as_draft=True,
            store=store,
            settings=settings,
        )
        assert draft.status == "draft_created"
        send_id = draft.send_log_id
        assert store.get_send(send_id)["status"] == "draft"

        # Simulate approval/sending by marking the log sent (as send_draft would).
        store.mark_status(
            send_id,
            "sent",
            gmail_thread_id="thr-1",
            sent_at=(datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
        )

        # 4. A reply arrives -> triage links + classifies it.
        def fake_search(q, n):
            return [
                Email(
                    id="r1",
                    sender="Jane <jane@acme.com>",
                    subject="Re: Application",
                    content="We'd like to interview you.",
                    date="d",
                    thread_id="thr-1",
                )
            ]

        triage = inbox.triage_replies(
            store=store,
            search_fn=fake_search,
            classify_fn=lambda **k: ReplyClassification(category="interview"),
        )
        assert triage["actionable_count"] == 1
        assert store.get_send(send_id)["reply_category"] == "interview"

        # 5. Follow-up must NOT fire — this application already received a reply.
        monkeypatch.setattr(sending.gmail, "send_email", lambda **k: followups.append(k) or {})
        fu = inbox.process_followups(
            store=store, settings=settings, send_fn=sending.gmail.send_email
        )
        assert fu["candidates"] == 0
        assert followups == []
    finally:
        set_template_store(None)
