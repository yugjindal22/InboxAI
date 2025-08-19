"""
InboxAI Tools Package
Contains Gmail API client, email summarization, and reply functionality.
"""

from .gmail import Email, GmailClient, fetch_emails, send_reply
from .summarise_email import (
    summarize_informative,
    summarize_for_reply,
    summarise_emails_mcp,
    generate_smart_reply
)
from .reply_email import (
    reply_to_email_mcp,
    craft_intelligent_reply,
    draft_reply_suggestions,
    send_quick_response,
    analyze_reply_urgency
)

__all__ = [
    # Gmail functionality
    "Email",
    "GmailClient", 
    "fetch_emails",
    "send_reply",
    
    # Summarization
    "summarize_informative",
    "summarize_for_reply",
    "summarise_emails_mcp",
    "generate_smart_reply",
    
    # Reply functionality
    "reply_to_email_mcp",
    "craft_intelligent_reply",
    "draft_reply_suggestions",
    "send_quick_response",
    "analyze_reply_urgency",
]
