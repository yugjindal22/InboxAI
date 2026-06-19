"""
Bounce / deliverability detection.

Detects delivery-failure notifications (mailer-daemon, DSNs) and marks the
matching application in the send log as bounced, so the tracker reflects reality
and dedup does not treat a bounced address as a successful application.
"""

import re
from typing import Any, Callable, Dict, List, Optional

from .store import SendStore, get_store

_BOUNCE_SENDERS = ("mailer-daemon", "postmaster", "mail delivery subsystem")
_BOUNCE_SUBJECTS = (
    "delivery status notification",
    "undeliverable",
    "undelivered mail returned",
    "mail delivery failed",
    "returned mail",
    "failure notice",
    "delivery failure",
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def is_bounce(sender: str, subject: str) -> bool:
    """Heuristically decide whether a message is a bounce/DSN."""
    s = (sender or "").lower()
    subj = (subject or "").lower()
    if any(tok in s for tok in _BOUNCE_SENDERS):
        return True
    return any(tok in subj for tok in _BOUNCE_SUBJECTS)


def extract_failed_recipients(body: str) -> List[str]:
    """Pull candidate failed-recipient addresses out of a bounce body."""
    found = _EMAIL_RE.findall(body or "")
    # De-dup while preserving order; drop the daemon's own address noise.
    seen: List[str] = []
    for addr in found:
        low = addr.lower()
        if low in [s.lower() for s in seen]:
            continue
        if any(tok in low for tok in ("mailer-daemon", "postmaster")):
            continue
        seen.append(addr)
    return seen


def process_bounces(
    *,
    store: Optional[SendStore] = None,
    search_fn: Optional[Callable[[str, int], List[Any]]] = None,
    query: str = 'newer_than:7d (from:mailer-daemon OR subject:"Delivery Status Notification")',
    max_results: int = 25,
) -> Dict[str, Any]:
    """Scan recent bounce messages and mark matching sends as bounced.

    Args:
        store: Send log store (defaults to process store).
        search_fn: ``(query, max_results) -> List[Email]`` (defaults to Gmail).
        query: Gmail search query for bounce messages.
        max_results: Max bounce messages to inspect.

    Returns:
        Summary dict: messages scanned and which send rows were marked bounced.
    """
    store = store or get_store()
    if search_fn is None:
        from .tools.gmail import search_emails

        search_fn = search_emails

    messages = search_fn(query, max_results)
    marked: List[Dict[str, Any]] = []

    for msg in messages:
        if not is_bounce(getattr(msg, "sender", ""), getattr(msg, "subject", "")):
            continue
        for recipient in extract_failed_recipients(getattr(msg, "content", "")):
            for send in store.find_applied(email=recipient):
                if send.get("status") in ("sent", "queued", "draft"):
                    store.mark_status(
                        send["id"], "bounced", error=f"Bounce detected for {recipient}"
                    )
                    marked.append(
                        {
                            "send_log_id": send["id"],
                            "recipient": recipient,
                            "company": send.get("company", ""),
                        }
                    )

    return {
        "status": "ok",
        "scanned": len(messages),
        "bounced_marked": len(marked),
        "details": marked,
    }
