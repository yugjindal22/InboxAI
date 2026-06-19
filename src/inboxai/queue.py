"""
Rate-limited send queue.

An external scheduler (e.g. a Cowork scheduled task) drives sending by calling
``process_due_sends`` periodically. ``enqueue_send`` schedules a message with
randomized spacing so InboxAI never bursts and does not look like a bot;
``process_due_sends`` releases due items while honoring the per-hour rate limit
and the optional send window.
"""

import random
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from .config import Settings, get_settings
from .models import SendEmailRequest
from .sending import compose
from .store import SendStore, get_store


def _parse(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _within_send_window(dt: datetime, settings: Settings) -> bool:
    """True if dt's local hour falls inside the configured send window."""
    start = settings.send_window_start_hour
    end = settings.send_window_end_hour
    if start is None or end is None:
        return True
    hour = dt.astimezone().hour
    if start <= end:
        return start <= hour < end
    # Wrapping window (e.g. 22:00-06:00).
    return hour >= start or hour < end


def _next_window_open(dt: datetime, settings: Settings) -> datetime:
    """Shift dt forward to the next moment inside the send window."""
    if _within_send_window(dt, settings):
        return dt
    # Advance hour by hour (cheap, bounded by 24 iterations).
    probe = dt
    for _ in range(48):
        probe = probe + timedelta(hours=1)
        probe = probe.replace(minute=0, second=0, microsecond=0)
        if _within_send_window(probe, settings):
            return probe
    return dt


def enqueue_send(
    req: SendEmailRequest,
    *,
    store: Optional[SendStore] = None,
    settings: Optional[Settings] = None,
    rng: Optional[Callable[[int, int], int]] = None,
    now: Optional[str] = None,
) -> Dict[str, Any]:
    """Schedule a send with randomized spacing after the last queued item.

    Args:
        req: The send request to queue.
        store / settings: Defaults to the process instances.
        rng: ``(min, max) -> int`` spacing generator (injectable for tests).
        now: ISO timestamp override (for tests).

    Returns:
        Dict with the queue item id and the computed ``due_at``.
    """
    store = store or get_store()
    settings = settings or get_settings()
    rng = rng or random.randint

    now_dt = _parse(now) if now else datetime.now(timezone.utc)

    # Space after the latest already-pending item so the queue never bursts.
    pending = store.due_queue_items(now="9999-12-31T23:59:59+00:00")
    latest_due = now_dt
    for item in pending:
        due = _parse(item["due_at"])
        if due > latest_due:
            latest_due = due

    spacing = rng(settings.min_spacing_seconds, settings.max_spacing_seconds)
    due_dt = latest_due + timedelta(seconds=spacing)
    due_dt = _next_window_open(due_dt, settings)

    item_id = store.enqueue(req.model_dump(), due_at=due_dt.isoformat())
    return {
        "status": "queued",
        "queue_item_id": item_id,
        "due_at": due_dt.isoformat(),
        "recipient": req.to[0] if req.to else "",
        "subject": req.subject,
    }


def process_due_sends(
    *,
    store: Optional[SendStore] = None,
    settings: Optional[Settings] = None,
    limit: int = 25,
    now: Optional[str] = None,
) -> Dict[str, Any]:
    """Release due queue items, honoring the per-hour rate limit + send window.

    Intended to be called repeatedly by an external scheduler.
    """
    store = store or get_store()
    settings = settings or get_settings()
    now_dt = _parse(now) if now else datetime.now(timezone.utc)

    results: List[Dict[str, Any]] = []
    skipped_window = 0
    rate_limited = 0

    if not _within_send_window(now_dt, settings):
        return {
            "status": "outside_send_window",
            "processed": 0,
            "sent": 0,
            "pending_remaining": store.pending_queue_count(),
            "results": [],
        }

    window_start = (now_dt - timedelta(hours=1)).isoformat()
    sent_last_hour = store.count_sent_since(window_start)

    due = store.due_queue_items(now=now_dt.isoformat())
    sent_count = 0

    for item in due[:limit]:
        if sent_last_hour + sent_count >= settings.max_sends_per_hour:
            rate_limited += 1
            continue

        req = SendEmailRequest(**item["payload"])
        result = compose(req, as_draft=False, store=store, settings=settings)
        store.mark_queue(
            item["id"],
            "done" if result.status == "sent" else "failed",
            send_id=result.send_log_id,
        )
        if result.status == "sent":
            sent_count += 1
        results.append(
            {
                "queue_item_id": item["id"],
                "status": result.status,
                "recipient": result.recipient,
                "send_log_id": result.send_log_id,
            }
        )

    return {
        "status": "ok",
        "processed": len(results),
        "sent": sent_count,
        "rate_limited": rate_limited,
        "skipped_window": skipped_window,
        "pending_remaining": store.pending_queue_count(),
        "now": now_dt.isoformat(),
        "results": results,
    }
