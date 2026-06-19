"""
SQLite-backed state store: the source of truth for the application tracker.

Records every send and draft (recipient, company, role, attachment, template,
Gmail message/thread ids, status, follow-up count, reply classification) and
backs dedup, rate limiting, the send queue, and follow-ups. The database lives
in the gitignored ``data/`` directory.
"""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .config import get_settings


def now_iso() -> str:
    """Current UTC time as an ISO-8601 string (sorts lexicographically)."""
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


SCHEMA = """
CREATE TABLE IF NOT EXISTS sends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT,
    role TEXT,
    recipient TEXT,
    subject TEXT,
    template_id TEXT,
    attachments TEXT,
    gmail_message_id TEXT,
    gmail_thread_id TEXT,
    draft_id TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    followup_count INTEGER NOT NULL DEFAULT 0,
    last_reply_at TEXT,
    reply_category TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sent_at TEXT
);

CREATE TABLE IF NOT EXISTS send_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    send_id INTEGER,
    payload TEXT NOT NULL,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Statuses considered an active/committed application for dedup purposes.
ACTIVE_STATUSES = ("draft", "queued", "sent", "bounced", "failed")


class SendStore:
    """Thin SQLite wrapper for the send log and queue."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------- sends
    def record_send(
        self,
        recipient: str = "",
        subject: str = "",
        company: str = "",
        role: str = "",
        template_id: str = "",
        attachments: Optional[List[str]] = None,
        status: str = "draft",
        gmail_message_id: str = "",
        gmail_thread_id: str = "",
        draft_id: str = "",
        sent_at: Optional[str] = None,
    ) -> int:
        ts = now_iso()
        cur = self.conn.execute(
            """
            INSERT INTO sends (
                company, role, recipient, subject, template_id, attachments,
                gmail_message_id, gmail_thread_id, draft_id, status,
                created_at, updated_at, sent_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                company,
                role,
                recipient,
                subject,
                template_id,
                json.dumps(attachments or []),
                gmail_message_id,
                gmail_thread_id,
                draft_id,
                status,
                ts,
                ts,
                sent_at,
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def update_send(self, send_id: int, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = now_iso()
        if "attachments" in fields and isinstance(fields["attachments"], list):
            fields["attachments"] = json.dumps(fields["attachments"])
        cols = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(
            f"UPDATE sends SET {cols} WHERE id = ?",
            (*fields.values(), send_id),
        )
        self.conn.commit()

    def get_send(self, send_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM sends WHERE id = ?", (send_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def list_sends(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM sends WHERE status = ? ORDER BY id DESC", (status,)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM sends ORDER BY id DESC").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def mark_status(self, send_id: int, status: str, **extra: Any) -> None:
        self.update_send(send_id, status=status, **extra)

    def record_reply(self, send_id: int, category: str, at: Optional[str] = None) -> None:
        self.update_send(send_id, reply_category=category, last_reply_at=at or now_iso())

    def find_by_thread(self, thread_id: str) -> List[Dict[str, Any]]:
        """Return sends belonging to a Gmail thread (to link incoming replies)."""
        if not thread_id:
            return []
        rows = self.conn.execute(
            "SELECT * FROM sends WHERE gmail_thread_id = ? ORDER BY id DESC",
            (thread_id,),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    # ------------------------------------------------------------- dedup
    def has_applied(
        self,
        company: Optional[str] = None,
        role: Optional[str] = None,
        email: Optional[str] = None,
    ) -> bool:
        """True if an active application already matches the company/role or email.

        Matching is case-insensitive. A company+role pair matches when both
        align (role optional); an email matches the recipient directly.
        """
        return len(self.find_applied(company=company, role=role, email=email)) > 0

    def find_applied(
        self,
        company: Optional[str] = None,
        role: Optional[str] = None,
        email: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if company:
            if role:
                clauses.append("(LOWER(company) = ? AND LOWER(role) = ?)")
                params.extend([company.lower(), role.lower()])
            else:
                clauses.append("LOWER(company) = ?")
                params.append(company.lower())
        if email:
            clauses.append("LOWER(recipient) = ?")
            params.append(email.lower())
        if not clauses:
            return []
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        sql = (
            f"SELECT * FROM sends WHERE ({' OR '.join(clauses)}) "
            f"AND status IN ({placeholders}) ORDER BY id DESC"
        )
        rows = self.conn.execute(sql, (*params, *ACTIVE_STATUSES)).fetchall()
        return [self._row_to_dict(r) for r in rows]

    # ----------------------------------------------------- rate limiting
    def count_sent_since(self, since_iso: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM sends WHERE status = 'sent' AND sent_at >= ?",
            (since_iso,),
        ).fetchone()
        return int(row["n"])

    def last_sent_at(self) -> Optional[str]:
        row = self.conn.execute(
            "SELECT sent_at FROM sends WHERE status = 'sent' AND sent_at IS NOT NULL "
            "ORDER BY sent_at DESC LIMIT 1"
        ).fetchone()
        return row["sent_at"] if row else None

    # ------------------------------------------------------------- queue
    def enqueue(self, payload: Dict[str, Any], due_at: str, send_id: Optional[int] = None) -> int:
        ts = now_iso()
        cur = self.conn.execute(
            """
            INSERT INTO send_queue (send_id, payload, due_at, status, created_at, updated_at)
            VALUES (?,?,?,?,?,?)
            """,
            (send_id, json.dumps(payload), due_at, "pending", ts, ts),
        )
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def due_queue_items(self, now: Optional[str] = None) -> List[Dict[str, Any]]:
        now = now or now_iso()
        rows = self.conn.execute(
            "SELECT * FROM send_queue WHERE status = 'pending' AND due_at <= ? "
            "ORDER BY due_at ASC",
            (now,),
        ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d["payload"])
            items.append(d)
        return items

    def pending_queue_count(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM send_queue WHERE status = 'pending'"
        ).fetchone()
        return int(row["n"])

    def mark_queue(self, item_id: int, status: str, send_id: Optional[int] = None) -> None:
        if send_id is not None:
            self.conn.execute(
                "UPDATE send_queue SET status = ?, send_id = ?, updated_at = ? WHERE id = ?",
                (status, send_id, now_iso(), item_id),
            )
        else:
            self.conn.execute(
                "UPDATE send_queue SET status = ?, updated_at = ? WHERE id = ?",
                (status, now_iso(), item_id),
            )
        self.conn.commit()

    # --------------------------------------------------------- followups
    def followup_candidates(
        self, after_days: int, max_followups: int, now: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Sent applications with no reply, old enough, under the follow-up cap."""
        now_dt = _parse_iso(now) if now else datetime.now(timezone.utc)
        cutoff = (now_dt - timedelta(days=after_days)).isoformat()
        rows = self.conn.execute(
            """
            SELECT * FROM sends
            WHERE status = 'sent'
              AND last_reply_at IS NULL
              AND sent_at IS NOT NULL
              AND sent_at <= ?
              AND followup_count < ?
            ORDER BY sent_at ASC
            """,
            (cutoff, max_followups),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        if d.get("attachments"):
            try:
                d["attachments"] = json.loads(d["attachments"])
            except (TypeError, ValueError):
                d["attachments"] = []
        else:
            d["attachments"] = []
        return d


_store: Optional[SendStore] = None


def get_store() -> SendStore:
    """Return the process-wide SendStore, backed by the configured data dir."""
    global _store
    if _store is None:
        settings = get_settings()
        settings.ensure_data_dir()
        _store = SendStore(settings.db_path)
    return _store


def set_store(store: SendStore) -> None:
    """Override the process-wide store (primarily for tests)."""
    global _store
    _store = store
