"""
Job-application-aware inbox intelligence.

* ``triage_replies`` — find recent replies, classify them
  (interview / rejection / request_more_info / recruiter_outreach / auto_ack /
  other), link each to the originating application in the send log, and surface
  the actionable ones.
* ``process_followups`` — send ONE polite, in-thread nudge for applications with
  no reply after N days, capped and tracked; never nudges after a reply.
* ``search_email`` — find threads by sender / company / keyword.
"""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from .config import Settings, get_settings
from .intelligence import classify_reply
from .store import SendStore, get_store, now_iso
from .templates import get_template_store


def search_email(query: str, max_results: int = 25, search_fn=None) -> List[Dict[str, Any]]:
    """Search mail and return lightweight dicts (sender/subject/snippet/ids)."""
    if search_fn is None:
        from .tools.gmail import search_emails

        search_fn = search_emails
    emails = search_fn(query, max_results)
    return [
        {
            "id": e.id,
            "thread_id": e.thread_id,
            "sender": e.sender,
            "subject": e.subject,
            "date": e.date,
            "snippet": (e.content or "")[:200],
        }
        for e in emails
    ]


def triage_replies(
    *,
    store: Optional[SendStore] = None,
    search_fn: Optional[Callable[[str, int], List[Any]]] = None,
    classify_fn: Optional[Callable[..., Any]] = None,
    llm=None,
    query: str = "newer_than:14d in:inbox",
    max_results: int = 25,
) -> Dict[str, Any]:
    """Classify recent replies and link actionable ones to applications."""
    store = store or get_store()
    if search_fn is None:
        from .tools.gmail import search_emails

        search_fn = search_emails
    classify_fn = classify_fn or classify_reply

    emails = search_fn(query, max_results)
    triaged: List[Dict[str, Any]] = []

    for email in emails:
        # Link to an application: prefer thread, fall back to sender address.
        linked = store.find_by_thread(getattr(email, "thread_id", "") or "")
        if not linked:
            sender = getattr(email, "sender", "")
            # Match the bare address inside e.g. "Jane <jane@acme.com>".
            addr = sender.split("<")[-1].strip(">").strip() if "<" in sender else sender
            linked = store.find_applied(email=addr)
        if not linked:
            continue  # not a reply to one of our applications

        classification = classify_fn(
            body=getattr(email, "content", ""),
            subject=getattr(email, "subject", ""),
            sender=getattr(email, "sender", ""),
            llm=llm,
        )
        send = linked[0]
        store.record_reply(send["id"], classification.category)

        triaged.append(
            {
                "email_id": email.id,
                "send_log_id": send["id"],
                "company": send.get("company", ""),
                "role": send.get("role", ""),
                "category": classification.category,
                "summary": classification.summary,
                "suggested_action": classification.suggested_action,
                "actionable": classification.category
                in ("interview", "request_more_info", "recruiter_outreach"),
            }
        )

    actionable = [t for t in triaged if t["actionable"]]
    return {
        "status": "ok",
        "scanned": len(emails),
        "linked": len(triaged),
        "actionable_count": len(actionable),
        "triaged": triaged,
    }


def process_followups(
    *,
    store: Optional[SendStore] = None,
    settings: Optional[Settings] = None,
    send_fn: Optional[Callable[..., Dict[str, str]]] = None,
    dry_run: bool = False,
    now: Optional[str] = None,
) -> Dict[str, Any]:
    """Send one polite in-thread nudge per eligible application.

    Eligible = sent, no reply, older than ``followup_after_days``, under the
    ``max_followups`` cap. Never nudges an application that has received a reply.
    """
    store = store or get_store()
    settings = settings or get_settings()
    if send_fn is None:
        from .tools.gmail import send_email as _send

        send_fn = _send

    templates = get_template_store()
    candidates = store.followup_candidates(
        after_days=settings.followup_after_days,
        max_followups=settings.max_followups,
        now=now,
    )

    results: List[Dict[str, Any]] = []
    for send in candidates:
        sent_at = send.get("sent_at") or ""
        sent_date = sent_at[:10]
        rendered = templates.render(
            "followup",
            {
                "company": send.get("company", "") or "there",
                "role": send.get("role", "") or "the role",
                "sent_date": sent_date,
                "my_name": settings.signature.name,
            },
        )
        body = rendered.body_text
        sig = settings.signature.render()
        if sig:
            body = f"{body.rstrip()}\n\n{sig}"

        entry: Dict[str, Any] = {
            "send_log_id": send["id"],
            "company": send.get("company", ""),
            "role": send.get("role", ""),
            "recipient": send.get("recipient", ""),
            "subject": rendered.subject,
        }

        if dry_run:
            entry["status"] = "dry_run"
            entry["preview"] = f"Subject: {rendered.subject}\n\n{body}"
            results.append(entry)
            continue

        try:
            result = send_fn(
                to=[send.get("recipient", "")],
                subject=rendered.subject,
                body_text=body,
                thread_id=send.get("gmail_thread_id") or None,
            )
            new_count = int(send.get("followup_count", 0)) + 1
            store.update_send(send["id"], followup_count=new_count, updated_at=now_iso())
            entry["status"] = "sent"
            entry["message_id"] = result.get("message_id", "")
            entry["followup_count"] = new_count
        except Exception as exc:
            entry["status"] = "error"
            entry["error"] = str(exc)
        results.append(entry)

    return {
        "status": "ok",
        "candidates": len(candidates),
        "followups_sent": len([r for r in results if r.get("status") == "sent"]),
        "dry_run": dry_run,
        "now": (now or datetime.now(timezone.utc).isoformat()),
        "results": results,
    }
