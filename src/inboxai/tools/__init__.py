"""
InboxAI Tools Package
Contains Gmail API client, email summarization, and reply functionality.
"""

from .gmail import (
    AttachmentError,
    Email,
    GmailClient,
    build_mime_message,
    create_draft,
    fetch_emails,
    get_email,
    get_gmail_client,
    search_emails,
    send_draft,
    send_email,
    send_reply,
    validate_attachment,
)
from .summarise_email import (
    summarize_informative,
    summarize_for_reply,
    generate_smart_reply,
)
from .reply_email import (
    reply_to_email_mcp,
    craft_intelligent_reply,
    draft_reply_suggestions,
    send_quick_response,
    analyze_reply_urgency,
)

__all__ = [
    # Gmail functionality
    "AttachmentError",
    "Email",
    "GmailClient",
    "build_mime_message",
    "create_draft",
    "fetch_emails",
    "get_email",
    "get_gmail_client",
    "search_emails",
    "send_draft",
    "send_email",
    "send_reply",
    "validate_attachment",
    # Summarization
    "summarize_informative",
    "summarize_for_reply",
    "generate_smart_reply",
    # Reply functionality
    "reply_to_email_mcp",
    "craft_intelligent_reply",
    "draft_reply_suggestions",
    "send_quick_response",
    "analyze_reply_urgency",
]
