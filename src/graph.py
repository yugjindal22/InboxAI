"""
LangGraph state machine for intelligent email processing.
Orchestrates email fetching, classification, summarization, and presentation.
"""

from dotenv import load_dotenv
from typing import Annotated, Literal, List, Dict, Any
from typing_extensions import TypedDict
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langchain.chat_models import init_chat_model
from tools.gmail import fetch_emails, Email
from tools.summarise_email import summarize_informative, summarize_for_reply

# Load environment variables
load_dotenv()

# Initialize LLM
llm = init_chat_model("google_genai:gemini-2.5-flash")


# ================== Pydantic Models ==================
class EmailClassification(BaseModel):
    """Pydantic model for email classification results."""
    category: Literal["informative", "requires_reply", "ignored"] = Field(
        ..., description="Classify the email into one of the categories: informative (newsletters, updates), requires_reply (needs user response), or ignored (spam, promotions)"
    )
    confidence: float = Field(
        default=0.8, description="Confidence level of the classification (0.0 to 1.0)"
    )
    reasoning: str = Field(
        default="", description="Brief explanation for the classification decision"
    )


# ================== Shared State ====================
class State(TypedDict):
    """State for the email processing workflow."""
    emails: List[Email]  # Raw emails fetched from Gmail
    informative: List[Email]  # Emails classified as informative
    requires_reply: List[Email]  # Emails that require replies
    ignored: List[Email]  # Emails that can be ignored
    informative_summaries: List[Dict[str, Any]]  # Summaries of informative emails
    reply_summaries: List[Dict[str, Any]]  # Context summaries for emails needing replies
    output: str  # Final formatted output
    time_window: str  # Time window for email fetching
    processing_stats: Dict[str, Any]  # Processing statistics


# ================== Node Functions ====================

def fetch_emails_node(state: State) -> Dict[str, Any]:
    """
    Fetch emails from Gmail within the specified time window.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with fetched emails
    """
    time_window = state.get('time_window', '24h')
    print(f"📧 Fetching emails from the last {time_window}...")
    
    try:
        emails = fetch_emails(time_window)
        print(f"✅ Successfully fetched {len(emails)} emails")
        
        return {
            "emails": emails,
            "processing_stats": {
                "total_fetched": len(emails),
                "time_window": time_window
            }
        }
    except Exception as e:
        print(f"❌ Error fetching emails: {e}")
        return {
            "emails": [],
            "processing_stats": {
                "total_fetched": 0,
                "time_window": time_window,
                "fetch_error": str(e)
            }
        }


def classify_emails_node(state: State) -> Dict[str, Any]:
    """
    Classify emails into categories using LLM.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with classified emails
    """
    emails = state["emails"]
    print(f"🔍 Classifying {len(emails)} emails...")
    
    classified = {"informative": [], "requires_reply": [], "ignored": []}
    classification_results = []
    
    # Create classifier with structured output
    classifier_llm = llm.with_structured_output(EmailClassification)
    
    for email in emails:
        try:
            # Create classification prompt
            classification_prompt = f"""
            Classify this email into one of three categories:
            
            1. "informative" - Newsletters, updates, notifications that are useful to read but don't need a response
            2. "requires_reply" - Emails that need a personal response from the user
            3. "ignored" - Spam, promotions, unimportant messages that can be safely ignored
            
            Email Details:
            From: {email.sender}
            Subject: {email.subject}
            Content: {email.content[:500]}...
            
            Consider the sender, subject line, and content to make your classification.
            """
            
            result = classifier_llm.invoke([{"role": "user", "content": classification_prompt}])
            classified[result.category].append(email)
            
            classification_results.append({
                "email_id": email.id,
                "category": result.category,
                "confidence": result.confidence,
                "reasoning": result.reasoning
            })
            
        except Exception as e:
            print(f"⚠️ Error classifying email {email.id}: {e}")
            # Default to requires_reply if classification fails
            classified["requires_reply"].append(email)
            classification_results.append({
                "email_id": email.id,
                "category": "requires_reply",
                "confidence": 0.0,
                "reasoning": f"Classification error: {str(e)}"
            })
    
    print(f"📊 Classification complete: {len(classified['informative'])} informative, "
          f"{len(classified['requires_reply'])} require reply, {len(classified['ignored'])} ignored")
    
    return {
        "informative": classified["informative"],
        "requires_reply": classified["requires_reply"],
        "ignored": classified["ignored"],
        "processing_stats": {
            **state.get("processing_stats", {}),
            "classification_results": classification_results,
            "categories": {
                "informative": len(classified["informative"]),
                "requires_reply": len(classified["requires_reply"]),
                "ignored": len(classified["ignored"])
            }
        }
    }


def summarize_informative_node(state: State) -> Dict[str, Any]:
    """
    Summarize informative emails for quick consumption.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with informative email summaries
    """
    emails = state["informative"]
    print(f"📝 Summarizing {len(emails)} informative emails...")
    
    try:
        summaries = summarize_informative(emails, llm)
        print(f"✅ Successfully summarized {len(summaries)} informative emails")
        
        return {"informative_summaries": summaries}
        
    except Exception as e:
        print(f"❌ Error summarizing informative emails: {e}")
        return {"informative_summaries": []}


