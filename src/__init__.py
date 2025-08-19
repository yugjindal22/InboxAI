"""
InboxAI - AI-powered Gmail inbox organizer
Using LangGraph, LangChain, and Google's Gemini AI.
"""

__version__ = "0.1.0"
__author__ = "Yug Jindal"
__description__ = "AI-powered Gmail inbox organizer using LangGraph and LangChain"

from .graph import process_inbox, get_processing_stats
from .main import check_my_emails

__all__ = [
    "process_inbox",
    "get_processing_stats", 
    "check_my_emails",
]
