"""Shared pytest fixtures: fully mocked Gmail API + LLM (no network, no OAuth)."""

import base64
import email as email_lib
from types import SimpleNamespace
from typing import Dict, List, Optional

import pytest

from inboxai.tools.gmail import Email, GmailClient


# --------------------------------------------------------------------- LLM
class _FakeStructured:
    """The object returned by ``with_structured_output`` — yields a fixed value."""

    def __init__(self, value, parent: "FakeLLM"):
        self._value = value
        self._parent = parent

    def invoke(self, messages):
        content = messages[0]["content"] if isinstance(messages, list) else str(messages)
        self._parent.last_prompt = content
        self._parent.invocations.append(content)
        return self._value


class FakeLLM:
    """A stand-in for a LangChain chat model.

    Records the last prompt it was invoked with (so tests can assert the real
    email body was passed in). Plain ``.invoke`` returns a ``.content`` object;
    ``.with_structured_output`` returns a model yielding a fixed structured
    value (used by the classifier).
    """

    def __init__(
        self,
        response: str = "This is a generated reply.",
        classification=None,
    ):
        self._response = response
        self._classification = classification
        self.last_prompt: Optional[str] = None
        self.invocations: List[str] = []

    def invoke(self, messages):
        content = messages[0]["content"] if isinstance(messages, list) else str(messages)
        self.last_prompt = content
        self.invocations.append(content)
        return SimpleNamespace(content=self._response)

    def with_structured_output(self, schema):
        return _FakeStructured(self._classification, self)


@pytest.fixture
def fake_llm():
    return FakeLLM()


# ---------------------------------------------------------------- Gmail API
class _Exec:
    """Mimics the Gmail client's ``.execute()`` terminal call."""

    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class FakeMessagesResource:
    def __init__(self, service: "FakeGmailService"):
        self._s = service

    def get(self, userId, id, format=None):
        return _Exec(self._s.messages[id])

    def list(self, userId, q=None, maxResults=None):
        self._s.last_query = q
        ids = list(self._s.messages.keys())[: (maxResults or len(self._s.messages))]
        return _Exec({"messages": [{"id": i} for i in ids]})

    def send(self, userId, body):
        self._s.sent.append(body)
        return _Exec({"id": "sent-msg-id", "threadId": body.get("threadId", "thread-1")})


class FakeDraftsResource:
    def __init__(self, service: "FakeGmailService"):
        self._s = service

    def create(self, userId, body):
        self._s.drafts_created.append(body)
        return _Exec(
            {
                "id": "draft-1",
                "message": {"id": "draft-msg-1", "threadId": "thread-1"},
            }
        )

    def send(self, userId, body):
        self._s.drafts_sent.append(body)
        return _Exec({"id": "sent-from-draft", "threadId": "thread-1"})


class FakeUsersResource:
    def __init__(self, service: "FakeGmailService"):
        self._messages = FakeMessagesResource(service)
        self._drafts = FakeDraftsResource(service)

    def messages(self):
        return self._messages

    def drafts(self):
        return self._drafts


class FakeGmailService:
    """Minimal fake of the googleapiclient Gmail service."""

    def __init__(self, messages: Optional[Dict[str, dict]] = None):
        self.messages = messages or {}
        self.sent: List[dict] = []
        self.drafts_created: List[dict] = []
        self.drafts_sent: List[dict] = []
        self.last_query: Optional[str] = None
        self._users = FakeUsersResource(self)

    def users(self):
        return self._users


def make_gmail_message(
    msg_id: str,
    sender: str = "Jane Recruiter <jane@acme.com>",
    subject: str = "Re: Application",
    body: str = "Thanks for applying. Can you share your GitHub?",
    message_id_header: str = "<orig-123@mail.acme.com>",
    references: str = "",
    thread_id: str = "thread-1",
) -> dict:
    """Build a Gmail ``messages.get`` full-format resource."""
    headers = [
        {"name": "From", "value": sender},
        {"name": "To", "value": "me@example.com"},
        {"name": "Subject", "value": subject},
        {"name": "Date", "value": "Mon, 16 Jun 2026 10:00:00 +0000"},
        {"name": "Message-ID", "value": message_id_header},
    ]
    if references:
        headers.append({"name": "References", "value": references})
    encoded = base64.urlsafe_b64encode(body.encode("utf-8")).decode()
    return {
        "id": msg_id,
        "threadId": thread_id,
        "payload": {
            "headers": headers,
            "mimeType": "text/plain",
            "body": {"data": encoded},
        },
    }


@pytest.fixture
def fake_service():
    return FakeGmailService(messages={"m1": make_gmail_message("m1")})


@pytest.fixture
def gmail_client(fake_service):
    """A GmailClient wired to the fake service, bypassing OAuth entirely."""
    client = GmailClient.__new__(GmailClient)
    client.service = fake_service
    client.credentials_path = "credentials.json"
    client.token_path = "token.json"
    return client


@pytest.fixture
def sample_email():
    return Email(
        id="m1",
        sender="Jane Recruiter <jane@acme.com>",
        subject="Re: Application",
        content="Thanks for applying. Can you share your GitHub profile?",
        date="Mon, 16 Jun 2026 10:00:00 +0000",
        thread_id="thread-1",
        message_id_header="<orig-123@mail.acme.com>",
    )


def decode_raw_message(raw: str):
    """Decode a Gmail ``raw`` base64url payload back into an email.Message."""
    return email_lib.message_from_bytes(base64.urlsafe_b64decode(raw))