def summarize_requires_reply_node(state: State) -> Dict[str, Any]:
    """
    Extract context from emails that require replies.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with reply context summaries
    """
    emails = state["requires_reply"]
    print(f"💬 Analyzing {len(emails)} emails that require replies...")
    
    try:
        summaries = summarize_for_reply(emails, llm)
        print(f"✅ Successfully analyzed {len(summaries)} emails for reply context")
        
        return {"reply_summaries": summaries}
        
    except Exception as e:
        print(f"❌ Error analyzing emails for replies: {e}")
        return {"reply_summaries": []}


def present_to_user_node(state: State) -> Dict[str, Any]:
    """
    Format and present the final output to the user.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with formatted output
    """
    print("📋 Preparing final summary...")
    
    # Build formatted output
    output_lines = []
    output_lines.append("🎯 INBOX AI SUMMARY")
    output_lines.append("=" * 50)
    
    # Processing stats
    stats = state.get("processing_stats", {})
    output_lines.append(f"📊 Processed {stats.get('total_fetched', 0)} emails from the last {stats.get('time_window', 'N/A')}")
    output_lines.append("")
    
    # Informative emails section
    informative_summaries = state.get("informative_summaries", [])
    output_lines.append(f"📰 INFORMATIVE EMAILS ({len(informative_summaries)})")
    output_lines.append("-" * 30)
    
    if informative_summaries:
        for summary in informative_summaries:
            output_lines.append(f"• From: {summary.get('sender', 'Unknown')}")
            output_lines.append(f"  Subject: {summary.get('subject', 'No Subject')}")
            output_lines.append(f"  Summary: {summary.get('summary', 'No summary available')}")
            output_lines.append("")
    else:
        output_lines.append("  No informative emails found.")
        output_lines.append("")
    
    # Emails requiring replies section
    reply_summaries = state.get("reply_summaries", [])
    output_lines.append(f"💬 EMAILS REQUIRING REPLIES ({len(reply_summaries)})")
    output_lines.append("-" * 35)
    
    if reply_summaries:
        for summary in reply_summaries:
            output_lines.append(f"• From: {summary.get('sender', 'Unknown')}")
            output_lines.append(f"  Subject: {summary.get('subject', 'No Subject')}")
            output_lines.append(f"  Email ID: {summary.get('id', 'Unknown')}")
            output_lines.append(f"  Context: {summary.get('reply_context', 'No context available')}")
            output_lines.append("")
    else:
        output_lines.append("  No emails requiring replies found.")
        output_lines.append("")
    
    # Ignored emails section
    ignored_count = len(state.get("ignored", []))
    output_lines.append(f"🗑️ IGNORED EMAILS ({ignored_count})")
    output_lines.append("-" * 25)
    output_lines.append(f"  {ignored_count} emails were classified as ignorable (spam, promotions, etc.)")
    output_lines.append("")
    
    # Next steps
    if reply_summaries:
        output_lines.append("🚀 NEXT STEPS")
        output_lines.append("-" * 15)
        output_lines.append("  Use the email IDs above to reply to specific emails using:")
        output_lines.append("  reply_to_email_mcp(email_id='<ID>', reply_text='<your reply>')")
        output_lines.append("")
    
    final_output = "\n".join(output_lines)
    
    return {"output": final_output}


# ================== Build Graph ====================
def create_email_processing_graph() -> StateGraph:
    """
    Create and configure the email processing LangGraph.
    
    Returns:
        Compiled StateGraph for email processing
    """
    graph_builder = StateGraph(State)
    
    # Add nodes
    graph_builder.add_node("fetch_emails", fetch_emails_node)
    graph_builder.add_node("classify_emails", classify_emails_node)
    graph_builder.add_node("summarize_informative", summarize_informative_node)
    graph_builder.add_node("summarize_requires_reply", summarize_requires_reply_node)
    graph_builder.add_node("present_to_user", present_to_user_node)
    
    # Define workflow edges
    graph_builder.add_edge(START, "fetch_emails")
    graph_builder.add_edge("fetch_emails", "classify_emails")
    graph_builder.add_edge("classify_emails", "summarize_informative")
    graph_builder.add_edge("summarize_informative", "summarize_requires_reply")
    graph_builder.add_edge("summarize_requires_reply", "present_to_user")
    graph_builder.add_edge("present_to_user", END)
    
    return graph_builder.compile()


# Create the graph instance
graph = create_email_processing_graph()


# ================== Convenience Functions ====================
def process_inbox(time_window: str = "24h") -> str:
    """
    Process inbox emails with the specified time window.
    
    Args:
        time_window: Time window for email fetching (e.g., "24h", "7d")
        
    Returns:
        Formatted output string
    """
    initial_state = {
        "emails": [],
        "informative": [],
        "requires_reply": [],
        "ignored": [],
        "informative_summaries": [],
        "reply_summaries": [],
        "output": "",
        "time_window": time_window,
        "processing_stats": {}
    }
    
    result = graph.invoke(initial_state)
    return result.get("output", "No output generated")


def get_processing_stats(time_window: str = "24h") -> Dict[str, Any]:
    """
    Get detailed processing statistics for inbox analysis.
    
    Args:
        time_window: Time window for email fetching
        
    Returns:
        Dictionary containing processing statistics
    """
    initial_state = {
        "emails": [],
        "informative": [],
        "requires_reply": [],
        "ignored": [],
        "informative_summaries": [],
        "reply_summaries": [],
        "output": "",
        "time_window": time_window,
        "processing_stats": {}
    }
    
    result = graph.invoke(initial_state)
    return result.get("processing_stats", {})
