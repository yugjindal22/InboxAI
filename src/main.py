#!/usr/bin/env python3
"""
InboxAI - AI-powered Gmail inbox organizer
Main entry point for the application with CLI interface.
"""

import sys
import argparse
from typing import Optional
from graph import process_inbox, get_processing_stats
from tools.gmail import get_gmail_client
from tools.reply_email import reply_to_email_mcp, draft_reply_suggestions
from tools.summarise_email import summarise_emails_mcp


def main():
    """Main entry point for InboxAI CLI."""
    parser = argparse.ArgumentParser(
        description="InboxAI - AI-powered Gmail inbox organizer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                          # Process emails from last 24 hours
  python main.py --time 7d                # Process emails from last 7 days
  python main.py --time 12h               # Process emails from last 12 hours
  python main.py --interactive            # Interactive mode
  python main.py --stats --time 24h       # Show processing statistics
        """
    )
    
    parser.add_argument(
        "--time", "-t",
        default="24h",
        help="Time window for email processing (e.g., '24h', '7d', '12h'). Default: 24h"
    )
    
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Run in interactive mode"
    )
    
    parser.add_argument(
        "--stats", "-s",
        action="store_true",
        help="Show detailed processing statistics"
    )
    
    parser.add_argument(
        "--reply",
        help="Reply to a specific email by ID"
    )
    
    parser.add_argument(
        "--reply-text",
        help="Text content for the reply (used with --reply)"
    )
    
    parser.add_argument(
        "--suggestions",
        help="Generate reply suggestions for a specific email ID"
    )
    
    args = parser.parse_args()
    
    try:
        if args.interactive:
            run_interactive_mode()
        elif args.reply:
            handle_reply(args.reply, args.reply_text)
        elif args.suggestions:
            handle_reply_suggestions(args.suggestions)
        elif args.stats:
            show_stats(args.time)
        else:
            process_emails(args.time)
            
    except KeyboardInterrupt:
        print("\n🛑 Operation cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


def process_emails(time_window: str):
    """Process emails using the LangGraph workflow."""
    print(f"🚀 Starting InboxAI processing for the last {time_window}...")
    print("=" * 60)
    
    try:
        # Process inbox using the graph
        result = process_inbox(time_window)
        print(result)
        
    except Exception as e:
        print(f"❌ Error processing emails: {e}")
        print("\n💡 Tips:")
        print("  - Make sure your Gmail API credentials are properly configured")
        print("  - Check your .env file for required API keys")
        print("  - Verify your internet connection")


def show_stats(time_window: str):
    """Show detailed processing statistics."""
    print(f"📊 InboxAI Statistics for the last {time_window}")
    print("=" * 50)
    
    try:
        stats = get_processing_stats(time_window)
        
        print(f"📧 Total emails fetched: {stats.get('total_fetched', 0)}")
        print(f"⏰ Time window: {stats.get('time_window', 'N/A')}")
        
        categories = stats.get('categories', {})
        if categories:
            print(f"📰 Informative emails: {categories.get('informative', 0)}")
            print(f"💬 Require replies: {categories.get('requires_reply', 0)}")
            print(f"🗑️ Ignored emails: {categories.get('ignored', 0)}")
        
        classification_results = stats.get('classification_results', [])
        if classification_results:
            print(f"\n🔍 Classification Details:")
            for result in classification_results[:5]:  # Show first 5
                print(f"  Email {result.get('email_id', 'N/A')}: {result.get('category', 'N/A')} "
                      f"(confidence: {result.get('confidence', 0):.2f})")
            
            if len(classification_results) > 5:
                print(f"  ... and {len(classification_results) - 5} more emails")
                
    except Exception as e:
        print(f"❌ Error getting statistics: {e}")


def handle_reply(email_id: str, reply_text: Optional[str]):
    """Handle email reply functionality."""
    print(f"💬 Replying to email {email_id}...")
    
    try:
        if reply_text:
            # Send user-provided reply
            result = reply_to_email_mcp(email_id, reply_text)
        else:
            # Auto-generate reply
            result = reply_to_email_mcp(email_id, auto_generate=True)
        
        if result.get('status') == 'success':
            print("✅ Reply sent successfully!")
            print(f"📝 Reply text: {result.get('reply_text', '')}")
        else:
            print(f"❌ Failed to send reply: {result.get('error', 'Unknown error')}")
            
    except Exception as e:
        print(f"❌ Error sending reply: {e}")


def handle_reply_suggestions(email_id: str):
    """Generate and display reply suggestions."""
    print(f"💡 Generating reply suggestions for email {email_id}...")
    
    try:
        from tools.reply_email import draft_reply_suggestions
        
        suggestions = draft_reply_suggestions(email_id)
        
        print("\n📝 Reply Suggestions:")
        print("-" * 30)
        
        for suggestion in suggestions.get('suggestions', []):
            print(f"\n{suggestion['option']}. {suggestion['tone'].upper()} TONE:")
            print(f"   {suggestion['reply_text']}")
            print(f"   (Word count: {suggestion['word_count']})")
            
    except Exception as e:
        print(f"❌ Error generating suggestions: {e}")


def run_interactive_mode():
    """Run InboxAI in interactive mode."""
    print("🎯 InboxAI Interactive Mode")
    print("=" * 40)
    print("Commands:")
    print("  process [time]     - Process emails (e.g., 'process 24h')")
    print("  stats [time]       - Show statistics")
    print("  reply <id> [text]  - Reply to email")
    print("  suggest <id>       - Get reply suggestions")
    print("  quit               - Exit")
    print()
    
    while True:
        try:
            command = input("📧 InboxAI> ").strip().split()
            
            if not command:
                continue
                
            cmd = command[0].lower()
            
            if cmd in ['quit', 'exit', 'q']:
                print("👋 Goodbye!")
                break
                
            elif cmd == 'process':
                time_window = command[1] if len(command) > 1 else "24h"
                process_emails(time_window)
                
            elif cmd == 'stats':
                time_window = command[1] if len(command) > 1 else "24h"
                show_stats(time_window)
                
            elif cmd == 'reply':
                if len(command) < 2:
                    print("❌ Usage: reply <email_id> [reply_text]")
                    continue
                email_id = command[1]
                reply_text = " ".join(command[2:]) if len(command) > 2 else None
                handle_reply(email_id, reply_text)
                
            elif cmd == 'suggest':
                if len(command) < 2:
                    print("❌ Usage: suggest <email_id>")
                    continue
                handle_reply_suggestions(command[1])
                
            else:
                print(f"❌ Unknown command: {cmd}")
                print("Type 'quit' to exit or use one of the available commands.")
                
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {e}")


def check_my_emails(time_window: str = "24h") -> str:
    """
    Convenience function for simple email checking.
    This can be used directly from Python imports.
    """
    return process_inbox(time_window)


if __name__ == "__main__":
    # Print welcome message
    print("🎯 Welcome to InboxAI!")
    print("AI-powered Gmail inbox organizer using LangGraph & LangChain")
    print()
    
    main()
