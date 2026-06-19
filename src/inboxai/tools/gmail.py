# tools/gmail.py
"""
Gmail API client for fetching, composing, and managing emails.

Provides the :class:`Email` value object and :class:`GmailClient`, which wraps
the Gmail REST API for the operations InboxAI needs:

* reading / classifying unread mail (``fetch_emails``, ``get_email``),
* grounding replies in the real message body,
* RFC-compliant reply threading (``In-Reply-To`` / ``References`` use the
  message's ``Message-ID`` header, not Gmail's internal id),
* composing brand-new MIME messages with attachments (``send_email``),
* the Drafts API backbone for batch-review rollout
  (``create_draft`` / ``send_draft``),
* searching for threads (``search_emails``).

All compose/draft capabilities require broader OAuth scopes than the original
read/reply organizer; the client detects a scope change in an existing token
and transparently triggers re-consent.
"""

import base64
import mimetypes
import os
import re
from datetime import datetime, timedelta
from email.message import Message
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple

import googleapiclient.discovery
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# Gmail API scopes.
#   readonly  - read messages for classification/summaries
#   send      - send composed messages and replies
#   modify    - mark read, manage labels, drafts.send
#   compose   - create/update/delete drafts (batch-review rollout)
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.compose",
]

# Gmail rejects messages larger than 25 MB (base64-inflated). Keep a safe
# per-attachment ceiling well under that so the encoded total stays valid.
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
DEFAULT_MIME_TYPE = "application/octet-stream"


class AttachmentError(ValueError):
    """Raised when an attachment path is missing, too large, or unreadable."""


class Email:
    """Represents an email message with the metadata InboxAI relies on."""

    def __init__(
        self,
        id: str,
        sender: str,
        subject: str,
        content: str,
        date: str,
        thread_id: Optional[str] = None,
        message_id_header: Optional[str] = None,
        to: str = "",
    ):
        self.id = id
        self.sender = sender
        self.subject = subject
        self.content = content
        self.date = date
        self.thread_id = thread_id
        # RFC 5322 ``Message-ID`` header value (e.g. ``<abc@mail.gmail.com>``),
        # required for correct reply threading. Distinct from ``id`` (Gmail's
        # internal message id).
        self.message_id_header = message_id_header
        self.to = to

    def __repr__(self) -> str:
        return (
            f"Email(id='{self.id}', sender='{self.sender}', " f"subject='{self.subject[:50]}...')"
        )


def validate_attachment(path: str) -> Tuple[str, str, str]:
    """Validate a local attachment path.

    Args:
        path: Absolute (or resolvable) path to a local file.

    Returns:
        Tuple of ``(absolute_path, filename, mime_type)``.

    Raises:
        AttachmentError: If the file does not exist, is not a regular file,
            or exceeds :data:`MAX_ATTACHMENT_BYTES`.
    """
    abspath = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(abspath):
        raise AttachmentError(f"Attachment not found: {path}")
    if not os.path.isfile(abspath):
        raise AttachmentError(f"Attachment is not a file: {path}")

    size = os.path.getsize(abspath)
    if size > MAX_ATTACHMENT_BYTES:
        raise AttachmentError(
            f"Attachment too large ({size} bytes > {MAX_ATTACHMENT_BYTES} " f"limit): {path}"
        )

    mime_type, _ = mimetypes.guess_type(abspath)
    return abspath, os.path.basename(abspath), mime_type or DEFAULT_MIME_TYPE


