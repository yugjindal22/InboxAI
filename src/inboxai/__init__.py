"""
InboxAI - AI-powered Gmail inbox organizer
Using LangGraph, LangChain, and Google's Gemini AI.
"""

__version__ = "0.2.0"
__author__ = "Yug Jindal"
__description__ = (
    "Email engine for automated job/internship applications " "(LangGraph + Gemini + Gmail)"
)

from .graph import process_inbox, get_processing_stats
from .main import check_my_emails

__all__ = [
    "process_inbox",
    "get_processing_stats",
    "check_my_emails",
]
