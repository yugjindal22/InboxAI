"""
Email reply functionality with AI assistance and Gmail API integration.
Provides tools for crafting and sending intelligent email replies.
"""

from typing import Any, Dict, Optional
from langchain.chat_models import init_chat_model
from .gmail import Email, get_email, send_reply


def reply_to_email_mcp(
    email_id: str,
    reply_text: str = "",
    auto_generate: bool = False,
    tone: str = "professional",
    user_context: str = "",
) -> Dict[str, Any]:
    """
    Multi-Context Prompting (MCP) function to reply to an email.
    Can either send user-provided text or auto-generate a reply.

    Args:
        email_id: ID of the email to reply to
        reply_text: Text content of the reply (optional if auto_generate=True)
        auto_generate: Whether to auto-generate the reply using AI
        tone: Tone for auto-generated replies ("professional", "casual", "friendly", "formal")
        user_context: Additional context for reply generation

    Returns:
        Dictionary containing reply status and details
    """
    try:
        # Auto-generate reply if requested and no reply_text provided
        if auto_generate or not reply_text:
            reply_text = craft_intelligent_reply(
                email_id=email_id, tone=tone, user_context=user_context
            )

        # Send the reply
        success = send_reply(email_id, reply_text)

        if success:
            return {
                "status": "success",
                "email_id": email_id,
                "reply_sent": True,
                "reply_text": reply_text,
                "message": "Reply sent successfully",
            }
        else:
            return {
                "status": "error",
                "email_id": email_id,
                "reply_sent": False,
                "error": "Failed to send reply via Gmail API",
                "reply_text": reply_text,
            }

    except Exception as e:
        return {
            "status": "error",
            "email_id": email_id,
            "reply_sent": False,
            "error": str(e),
            "reply_text": reply_text if reply_text else "",
        }


def craft_intelligent_reply(
    email_id: str,
    tone: str = "professional",
    user_context: str = "",
    llm=None,
    email: Optional[Email] = None,
) -> str:
    """
    Craft an intelligent reply, grounded in the actual original email.

    The original message body is fetched from Gmail (unless an ``email``
    object is supplied directly, which keeps the function unit-testable) so
    the model replies to what was actually written rather than to an opaque
    id.

    Args:
        email_id: ID of the email to reply to.
        tone: Desired tone for the reply.
        user_context: Additional context or instructions.
        llm: Language model instance (optional).
        email: Pre-fetched Email to reply to (optional; fetched if omitted).

    Returns:
        Generated reply text.
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    try:
        # Ground the reply in the real message. This is the core Part A fix:
        # previously the prompt was built from the id alone.
        if email is None:
            email = get_email(email_id)

        tone_instructions = {
            "professional": "Use a professional, business-appropriate tone. Be formal but friendly.",
            "casual": "Use a casual, conversational tone. Be relaxed and approachable.",
            "friendly": "Use a warm, friendly tone. Be personable and enthusiastic.",
            "formal": "Use a very formal, traditional business tone. Be respectful and conservative.",
            "urgent": "Use an urgent but professional tone. Convey importance and time sensitivity.",
        }

        tone_instruction = tone_instructions.get(tone, tone_instructions["professional"])

        prompt = f"""
        You are an AI assistant helping to craft an email reply. Read the
        original email below and write an appropriate response to it.

        --- ORIGINAL EMAIL ---
        From: {email.sender}
        Subject: {email.subject}
        Date: {email.date}
        Body:
        {email.content[:4000]}
        --- END ORIGINAL EMAIL ---

        Tone: {tone} - {tone_instruction}
        User context/instructions: {user_context if user_context else "No additional context provided"}

        Guidelines for the reply:
        1. Directly address the points, questions, and requests in the original email.
        2. Keep it concise but complete.
        3. Include a proper greeting and closing.
        4. Match the requested tone.
        5. Do not invent facts that are not supported by the original email or the user context.

        Write only the body of the email reply (no subject line):
        """

        response = llm.invoke([{"role": "user", "content": prompt}])
        return response.content.strip()

    except Exception:
        return (
            "Thank you for your email. I'll review your message and get back "
            "to you soon.\n\nBest regards"
        )


def draft_reply_suggestions(email_id: str, num_suggestions: int = 3, llm=None) -> Dict[str, Any]:
    """
    Generate multiple reply suggestions for an email.

    Args:
        email_id: ID of the email to reply to
        num_suggestions: Number of different reply options to generate
        llm: Language model instance (optional)

    Returns:
        Dictionary containing multiple reply suggestions with different tones
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    # Fetch the original once and reuse it across every tone variant.
    try:
        original_email: Optional[Email] = get_email(email_id)
    except Exception:
        original_email = None

    tones = ["professional", "friendly", "formal"][:num_suggestions]
    suggestions = []

    for i, tone in enumerate(tones):
        try:
            reply = craft_intelligent_reply(email_id, tone=tone, llm=llm, email=original_email)
            suggestions.append(
                {
                    "option": i + 1,
                    "tone": tone,
                    "reply_text": reply,
                    "word_count": len(reply.split()),
                }
            )
        except Exception as e:
            suggestions.append(
                {
                    "option": i + 1,
                    "tone": tone,
                    "reply_text": f"Error generating {tone} reply: {str(e)}",
                    "word_count": 0,
                }
            )

    return {"email_id": email_id, "suggestions": suggestions, "total_options": len(suggestions)}