def build_mime_message(
    to: List[str],
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    sender: Optional[str] = None,
    extra_headers: Optional[Dict[str, str]] = None,
) -> MIMEMultipart:
    """Build a MIME multipart message ready to be base64url-encoded for Gmail.

    Produces ``multipart/mixed`` wrapping a ``multipart/alternative`` (text +
    optional HTML) plus any validated attachments.

    Raises:
        AttachmentError: If any attachment path is invalid.
    """
    outer = MIMEMultipart("mixed")
    outer["To"] = ", ".join(to)
    outer["Subject"] = subject
    if cc:
        outer["Cc"] = ", ".join(cc)
    if bcc:
        outer["Bcc"] = ", ".join(bcc)
    if sender:
        outer["From"] = sender
    for key, value in (extra_headers or {}).items():
        outer[key] = value

    alternative = MIMEMultipart("alternative")
    alternative.attach(MIMEText(body_text or "", "plain", "utf-8"))
    if body_html:
        alternative.attach(MIMEText(body_html, "html", "utf-8"))
    outer.attach(alternative)

    for path in attachments or []:
        abspath, filename, mime_type = validate_attachment(path)
        maintype, _, subtype = mime_type.partition("/")
        with open(abspath, "rb") as fh:
            part = MIMEBase(maintype or "application", subtype or "octet-stream")
            part.set_payload(fh.read())
        from email.encoders import encode_base64

        encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=filename)
        outer.attach(part)

    return outer


def _encode_message(message: Message) -> str:
    """Base64url-encode a MIME message for the Gmail ``raw`` field."""
    return base64.urlsafe_b64encode(message.as_bytes()).decode()


