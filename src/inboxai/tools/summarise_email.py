"""
Email summarization tools for different email categories.
Provides functions to summarize informative emails and extract context for replies.
"""

from typing import List, Dict, Any
from langchain.chat_models import init_chat_model
from .gmail import Email


def summarize_informative(emails: List[Email], llm=None) -> List[Dict[str, Any]]:
    """
    Summarize informative emails (newsletters, updates, etc.) into digestible summaries.

    Args:
        emails: List of Email objects to summarize
        llm: Language model instance (optional, will create if not provided)

    Returns:
        List of dictionaries containing email ID and summary
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    summaries = []

    for email in emails:
        try:
            # Create a focused prompt for informative content
            prompt = f"""
            Please provide a concise, informative summary of this email in 1-2 sentences.
            Focus on the key information, updates, or insights that would be valuable to know.

            Email Subject: {email.subject}
            From: {email.sender}
            Content: {email.content[:1000]}...

            Summary:
            """

            response = llm.invoke([{"role": "user", "content": prompt}])
            summary = response.content.strip()

            summaries.append(
                {
                    "id": email.id,
                    "sender": email.sender,
                    "subject": email.subject,
                    "summary": summary,
                    "original_date": email.date,
                }
            )

        except Exception as e:
            print(f"Error summarizing email {email.id}: {e}")
            summaries.append(
                {
                    "id": email.id,
                    "sender": email.sender,
                    "subject": email.subject,
                    "summary": f"Error summarizing email: {str(e)}",
                    "original_date": email.date,
                }
            )

    return summaries


def summarize_for_reply(emails: List[Email], llm=None) -> List[Dict[str, Any]]:
    """
    Extract key context and action items from emails that require replies.

    Args:
        emails: List of Email objects that need replies
        llm: Language model instance (optional, will create if not provided)

    Returns:
        List of dictionaries containing email ID, context, and suggested response approach
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    reply_contexts = []

    for email in emails:
        try:
            # Create a focused prompt for reply context
            prompt = f"""
            Analyze this email that requires a reply. Extract:
            1. Key points or questions that need to be addressed
            2. The sender's main request or concern
            3. Any deadlines or time-sensitive information
            4. Suggested tone for the reply (formal, casual, urgent, etc.)

            Email Subject: {email.subject}
            From: {email.sender}
            Content: {email.content}

            Please format your response as:
            KEY POINTS: [list the main points]
            REQUEST: [what the sender wants]
            DEADLINE: [any time constraints]
            SUGGESTED TONE: [recommended reply tone]
            CONTEXT: [brief summary for quick reference]
            """

            response = llm.invoke([{"role": "user", "content": prompt}])
            analysis = response.content.strip()

            reply_contexts.append(
                {
                    "id": email.id,
                    "sender": email.sender,
                    "subject": email.subject,
                    "reply_context": analysis,
                    "original_date": email.date,
                    "original_content": (
                        email.content[:200] + "..." if len(email.content) > 200 else email.content
                    ),
                }
            )

        except Exception as e:
            print(f"Error analyzing email {email.id} for reply: {e}")
            reply_contexts.append(
                {
                    "id": email.id,
                    "sender": email.sender,
                    "subject": email.subject,
                    "reply_context": f"Error analyzing email: {str(e)}",
                    "original_date": email.date,
                    "original_content": (
                        email.content[:200] + "..." if len(email.content) > 200 else email.content
                    ),
                }
            )

    return reply_contexts


# NOTE: The previous standalone ``summarise_emails_mcp`` in this module was
# removed. It passed ``time_window`` via ``graph.invoke(..., config={...})``
# while the graph reads ``time_window`` from *state*, so the argument was
# silently ignored and every run defaulted to 24h. The canonical entry point
# is ``inboxai.graph.process_inbox`` (used by both the CLI and the MCP server),
# which correctly seeds ``time_window`` into the initial state.


def generate_smart_reply(email_id: str, user_input: str = "", llm=None, email=None) -> str:
    """
    Generate a smart reply for an email, grounded in the actual message body.

    Args:
        email_id: ID of the email to reply to.
        user_input: Optional user guidance for the reply.
        llm: Language model instance (optional).
        email: Pre-fetched Email object (optional; fetched if omitted).

    Returns:
        Generated reply text.
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    try:
        from .gmail import get_email

        # Ground the reply in the real message instead of just the id.
        if email is None:
            email = get_email(email_id)

        prompt = f"""
        Write an email reply to the message below.

        --- ORIGINAL EMAIL ---
        From: {email.sender}
        Subject: {email.subject}
        Body:
        {email.content[:4000]}
        --- END ORIGINAL EMAIL ---

        User guidance: {user_input if user_input else "No specific guidance provided"}

        The reply should be professional, courteous, concise but complete, and
        directly address the contents of the original email. If no specific
        guidance is provided, write a polite acknowledgment. Write only the
        reply body.
        """

        response = llm.invoke([{"role": "user", "content": prompt}])
        return response.content.strip()

    except Exception as e:
        return f"Error generating reply: {str(e)}"
