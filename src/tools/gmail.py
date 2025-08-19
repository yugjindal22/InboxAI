# tools/gmail.py
"""
Gmail API client for fetching and managing emails.
Provides Email class and functions to interact with Gmail API.
"""

import os
import base64
import email
from datetime import datetime, timedelta
from typing import List, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import googleapiclient.discovery
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow


# Gmail API scopes
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send',
    'https://www.googleapis.com/auth/gmail.modify'
]


class Email:
    """
    Represents an email message with all relevant metadata.
    """
    def __init__(self, id: str, sender: str, subject: str, content: str, date: str, thread_id: str = None):
        self.id = id
        self.sender = sender
        self.subject = subject
        self.content = content
        self.date = date
        self.thread_id = thread_id

    def __repr__(self):
        return f"Email(id='{self.id}', sender='{self.sender}', subject='{self.subject[:50]}...')"


class GmailClient:
    """
    Gmail API client for email operations.
    """
    
    def __init__(self, credentials_path: str = None, token_path: str = None):
        # Use absolute paths relative to the project root
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        
        if credentials_path is None:
            credentials_path = os.path.join(project_root, "credentials.json")
        if token_path is None:
            token_path = os.path.join(project_root, "token.json")
            
        self.credentials_path = credentials_path
        self.token_path = token_path
        self.service = None
        self._authenticate()

    def _authenticate(self):
        """Authenticate and build Gmail service."""
        creds = None
        
        # Load existing token
        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
        
        # If no valid credentials, get new ones
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_path):
                    raise FileNotFoundError(
                        f"Gmail credentials file not found at {self.credentials_path}. "
                        "Please download it from Google Cloud Console."
                    )
                
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_path, SCOPES
                )
                creds = flow.run_local_server(port=0)
            
            # Save credentials for next run
            with open(self.token_path, 'w') as token:
                token.write(creds.to_json())

        self.service = googleapiclient.discovery.build('gmail', 'v1', credentials=creds)

    def _parse_time_window(self, time_window: str) -> datetime:
        """Parse time window string and return datetime threshold."""
        now = datetime.now()
        
        if time_window.endswith('h'):
            hours = int(time_window[:-1])
            return now - timedelta(hours=hours)
        elif time_window.endswith('d'):
            days = int(time_window[:-1])
            return now - timedelta(days=days)
        else:
            # Default to 24 hours
            return now - timedelta(hours=24)

    def _get_message_content(self, message_id: str) -> tuple[str, str]:
        """Extract email content and sender from message."""
        try:
            message = self.service.users().messages().get(
                userId='me', id=message_id, format='full'
            ).execute()
            
            # Extract headers
            headers = message['payload'].get('headers', [])
            sender = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
            date = next((h['value'] for h in headers if h['name'] == 'Date'), 'Unknown Date')
            
            # Extract content
            content = self._extract_message_content(message['payload'])
            
            return sender, subject, content, date
        except Exception as e:
            print(f"Error getting message content for {message_id}: {e}")
            return 'Unknown', 'No Subject', 'Error reading content', 'Unknown Date'

    def _extract_message_content(self, payload) -> str:
        """Recursively extract text content from email payload."""
        content = ""
        
        if 'parts' in payload:
            for part in payload['parts']:
                content += self._extract_message_content(part)
        else:
            if payload.get('mimeType') == 'text/plain':
                data = payload['body'].get('data', '')
                if data:
                    content = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
            elif payload.get('mimeType') == 'text/html':
                # For HTML, we could parse it, but for now just decode
                data = payload['body'].get('data', '')
                if data:
                    html_content = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    # Simple HTML stripping (in production, use BeautifulSoup)
                    import re
                    content = re.sub('<[^<]+?>', '', html_content)
        
        return content

    def fetch_emails(self, time_window: str = "24h", max_results: int = 50) -> List[Email]:
        """
        Fetch unread emails from the specified time window.
        
        Args:
            time_window: Time window to fetch emails from (e.g., "24h", "7d")
            max_results: Maximum number of emails to fetch
            
        Returns:
            List of Email objects
        """
        try:
            # Parse time threshold for Gmail query
            time_threshold = self._parse_time_window(time_window)
            
            # Format date for Gmail query (YYYY/MM/DD)
            after_date = time_threshold.strftime("%Y/%m/%d")
            
            # Build query for unread emails in primary inbox only within time window
            query = f"is:unread in:inbox category:primary after:{after_date}"
            
            # Get messages
            result = self.service.users().messages().list(
                userId='me', q=query, maxResults=max_results
            ).execute()
            
            messages = result.get('messages', [])
            emails = []
            
            for msg in messages:
                sender, subject, content, date_str = self._get_message_content(msg['id'])
                
                # Create email object
                email_obj = Email(
                    id=msg['id'],
                    sender=sender,
                    subject=subject,
                    content=content,
                    date=date_str,
                    thread_id=msg.get('threadId')
                )
                emails.append(email_obj)
            
            print(f"Fetched {len(emails)} unread emails from the last {time_window}")
            return emails
            
        except Exception as e:
            print(f"Error fetching emails: {e}")
            return []

    def send_reply(self, email_id: str, reply_text: str, subject_prefix: str = "Re: ") -> bool:
        """
        Send a reply to an email.
        
        Args:
            email_id: ID of the email to reply to
            reply_text: Text content of the reply
            subject_prefix: Prefix for reply subject
            
        Returns:
            True if reply sent successfully, False otherwise
        """
        try:
            # Get original message
            original = self.service.users().messages().get(
                userId='me', id=email_id, format='full'
            ).execute()
            
            headers = original['payload'].get('headers', [])
            original_sender = next((h['value'] for h in headers if h['name'] == 'From'), '')
            original_subject = next((h['value'] for h in headers if h['name'] == 'Subject'), '')
            thread_id = original.get('threadId')
            
            # Create reply message
            reply_subject = f"{subject_prefix}{original_subject}" if not original_subject.startswith(subject_prefix) else original_subject
            
            message = MIMEText(reply_text)
            message['to'] = original_sender
            message['subject'] = reply_subject
            message['In-Reply-To'] = email_id
            message['References'] = email_id
            
            # Encode message
            raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
            
            # Send message
            send_message = {
                'raw': raw_message,
                'threadId': thread_id
            }
            
            result = self.service.users().messages().send(
                userId='me', body=send_message
            ).execute()
            
            print(f"Reply sent successfully: {result['id']}")
            return True
            
        except Exception as e:
            print(f"Error sending reply: {e}")
            return False