class GmailClient:
    """Gmail API client for email operations."""

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
    ):
        # Resolve paths relative to the project root (three levels up from
        # this file: tools/ -> inboxai/ -> src/ -> project root).
        project_root = os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        )

        if credentials_path is None:
            credentials_path = os.path.join(project_root, "credentials.json")
        if token_path is None:
            token_path = os.path.join(project_root, "token.json")

        self.credentials_path = credentials_path
        self.token_path = token_path
        self.service: Any = None
        self._authenticate()

    # ------------------------------------------------------------------ auth
    @staticmethod
    def _has_required_scopes(creds: Credentials) -> bool:
        """True if the credential already grants every required scope."""
        granted = set(creds.scopes or [])
        return set(SCOPES).issubset(granted)

    def _run_consent_flow(self) -> Credentials:
        """Run the interactive OAuth local-server consent flow."""
        if not os.path.exists(self.credentials_path):
            raise FileNotFoundError(
                f"Gmail credentials file not found at {self.credentials_path}. "
                "Please download it from Google Cloud Console."
            )
        flow = InstalledAppFlow.from_client_secrets_file(self.credentials_path, SCOPES)
        return flow.run_local_server(port=0)

    def _authenticate(self) -> None:
        """Authenticate and build the Gmail service.

        Handles the scope upgrade required for compose/drafts: if a stored
        token lacks any newly required scope, the token is discarded and the
        user is prompted to re-consent automatically.
        """
        creds = None

        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)

        # Detect a scope change against an existing token and force re-consent.
        if creds and not self._has_required_scopes(creds):
            print(
                "🔐 Gmail permissions have changed (compose/drafts scopes "
                "added). Re-authorization is required — opening the consent "
                "flow..."
            )
            creds = None

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                creds = self._run_consent_flow()

            with open(self.token_path, "w") as token:
                token.write(creds.to_json())

        self.service = googleapiclient.discovery.build("gmail", "v1", credentials=creds)

    # -------------------------------------------------------------- helpers
    def _parse_time_window(self, time_window: str) -> datetime:
        """Parse a time-window string into a datetime threshold."""
        now = datetime.now()
        if time_window.endswith("h"):
            return now - timedelta(hours=int(time_window[:-1]))
        if time_window.endswith("d"):
            return now - timedelta(days=int(time_window[:-1]))
        return now - timedelta(hours=24)

    @staticmethod
    def _header(headers: List[Dict[str, str]], name: str, default: str = "") -> str:
        """Case-insensitive lookup of a header value."""
        lname = name.lower()
        return next(
            (h["value"] for h in headers if h.get("name", "").lower() == lname),
            default,
        )

    def _extract_message_content(self, payload) -> str:
        """Recursively extract text content from an email payload."""
        content = ""
        if "parts" in payload:
            for part in payload["parts"]:
                content += self._extract_message_content(part)
        else:
            mime_type = payload.get("mimeType")
            data = payload.get("body", {}).get("data", "")
            if data and mime_type == "text/plain":
                content = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            elif data and mime_type == "text/html":
                html_content = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
                content = re.sub("<[^<]+?>", "", html_content)
        return content

    def _to_email(self, message: dict) -> Email:
        """Build an :class:`Email` from a full Gmail message resource."""
        headers = message["payload"].get("headers", [])
        return Email(
            id=message["id"],
            sender=self._header(headers, "From", "Unknown"),
            subject=self._header(headers, "Subject", "No Subject"),
            content=self._extract_message_content(message["payload"]),
            date=self._header(headers, "Date", "Unknown Date"),
            thread_id=message.get("threadId"),
            message_id_header=self._header(headers, "Message-ID"),
            to=self._header(headers, "To"),
        )

    # ---------------------------------------------------------------- reads
    def get_email(self, email_id: str) -> Email:
        """Fetch a single message by Gmail id as a fully-populated Email."""
        message = (
            self.service.users().messages().get(userId="me", id=email_id, format="full").execute()
        )
        return self._to_email(message)

    def fetch_emails(self, time_window: str = "24h", max_results: int = 50) -> List[Email]:
        """Fetch unread primary-inbox emails from the given time window."""
        try:
            after_date = self._parse_time_window(time_window).strftime("%Y/%m/%d")
            query = f"is:unread in:inbox category:primary after:{after_date}"

            result = (
                self.service.users()
                .messages()
                .list(userId="me", q=query, maxResults=max_results)
                .execute()
            )

            emails = [self.get_email(msg["id"]) for msg in result.get("messages", [])]
            print(f"Fetched {len(emails)} unread emails from the last {time_window}")
            return emails
        except Exception as e:
            print(f"Error fetching emails: {e}")
            return []

    def search_emails(self, query: str, max_results: int = 25) -> List[Email]:
        """Search mail with a raw Gmail query string (sender, subject, etc.)."""
        result = (
            self.service.users()
            .messages()
            .list(userId="me", q=query, maxResults=max_results)
            .execute()
        )
        return [self.get_email(msg["id"]) for msg in result.get("messages", [])]

    # ---------------------------------------------------------------- sends
    def send_reply(self, email_id: str, reply_text: str, subject_prefix: str = "Re: ") -> bool:
        """Send a reply to an email, threaded via the real ``Message-ID``.

        Returns ``True`` on success, ``False`` otherwise. (Kept boolean for
        backwards compatibility with the existing reply tools.)
        """
        try:
            original = (
                self.service.users()
                .messages()
                .get(userId="me", id=email_id, format="full")
                .execute()
            )
            headers = original["payload"].get("headers", [])
            original_sender = self._header(headers, "From")
            original_subject = self._header(headers, "Subject")
            thread_id = original.get("threadId")

            # RFC 5322 Message-ID of the message we are replying to — this, not
            # Gmail's internal id, is what belongs in In-Reply-To/References.
            rfc_message_id = self._header(headers, "Message-ID")
            references = self._header(headers, "References")

            reply_subject = (
                original_subject
                if original_subject.startswith(subject_prefix)
                else f"{subject_prefix}{original_subject}"
            )

            message = MIMEText(reply_text, "plain", "utf-8")
            message["To"] = original_sender
            message["Subject"] = reply_subject
            if rfc_message_id:
                message["In-Reply-To"] = rfc_message_id
                # Append to any existing References chain.
                message["References"] = (
                    f"{references} {rfc_message_id}".strip() if references else rfc_message_id
                )

            send_body = {"raw": _encode_message(message), "threadId": thread_id}
            result = self.service.users().messages().send(userId="me", body=send_body).execute()
            print(f"Reply sent successfully: {result['id']}")
            return True
        except Exception as e:
            print(f"Error sending reply: {e}")
            return False

    def send_email(
        self,
        to: List[str],
        subject: str,
        body_text: str,
        body_html: Optional[str] = None,
        attachments: Optional[List[str]] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        thread_id: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, str]:
        """Compose and send a brand-new MIME message.

        Returns a dict with ``message_id``, ``thread_id`` and ``status``.
        """
        message = build_mime_message(
            to=to,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            attachments=attachments,
            cc=cc,
            bcc=bcc,
            extra_headers=extra_headers,
        )
        send_body: Dict[str, str] = {"raw": _encode_message(message)}
        if thread_id:
            send_body["threadId"] = thread_id

        result = self.service.users().messages().send(userId="me", body=send_body).execute()
        return {
            "message_id": result.get("id", ""),
            "thread_id": result.get("threadId", ""),
            "status": "sent",
        }

    def create_draft(
        self,
        to: List[str],
        subject: str,
        body_text: str,
        body_html: Optional[str] = None,
        attachments: Optional[List[str]] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        thread_id: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, str]:
        """Create a Gmail draft (does not send). Returns the draft id + ids."""
        message = build_mime_message(
            to=to,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            attachments=attachments,
            cc=cc,
            bcc=bcc,
            extra_headers=extra_headers,
        )
        draft_message: Dict[str, str] = {"raw": _encode_message(message)}
        if thread_id:
            draft_message["threadId"] = thread_id

        result = (
            self.service.users()
            .drafts()
            .create(userId="me", body={"message": draft_message})
            .execute()
        )
        msg = result.get("message", {})
        return {
            "draft_id": result.get("id", ""),
            "message_id": msg.get("id", ""),
            "thread_id": msg.get("threadId", ""),
            "status": "draft_created",
        }

    def send_draft(self, draft_id: str) -> Dict[str, str]:
        """Send a previously created draft by its draft id."""
        result = self.service.users().drafts().send(userId="me", body={"id": draft_id}).execute()
        return {
            "message_id": result.get("id", ""),
            "thread_id": result.get("threadId", ""),
            "status": "sent",
        }


