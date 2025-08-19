"""
InboxAI MCP Server
Model Context Protocol server for InboxAI email management functions.
Provides email summarization and reply capabilities for AI assistants.
"""

from typing import Dict, Any, List
from mcp.server.fastmcp import FastMCP
from tools.gmail import fetch_emails, send_reply, Email
from tools.reply_email import reply_to_email_mcp as _reply_to_email_mcp
from graph import llm, EmailClassification, process_inbox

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
        from graph import process_inbox
        
        result = process_inbox(time_window)
        return result
            
    except Exception as e:
        return f"Error in summarise_emails_mcp: {str(e)}"


@mcp.tool()
def reply_to_email_mcp(email_id: str, reply_text: str = "", auto_generate: bool = False, 
                      tone: str = "professional") -> str:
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
            email_id=email_id,
            reply_text=reply_text,
            auto_generate=auto_generate,
            tone=tone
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
        from tools.reply_email import draft_reply_suggestions
        
        suggestions = draft_reply_suggestions(email_id, num_suggestions)
        
        if suggestions.get("suggestions"):
            result = f"Reply suggestions for email {email_id}:\n\n"
            for suggestion in suggestions["suggestions"]:
                result += f"**Option {suggestion['option']} ({suggestion['tone'].title()} tone):**\n"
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


# Server startup function
def main():
    """Start the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