# Convenience functions for backward compatibility
_gmail_client = None

def get_gmail_client() -> GmailClient:
    """Get or create Gmail client instance."""
    global _gmail_client
    if _gmail_client is None:
        _gmail_client = GmailClient()
    return _gmail_client

def fetch_emails(time_window: str = "24h") -> List[Email]:
    """
    Fetch emails using the global Gmail client.
    
    Args:
        time_window: Time window to fetch emails from (e.g., "24h", "7d")
        
    Returns:
        List of Email objects
    """
    try:
        client = get_gmail_client()
        return client.fetch_emails(time_window)
    except Exception as e:
        error_msg = f"Error in fetch_emails: {e}"
        print(error_msg)
        
        # Provide helpful debugging information
        import os
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        cred_path = os.path.join(project_root, "credentials.json")
        token_path = os.path.join(project_root, "token.json")
        
        print(f"Looking for credentials at: {cred_path}")
        print(f"Looking for token at: {token_path}")
        print(f"Credentials file exists: {os.path.exists(cred_path)}")
        print(f"Token file exists: {os.path.exists(token_path)}")
        
        # Re-raise the exception to make authentication failures visible
        raise Exception(f"Gmail authentication failed: {e}")
        
        # Note: Removed dummy data fallback to ensure real authentication is required

def send_reply(email_id: str, reply_text: str) -> bool:
    """
    Send a reply to an email using the global Gmail client.
    
    Args:
        email_id: ID of the email to reply to
        reply_text: Text content of the reply
        
    Returns:
        True if reply sent successfully, False otherwise
    """
    try:
        client = get_gmail_client()
        return client.send_reply(email_id, reply_text)
    except Exception as e:
        print(f"Error in send_reply: {e}")
        return False