# Convenience functions for backward compatibility -------------------------
_gmail_client: Optional[GmailClient] = None


def get_gmail_client() -> GmailClient:
    """Get or create the process-wide Gmail client instance."""
    global _gmail_client
    if _gmail_client is None:
        _gmail_client = GmailClient()
    return _gmail_client


def fetch_emails(time_window: str = "24h") -> List[Email]:
    """Fetch emails using the global Gmail client."""
    try:
        return get_gmail_client().fetch_emails(time_window)
    except Exception as e:
        print(f"Error in fetch_emails: {e}")
        raise Exception(f"Gmail authentication failed: {e}")


def get_email(email_id: str) -> Email:
    """Fetch a single email by id using the global Gmail client."""
    return get_gmail_client().get_email(email_id)


def send_reply(email_id: str, reply_text: str) -> bool:
    """Send a reply to an email using the global Gmail client."""
    try:
        return get_gmail_client().send_reply(email_id, reply_text)
    except Exception as e:
        print(f"Error in send_reply: {e}")
        return False


def search_emails(query: str, max_results: int = 25) -> List[Email]:
    """Search mail using the global Gmail client."""
    return get_gmail_client().search_emails(query, max_results=max_results)


def send_email(
    to: List[str],
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    thread_id: Optional[str] = None,
    extra_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Compose and send a new email using the global Gmail client."""
    return get_gmail_client().send_email(
        to=to,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        attachments=attachments,
        cc=cc,
        bcc=bcc,
        thread_id=thread_id,
        extra_headers=extra_headers,
    )


def create_draft(
    to: List[str],
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    thread_id: Optional[str] = None,
    extra_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Create a Gmail draft using the global Gmail client."""
    return get_gmail_client().create_draft(
        to=to,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        attachments=attachments,
        cc=cc,
        bcc=bcc,
        thread_id=thread_id,
        extra_headers=extra_headers,
    )


def send_draft(draft_id: str) -> Dict[str, str]:
    """Send a Gmail draft by id using the global Gmail client."""
    return get_gmail_client().send_draft(draft_id)
