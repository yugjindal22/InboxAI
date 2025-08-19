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
            
            summaries.append({
                "id": email.id,
                "sender": email.sender,
                "subject": email.subject,
                "summary": summary,
                "original_date": email.date
            })
            
        except Exception as e:
            print(f"Error summarizing email {email.id}: {e}")
            summaries.append({
                "id": email.id,
                "sender": email.sender,
                "subject": email.subject,
                "summary": f"Error summarizing email: {str(e)}",
                "original_date": email.date
            })
    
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
            
            reply_contexts.append({
                "id": email.id,
                "sender": email.sender,
                "subject": email.subject,
                "reply_context": analysis,
                "original_date": email.date,
                "original_content": email.content[:200] + "..." if len(email.content) > 200 else email.content
            })
            
        except Exception as e:
            print(f"Error analyzing email {email.id} for reply: {e}")
            reply_contexts.append({
                "id": email.id,
                "sender": email.sender,
                "subject": email.subject,
                "reply_context": f"Error analyzing email: {str(e)}",
                "original_date": email.date,
                "original_content": email.content[:200] + "..." if len(email.content) > 200 else email.content
            })
    
    return reply_contexts


def summarise_emails_mcp(time_window: str = "24h") -> Dict[str, Any]:
    """
    Multi-Context Prompting (MCP) function to summarize emails from a time window.
    This function orchestrates the entire email summarization workflow.
    
    Args:
        time_window: Time window to fetch emails from (e.g., "24h", "7d")
        
    Returns:
        Dictionary containing categorized email summaries
    """
    from .gmail import fetch_emails
    from ..graph import graph
    
    try:
        # Run the LangGraph workflow
        initial_state = {
            "emails": [],
            "informative": [],
            "requires_reply": [],
            "ignored": [],
            "informative_summaries": [],
            "reply_summaries": [],
            "output": ""
        }
        
        # Execute the graph with time window parameter
        result = graph.invoke(initial_state, config={"time_window": time_window})
        
        return {
            "status": "success",
            "time_window": time_window,
            "total_emails": len(result.get("emails", [])),
            "categories": {
                "informative": {
                    "count": len(result.get("informative", [])),
                    "summaries": result.get("informative_summaries", [])
                },
                "requires_reply": {
                    "count": len(result.get("requires_reply", [])),
                    "summaries": result.get("reply_summaries", [])
                },
                "ignored": {
                    "count": len(result.get("ignored", []))
                }
            },
            "formatted_output": result.get("output", "")
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "time_window": time_window
        }


def generate_smart_reply(email_id: str, user_input: str = "", llm=None) -> str:
    """
    Generate a smart reply for an email based on context and user input.
    
    Args:
        email_id: ID of the email to reply to
        user_input: Optional user guidance for the reply
        llm: Language model instance (optional)
        
    Returns:
        Generated reply text
    """
    if not llm:
        llm = init_chat_model("google_genai:gemini-2.5-flash")
    
    try:
        from .gmail import get_gmail_client
        
        # Get the original email context
        client = get_gmail_client()
        # In a real implementation, we'd fetch the specific email
        # For now, we'll work with available context
        
        prompt = f"""
        Generate a professional and appropriate email reply based on the following:
        
        Email ID: {email_id}
        User guidance: {user_input if user_input else "No specific guidance provided"}
        
        The reply should be:
        - Professional and courteous
        - Concise but complete
        - Appropriate to the context
        - Well-formatted
        
        If no specific guidance is provided, generate a polite acknowledgment reply.
        
        Reply:
        """
        
        response = llm.invoke([{"role": "user", "content": prompt}])
        return response.content.strip()
        
    except Exception as e:
        return f"Error generating reply: {str(e)}"