def send_quick_response(email_id: str, response_type: str = "acknowledge") -> Dict[str, Any]:
    """
    Send a quick, pre-defined response to an email.

    Args:
        email_id: ID of the email to reply to
        response_type: Type of quick response ("acknowledge", "received", "will_review", "thanks")

    Returns:
        Dictionary containing send status
    """
    quick_responses = {
        "acknowledge": "Thank you for your email. I have received your message and will respond shortly.",
        "received": "Email received. Thank you for reaching out.",
        "will_review": "I have received your email and will review it carefully. I'll get back to you soon.",
        "thanks": "Thank you for your email. I appreciate you taking the time to reach out.",
        "meeting_confirm": "Thank you for the meeting invitation. I will review my calendar and confirm my availability shortly.",
        "info_received": "Thank you for the information. I have noted the details and will proceed accordingly.",
    }

    reply_text = quick_responses.get(response_type, quick_responses["acknowledge"])

    try:
        success = send_reply(email_id, reply_text)

        return {
            "status": "success" if success else "error",
            "email_id": email_id,
            "response_type": response_type,
            "reply_text": reply_text,
            "sent": success,
        }

    except Exception as e:
        return {
            "status": "error",
            "email_id": email_id,
            "response_type": response_type,
            "error": str(e),
            "sent": False,
        }


def analyze_reply_urgency(email_content: str, llm=None) -> Dict[str, Any]:
    """
    Analyze an email to determine reply urgency and suggested timeframe.

    Args:
        email_content: Content of the email to analyze
        llm: Language model instance (optional)

    Returns:
        Dictionary containing urgency analysis
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")

    try:
        prompt = f"""
        Analyze the following email content and determine the urgency level for a reply.

        Email content: {email_content}

        Please provide:
        1. Urgency level (Low, Medium, High, Critical)
        2. Suggested reply timeframe
        3. Key indicators that influenced the urgency assessment
        4. Brief reasoning

        Format your response as:
        URGENCY: [level]
        TIMEFRAME: [suggested timeframe]
        INDICATORS: [key indicators]
        REASONING: [brief explanation]
        """

        response = llm.invoke([{"role": "user", "content": prompt}])
        analysis = response.content.strip()

        return {
            "status": "success",
            "analysis": analysis,
            "email_content_length": len(email_content),
        }

    except Exception as e:
        return {"status": "error", "error": str(e), "analysis": "Unable to analyze urgency"}
