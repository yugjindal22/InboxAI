"""
Sending service layer.

Wraps the Gmail compose/draft primitives with the cross-cutting concerns every
send-capable tool needs: signature appending, attachment validation, duplicate
detection against the send log, persistent logging, and ``dry_run`` rendering.

This is the single code path used by both the MCP tools and the send queue, so
all sends are tracked and deduplicated consistently.
"""

from typing import List, Optional

from .config import Settings, get_settings
from .models import SendEmailRequest, SendResult
from .store import SendStore, get_store, now_iso
from .tools import gmail


def render_preview(req: SendEmailRequest, body_text: str) -> str:
    """Render a human-readable preview of the full outgoing message."""
    lines = [
        f"To: {', '.join(req.to)}",
    ]
    if req.cc:
        lines.append(f"Cc: {', '.join(req.cc)}")
    if req.bcc:
        lines.append(f"Bcc: {', '.join(req.bcc)}")
    lines.append(f"Subject: {req.subject}")
    if req.attachments:
        lines.append(f"Attachments: {', '.join(req.attachments)}")
    lines.append("")
    lines.append(body_text)
    if req.body_html:
        lines.append("")
        lines.append("[HTML alternative present]")
    return "\n".join(lines)


def _apply_signature(body_text: str, settings: Settings, add_signature: bool) -> str:
    if not add_signature:
        return body_text
    sig = settings.signature.render()
    if not sig:
        return body_text
    if sig in body_text:
        return body_text
    return f"{body_text.rstrip()}\n\n{sig}"


def _validate_attachments(paths: List[str]) -> List[str]:
    """Return a list of human-readable validation errors (empty if all valid)."""
    errors: List[str] = []
    for path in paths:
        try:
            gmail.validate_attachment(path)
        except gmail.AttachmentError as exc:
            errors.append(str(exc))
    return errors


def compose(
    req: SendEmailRequest,
    *,
    as_draft: bool,
    store: Optional[SendStore] = None,
    settings: Optional[Settings] = None,
    thread_id: Optional[str] = None,
) -> SendResult:
    """Compose and either send or draft an email, honoring all safety rules.

    Args:
        req: The send request.
        as_draft: If True, create a Gmail draft instead of sending.
        store: Send log store (defaults to the process store).
        settings: Settings (defaults to the process settings).
        thread_id: Optional thread to attach to (used by follow-ups).
    """
    settings = settings or get_settings()
    store = store or get_store()

    body_text = _apply_signature(req.body_text, settings, req.add_signature)
    recipient = req.to[0] if req.to else ""

    # Validate attachments up front so dry-runs surface problems too.
    warnings = _validate_attachments(req.attachments)

    # Duplicate detection — block by default, allow override with force.
    duplicates = store.find_applied(
        company=req.company or None,
        role=req.role or None,
        email=recipient or None,
    )
    if duplicates and not req.force:
        prior = duplicates[0]
        return SendResult(
            status="duplicate",
            recipient=recipient,
            subject=req.subject,
            duplicate=True,
            send_log_id=prior.get("id"),
            warnings=warnings
            + [
                f"Already applied (send #{prior.get('id')}, status "
                f"'{prior.get('status')}', recipient '{prior.get('recipient')}'). "
                "Pass force=true to send anyway."
            ],
        )

    preview = render_preview(req, body_text)

    # dry_run: render everything, touch nothing.
    if req.dry_run:
        return SendResult(
            status="dry_run",
            recipient=recipient,
            subject=req.subject,
            dry_run=True,
            preview=preview,
            warnings=warnings,
        )

    # Hard-stop on invalid attachments for a real send.
    invalid = warnings
    if invalid:
        log_id = store.record_send(
            recipient=recipient,
            subject=req.subject,
            company=req.company,
            role=req.role,
            template_id=req.template_id,
            attachments=req.attachments,
            status="failed",
        )
        store.update_send(log_id, error="; ".join(invalid))
        return SendResult(
            status="error",
            recipient=recipient,
            subject=req.subject,
            send_log_id=log_id,
            error="; ".join(invalid),
            warnings=invalid,
        )

    try:
        if as_draft:
            result = gmail.create_draft(
                to=req.to,
                subject=req.subject,
                body_text=body_text,
                body_html=req.body_html,
                attachments=req.attachments,
                cc=req.cc,
                bcc=req.bcc,
                thread_id=thread_id,
            )
            log_id = store.record_send(
                recipient=recipient,
                subject=req.subject,
                company=req.company,
                role=req.role,
                template_id=req.template_id,
                attachments=req.attachments,
                status="draft",
                draft_id=result.get("draft_id", ""),
                gmail_message_id=result.get("message_id", ""),
                gmail_thread_id=result.get("thread_id", ""),
            )
            return SendResult(
                status="draft_created",
                recipient=recipient,
                subject=req.subject,
                draft_id=result.get("draft_id", ""),
                thread_id=result.get("thread_id", ""),
                send_log_id=log_id,
                preview=preview,
                warnings=warnings,
            )

        result = gmail.send_email(
            to=req.to,
            subject=req.subject,
            body_text=body_text,
            body_html=req.body_html,
            attachments=req.attachments,
            cc=req.cc,
            bcc=req.bcc,
            thread_id=thread_id,
        )
        log_id = store.record_send(
            recipient=recipient,
            subject=req.subject,
            company=req.company,
            role=req.role,
            template_id=req.template_id,
            attachments=req.attachments,
            status="sent",
            gmail_message_id=result.get("message_id", ""),
            gmail_thread_id=result.get("thread_id", ""),
            sent_at=now_iso(),
        )
        return SendResult(
            status="sent",
            recipient=recipient,
            subject=req.subject,
            message_id=result.get("message_id", ""),
            thread_id=result.get("thread_id", ""),
            send_log_id=log_id,
            preview=preview,
            warnings=warnings,
        )
    except Exception as exc:  # network / API failure
        log_id = store.record_send(
            recipient=recipient,
            subject=req.subject,
            company=req.company,
            role=req.role,
            template_id=req.template_id,
            attachments=req.attachments,
            status="failed",
        )
        store.update_send(log_id, error=str(exc))
        return SendResult(
            status="error",
            recipient=recipient,
            subject=req.subject,
            send_log_id=log_id,
            error=str(exc),
            warnings=warnings,
        )
