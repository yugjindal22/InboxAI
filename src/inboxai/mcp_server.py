"""
InboxAI MCP Server
Model Context Protocol server for InboxAI email management functions.
Provides email summarization and reply capabilities for AI assistants.
"""

from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP

from . import bounce, inbox, intelligence, queue, sending, templates
from .config import get_settings
from .graph import process_inbox
from .models import SendEmailRequest
from .store import get_store, now_iso
from .tools import gmail
from .tools.reply_email import reply_to_email_mcp as _reply_to_email_mcp

# Initialize MCP server
mcp = FastMCP("InboxAI")


@mcp.tool()
def summarise_emails_mcp(time_window: str = "24h") -> str:
    """
    Fetch and classify unread emails into categories, then provide summaries.

    Args:
        time_window: Time window to fetch emails from (e.g., "24h", "7d", "12h")

    Returns:
        Formatted markdown string with email summaries by category
    """
    try:
        # Use the same process_inbox function that main.py uses
        from .graph import process_inbox

        result = process_inbox(time_window)
        return result

    except Exception as e:
        return f"Error in summarise_emails_mcp: {str(e)}"


@mcp.tool()
def reply_to_email_mcp(
    email_id: str, reply_text: str = "", auto_generate: bool = False, tone: str = "professional"
) -> str:
    """
    Send a reply to the specified email.

    Args:
        email_id: ID of the email to reply to
        reply_text: Text content of the reply (optional if auto_generate=True)
        auto_generate: Whether to auto-generate the reply using AI
        tone: Tone for auto-generated replies ("professional", "casual", "friendly", "formal")

    Returns:
        Success message or error description
    """
    try:
        # Use the existing MCP function
        result = _reply_to_email_mcp(
            email_id=email_id, reply_text=reply_text, auto_generate=auto_generate, tone=tone
        )

        if result.get("status") == "success":
            return f"Reply sent successfully to {email_id}!"
        else:
            return f"Failed to send reply: {result.get('error', 'Unknown error')}"

    except Exception as e:
        return f"Error in reply_to_email_mcp: {str(e)}"


@mcp.tool()
def get_email_suggestions(email_id: str, num_suggestions: int = 3) -> str:
    """
    Generate multiple reply suggestions for an email.

    Args:
        email_id: ID of the email to generate suggestions for
        num_suggestions: Number of different reply options to generate (default: 3)

    Returns:
        Formatted string with reply suggestions
    """
    try:
        from .tools.reply_email import draft_reply_suggestions

        suggestions = draft_reply_suggestions(email_id, num_suggestions)

        if suggestions.get("suggestions"):
            result = f"Reply suggestions for email {email_id}:\n\n"
            for suggestion in suggestions["suggestions"]:
                result += (
                    f"**Option {suggestion['option']} ({suggestion['tone'].title()} tone):**\n"
                )
                result += f"{suggestion['reply_text']}\n"
                result += f"*Word count: {suggestion['word_count']}*\n\n"
            return result
        else:
            return f"No suggestions could be generated for email {email_id}"

    except Exception as e:
        return f"Error generating suggestions: {str(e)}"


@mcp.tool()
def process_inbox_full(time_window: str = "24h") -> str:
    """
    Run the complete InboxAI workflow using LangGraph.

    Args:
        time_window: Time window to process emails from (e.g., "24h", "7d")

    Returns:
        Complete formatted email processing results
    """
    try:
        result = process_inbox(time_window)
        return result

    except Exception as e:
        return f"Error running full inbox processing: {str(e)}"


# =====================================================================
# JOB APPLICATION ENGINE — sending core
# =====================================================================


@mcp.tool()
def send_email(
    to: List[str],
    subject: str,
    body_text: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    company: str = "",
    role: str = "",
    template_id: str = "",
    add_signature: bool = True,
    dry_run: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    """
    Compose and SEND a brand-new email (e.g. a job application) with optional
    attachments. This actually sends — for the safe batch-review flow use
    ``create_draft`` instead.

    Every send is recorded in the application tracker and de-duplicated: if you
    have already applied to the same company+role (or emailed the same address)
    it is blocked unless ``force=True``.

    Args:
        to: Recipient email addresses.
        subject: Subject line.
        body_text: Plain-text body (signature auto-appended unless disabled).
        cc / bcc: Optional CC / BCC recipients.
        body_html: Optional HTML alternative body.
        attachments: Absolute local file paths to attach (resume, etc.).
        company / role: Tracked in the send log and used for dedup.
        template_id: Template id used, recorded in the log.
        add_signature: Append the configured signature (default True).
        dry_run: Render the full message WITHOUT sending or logging.
        force: Send even if a duplicate application is detected.

    Returns:
        SendResult dict (status, message_id, thread_id, send_log_id, preview...).
    """
    req = SendEmailRequest(
        to=to,
        subject=subject,
        body_text=body_text,
        cc=cc or [],
        bcc=bcc or [],
        body_html=body_html,
        attachments=attachments or [],
        company=company,
        role=role,
        template_id=template_id,
        add_signature=add_signature,
        dry_run=dry_run,
        force=force,
    )
    return sending.compose(req, as_draft=False).model_dump()


@mcp.tool()
def create_draft(
    to: List[str],
    subject: str,
    body_text: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    company: str = "",
    role: str = "",
    template_id: str = "",
    add_signature: bool = True,
    dry_run: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    """
    Compose a new email and save it as a Gmail DRAFT (does not send). This is
    the safe default for the batch-review rollout: create_draft -> you review ->
    send_draft. Same tracking/dedup/attachment rules as ``send_email``.

    Returns:
        SendResult dict including ``draft_id`` and ``send_log_id``.
    """
    req = SendEmailRequest(
        to=to,
        subject=subject,
        body_text=body_text,
        cc=cc or [],
        bcc=bcc or [],
        body_html=body_html,
        attachments=attachments or [],
        company=company,
        role=role,
        template_id=template_id,
        add_signature=add_signature,
        dry_run=dry_run,
        force=force,
    )
    return sending.compose(req, as_draft=True).model_dump()


@mcp.tool()
def send_draft(draft_id: str, send_log_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Send a previously created Gmail draft (the approval step of batch-review).

    Args:
        draft_id: The Gmail draft id returned by ``create_draft``.
        send_log_id: The send-log row id to mark as sent (from create_draft).

    Returns:
        Dict with status, message_id, thread_id.
    """
    try:
        result = gmail.send_draft(draft_id)
        store = get_store()
        if send_log_id is not None:
            store.mark_status(
                send_log_id,
                "sent",
                gmail_message_id=result.get("message_id", ""),
                gmail_thread_id=result.get("thread_id", ""),
                sent_at=now_iso(),
            )
        return {
            "status": "sent",
            "message_id": result.get("message_id", ""),
            "thread_id": result.get("thread_id", ""),
            "send_log_id": send_log_id,
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "draft_id": draft_id}


# =====================================================================
# JOB APPLICATION ENGINE — state, safety, queue, tracker
# =====================================================================


@mcp.tool()
def enqueue_send(
    to: List[str],
    subject: str,
    body_text: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    company: str = "",
    role: str = "",
    template_id: str = "",
    add_signature: bool = True,
    force: bool = False,
) -> Dict[str, Any]:
    """
    Queue an application email for throttled, spaced-out sending instead of
    sending immediately. An external scheduler then calls ``process_due_sends``
    to release queued items without bursting.

    Returns:
        Dict with queue_item_id and the scheduled due_at timestamp.
    """
    req = SendEmailRequest(
        to=to,
        subject=subject,
        body_text=body_text,
        cc=cc or [],
        bcc=bcc or [],
        body_html=body_html,
        attachments=attachments or [],
        company=company,
        role=role,
        template_id=template_id,
        add_signature=add_signature,
        force=force,
    )
    return queue.enqueue_send(req)


@mcp.tool()
def process_due_sends(limit: int = 25) -> Dict[str, Any]:
    """
    Release queued sends that are now due, honoring the per-hour rate limit and
    the optional send window. Designed to be called on a schedule (e.g. a Cowork
    scheduled task). Never bursts.

    Returns:
        Summary dict: processed, sent, rate_limited, pending_remaining, results.
    """
    return queue.process_due_sends(limit=limit)


@mcp.tool()
def process_bounces() -> Dict[str, Any]:
    """
    Scan recent delivery-failure notifications (bounces / DSNs) and mark the
    matching applications in the send log as ``bounced``.

    Returns:
        Summary dict: scanned, bounced_marked, details.
    """
    return bounce.process_bounces()


@mcp.tool()
def check_duplicate(company: str = "", role: str = "", email: str = "") -> Dict[str, Any]:
    """
    Check whether you have already applied (company+role or recipient email)
    before composing a new application.

    Returns:
        Dict with ``already_applied`` (bool) and any matching prior sends.
    """
    matches = get_store().find_applied(
        company=company or None, role=role or None, email=email or None
    )
    return {
        "already_applied": len(matches) > 0,
        "matches": [
            {
                "send_log_id": m["id"],
                "company": m["company"],
                "role": m["role"],
                "recipient": m["recipient"],
                "status": m["status"],
                "sent_at": m["sent_at"],
            }
            for m in matches
        ],
    }


@mcp.tool()
def list_applications(status: str = "") -> Dict[str, Any]:
    """
    Return the application tracker: every recorded send/draft with its status,
    company, role, attachment, reply classification and follow-up count.

    Args:
        status: Optional filter (draft | queued | sent | failed | bounced).

    Returns:
        Dict with the list of tracked applications.
    """
    rows = get_store().list_sends(status=status or None)
    return {"count": len(rows), "applications": rows}


# =====================================================================
# JOB APPLICATION ENGINE — composition
# =====================================================================


@mcp.tool()
def render_template(template_id: str, variables: Dict[str, str]) -> Dict[str, Any]:
    """
    Render a subject/body template with variables (e.g. {{company}}, {{role}},
    {{my_name}}, {{hook}}). Use the result as the subject/body_text for
    ``send_email`` or ``create_draft``.

    Returns:
        Dict with template_id, subject, body_text, and any missing_vars.
    """
    try:
        return templates.render_template(template_id, variables).model_dump()
    except KeyError as e:
        return {"error": str(e), "available": templates.get_template_store().list_ids()}


@mcp.tool()
def list_templates() -> Dict[str, Any]:
    """List the available template ids (built-in + your custom templates)."""
    return {"templates": templates.get_template_store().list_ids()}


@mcp.tool()
def add_template(template_id: str, subject: str, body: str) -> Dict[str, Any]:
    """Create/overwrite a custom template (persisted to data/templates.json)."""
    templates.get_template_store().add(template_id, subject, body)
    return {"status": "saved", "template_id": template_id}


@mcp.tool()
def extract_application_target(text: str) -> Dict[str, Any]:
    """
    Parse a pasted LinkedIn post / job description and extract how to apply:
    the application email, company, role, any required subject line, and any
    stated requirements (e.g. "include your GitHub").

    Returns:
        ApplicationTarget dict (email, company, role, subject_requirement,
        must_include, notes).
    """
    return intelligence.extract_application_target(text).model_dump()


@mcp.tool()
def get_signature() -> Dict[str, Any]:
    """Return the configured signature (auto-appended to composed emails)."""
    sig = get_settings().signature
    return {
        "name": sig.name,
        "email": sig.email,
        "phone": sig.phone,
        "portfolio": sig.portfolio,
        "github": sig.github,
        "rendered": sig.render(),
    }


# =====================================================================
# JOB APPLICATION ENGINE — inbox intelligence
# =====================================================================


@mcp.tool()
def search_email(query: str, max_results: int = 25) -> Dict[str, Any]:
    """
    Find threads by sender / company / keyword using a Gmail search query.

    Returns:
        Dict with matching messages (sender, subject, snippet, ids).
    """
    return {"results": inbox.search_email(query, max_results=max_results)}


@mcp.tool()
def triage_replies(query: str = "newer_than:14d in:inbox", max_results: int = 25) -> Dict[str, Any]:
    """
    Find recent replies, classify them (interview | rejection |
    request_more_info | recruiter_outreach | auto_ack | other), link each to the
    originating application in the send log, and surface the actionable ones.

    Returns:
        Summary dict: scanned, linked, actionable_count, triaged[].
    """
    return inbox.triage_replies(query=query, max_results=max_results)


@mcp.tool()
def process_followups(dry_run: bool = False) -> Dict[str, Any]:
    """
    Send ONE polite, in-thread follow-up for each application with no reply after
    the configured number of days, capped per the follow-up policy. Never nudges
    an application that already received a reply. Use ``dry_run=True`` to preview.

    Returns:
        Summary dict: candidates, followups_sent, results[].
    """
    return inbox.process_followups(dry_run=dry_run)


# Server startup function
def main():
    """Start the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
