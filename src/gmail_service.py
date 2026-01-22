"""
Gmail API service for fetching messages and applying rules.
Handles OAuth2 authentication and Gmail API interactions.
"""

import os
import pickle
from typing import List, Optional, Dict, Any
import logging
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient import discovery

from src.rule_engine import EmailMetadata

logger = logging.getLogger(__name__)


class GmailService:
    """
    Wrapper around Gmail API.
    Manages authentication and provides methods to fetch/modify emails.
    """
    
    SCOPES = ['https://www.googleapis.com/auth/gmail.modify']
    
    def __init__(self, credentials_file: str = 'config/credentials.json', token_file: str = 'config/token.pickle'):
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.service = None
        self.authenticate()
    
    def authenticate(self):
        """Authenticate with Gmail API using OAuth2."""
        creds = None
        
        # Load saved token if available
        if os.path.exists(self.token_file):
            with open(self.token_file, 'rb') as token:
                creds = pickle.load(token)
        
        # Refresh or create new credentials
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        elif not creds or not creds.valid:
            if os.path.exists(self.credentials_file):
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file, self.SCOPES)
                creds = flow.run_local_server(port=0)
                
                # Save token for next run
                with open(self.token_file, 'wb') as token:
                    pickle.dump(creds, token)
            else:
                raise FileNotFoundError(
                    f"Credentials file not found: {self.credentials_file}\n"
                    "Download from Google Cloud Console and save as credentials.json"
                )
        
        self.service = discovery.build('gmail', 'v1', credentials=creds)
    
    def fetch_messages(self, query: str = '', max_results: int = 10, mailbox: str = 'inbox'):
        """
        Fetch messages matching query from a specific mailbox.
        
        Args:
            query: Gmail search query (e.g., 'from:user@example.com')
            max_results: Maximum messages to fetch
            mailbox: The mailbox to fetch from (e.g., 'inbox', 'sent')
            
        Yields:
            EmailMetadata objects
        """
        if not self.service:
            raise RuntimeError("Not authenticated with Gmail API")
        
        full_query = f"in:{mailbox} {query}"

        try:
            remaining = max_results if max_results > 0 else None
            page_token = None
            while True:
                page_size = 100
                if remaining is not None:
                    page_size = min(page_size, remaining)
                results = self.service.users().messages().list(
                    userId='me',
                    q=full_query,
                    maxResults=page_size,
                    pageToken=page_token
                ).execute()

                messages = results.get('messages', [])
                for msg in messages:
                    metadata = self.get_message_metadata(msg['id'], mailbox)
                    if metadata:
                        yield metadata
                    if remaining is not None:
                        remaining -= 1
                        if remaining <= 0:
                            return

                page_token = results.get('nextPageToken')
                if not page_token:
                    return
            
        except Exception:
            logger.exception("Error fetching messages")
            return []

    def list_message_ids(self, query: str = '', max_results: int = 10, mailbox: str = 'inbox') -> List[str]:
        """Return message IDs for a query without fetching full metadata."""
        if not self.service:
            raise RuntimeError("Not authenticated with Gmail API")

        full_query = f"in:{mailbox} {query}"
        try:
            ids = []
            remaining = max_results if max_results > 0 else None
            page_token = None
            while True:
                page_size = 500
                if remaining is not None:
                    page_size = min(page_size, remaining)
                results = self.service.users().messages().list(
                    userId='me',
                    q=full_query,
                    maxResults=page_size,
                    pageToken=page_token
                ).execute()
                messages = results.get('messages', [])
                for msg in messages:
                    ids.append(msg['id'])
                    if remaining is not None:
                        remaining -= 1
                        if remaining <= 0:
                            return ids
                page_token = results.get('nextPageToken')
                if not page_token:
                    return ids
        except Exception:
            logger.exception("Error listing messages")
            return []
    
    def get_message_metadata(self, message_id: str, mailbox: str) -> Optional[EmailMetadata]:
        """Fetch full message details and extract metadata."""
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()
            
            headers = message['payload'].get('headers', [])
            header_dict = {h['name']: h['value'] for h in headers}
            
            subject = header_dict.get('Subject', '(no subject)')
            sender = header_dict.get('From', '(unknown)')
            recipients = [h.strip() for h in header_dict.get('To', '').split(',') if h.strip()]
            
            # Extract body snippet
            body_snippet = message.get('snippet', '')
            
            # Get labels
            labels = message.get('labelIds', [])
            
            # Get size estimate
            size = message.get('sizeEstimate', 0)

            return EmailMetadata(
                id=message_id,
                subject=subject,
                sender=sender,
                recipients=recipients,
                body_snippet=body_snippet,
                labels=labels,
                size=size,
                mailbox=mailbox
            )
        except Exception:
            logger.exception("Error getting message metadata %s", message_id)
            return None

    def get_message_metadata_minimal(self, message_id: str, mailbox: str) -> Optional[EmailMetadata]:
        """Fetch minimal metadata (sender, recipients, date, size, labels)."""
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='metadata',
                metadataHeaders=['From', 'To', 'Date', 'Subject']
            ).execute()

            return self._parse_minimal_metadata(message, mailbox)
        except Exception:
            logger.exception("Error getting minimal metadata %s", message_id)
            return None

    def fetch_batch_metadata_minimal(self, message_ids: List[str], mailbox: str) -> List[EmailMetadata]:
        """Fetch metadata for multiple messages using a batch request."""
        if not message_ids:
            return []

        results = []
        
        def callback(request_id, response, exception):
            if exception:
                logger.error("Error in batch request for %s: %s", request_id, exception)
            else:
                metadata = self._parse_minimal_metadata(response, mailbox)
                if metadata:
                    results.append(metadata)

        batch = self.service.new_batch_http_request(callback=callback)
        
        for mid in message_ids:
            batch.add(self.service.users().messages().get(
                userId='me',
                id=mid,
                format='metadata',
                metadataHeaders=['From', 'To', 'Date', 'Subject']
            ), request_id=mid)
        
        try:
            batch.execute()
        except Exception:
            logger.exception("Batch execution error")
            
        return results

    def _parse_minimal_metadata(self, message: Dict[str, Any], mailbox: str) -> Optional[EmailMetadata]:
        """Helper to parse raw message dict into EmailMetadata."""
        try:
            message_id = message.get('id')
            headers = message.get('payload', {}).get('headers', [])
            header_dict = {h['name']: h['value'] for h in headers}

            subject = header_dict.get('Subject', '')
            sender = header_dict.get('From', '(unknown)')
            recipients = [h.strip() for h in header_dict.get('To', '').split(',') if h.strip()]
            date = header_dict.get('Date', '')
            labels = message.get('labelIds', [])
            size = message.get('sizeEstimate', 0)
            snippet = message.get('snippet', '')

            return EmailMetadata(
                id=message_id,
                subject=subject,
                sender=sender,
                recipients=recipients,
                body_snippet=snippet,
                labels=labels,
                size=size,
                mailbox=mailbox,
                date=date
            )
        except Exception:
            logger.exception("Error parsing metadata")
            return None
    
    def get_message_full_text(self, message_id: str) -> str:
        """
        Extract full text content from a message (skip attachments/images).
        Useful for rule testing and indexing.
        """
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()
            
            payload = message['payload']
            text = ''
            
            # Extract text from headers
            headers = payload.get('headers', [])
            header_dict = {h['name']: h['value'] for h in headers}
            text += header_dict.get('Subject', '') + ' '
            text += header_dict.get('From', '') + ' '
            text += header_dict.get('To', '') + ' '
            
            # Extract body text (skip attachments)
            text += self._extract_text_from_parts(payload)
            
            return text.lower()
        except Exception:
            logger.exception("Error getting full text for %s", message_id)
            return ''
    
    @staticmethod
    def _extract_text_from_parts(payload, part_list=None) -> str:
        """Recursively extract text content from message parts (skip attachments)."""
        if part_list is None:
            part_list = []
        
        if 'parts' in payload:
            for part in payload['parts']:
                part_list = GmailService._extract_text_from_parts(part, part_list)
        else:
            # Only extract plain text parts
            mime_type = payload.get('mimeType', '')
            if 'text/plain' in mime_type or 'text/html' in mime_type:
                if 'data' in payload.get('body', {}):
                    import base64
                    data = payload['body']['data']
                    text = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    part_list.append(text)
        
        return ' '.join(part_list)
    
    def apply_labels(self, message_id: str, label_ids: List[str]) -> bool:
        """Add labels to a message."""
        try:
            self.service.users().messages().modify(
                userId='me',
                id=message_id,
                body={'addLabelIds': label_ids}
            ).execute()
            return True
        except Exception:
            logger.exception("Error applying labels to %s", message_id)
            return False
    
    def archive_message(self, message_id: str) -> bool:
        """Archive a message (remove from INBOX)."""
        try:
            self.service.users().messages().modify(
                userId='me',
                id=message_id,
                body={'removeLabelIds': ['INBOX']}
            ).execute()
            return True
        except Exception:
            logger.exception("Error archiving %s", message_id)
            return False
    
    def mark_as_read(self, message_id: str) -> bool:
        """Mark message as read."""
        try:
            self.service.users().messages().modify(
                userId='me',
                id=message_id,
                body={'removeLabelIds': ['UNREAD']}
            ).execute()
            return True
        except Exception:
            logger.exception("Error marking %s as read", message_id)
            return False
    
    def get_labels(self) -> Dict[str, str]:
        """Get all available labels in the account (Name -> ID)."""
        try:
            results = self.service.users().labels().list(userId='me').execute()
            labels = {}
            for label in results.get('labels', []):
                labels[label['name']] = label['id']
            return labels
        except Exception:
            logger.exception("Error fetching labels")
            return {}

    def get_label_lookup(self) -> Dict[str, str]:
        """Get mapping of Label ID -> Label Name."""
        try:
            results = self.service.users().labels().list(userId='me').execute()
            lookup = {}
            for label in results.get('labels', []):
                lookup[label['id']] = label['name']
            return lookup
        except Exception:
            logger.exception("Error fetching labels for lookup")
            return {}

    def create_label(self, label_name: str) -> Optional[str]:
        """Create a new label and return its ID."""
        label = {
            'name': label_name,
            'labelListVisibility': 'labelShow',
            'messageListVisibility': 'show',
        }
        try:
            created_label = self.service.users().labels().create(userId='me', body=label).execute()
            return created_label['id']
        except Exception:
            logger.exception("Error creating label")
            return None
    
    def delete_message(self, message_id: str) -> bool:
        """Delete a message permanently."""
        try:
            self.service.users().messages().trash(
                userId='me',
                id=message_id
            ).execute()
            return True
        except Exception:
            logger.exception("Error deleting %s", message_id)
            return False

    def mark_as_spam(self, message_id: str) -> bool:
        """Move a message to Spam (adds SPAM label)."""
        try:
            self.service.users().messages().modify(
                userId='me',
                id=message_id,
                body={'addLabelIds': ['SPAM']}
            ).execute()
            return True
        except Exception:
            logger.exception("Error marking %s as spam", message_id)
            return False
    
    def download_message(self, message_id: str, output_dir: str = 'downloads') -> bool:
        """
        Download a message to local file system.
        Saves as .eml file (standard email format).
        """
        import os
        import base64
        
        try:
            # Create downloads directory if it doesn't exist
            os.makedirs(output_dir, exist_ok=True)
            
            # Fetch the full message
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='raw'
            ).execute()
            
            # Get headers for filename
            msg_full = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()
            
            headers = msg_full['payload'].get('headers', [])
            header_dict = {h['name']: h['value'] for h in headers}
            
            subject = header_dict.get('Subject', 'email').replace('/', '_').replace('\\', '_')[:50]
            sender = header_dict.get('From', 'unknown').replace('<', '').replace('>', '').replace('/', '_')[:30]
            
            # Decode the raw message
            msg_str = base64.urlsafe_b64decode(message['raw']).decode('utf-8')
            
            # Save to file
            filename = f"{output_dir}/{sender}_{subject}_{message_id}.eml"
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(msg_str)
            
            logger.info("Downloaded email to %s", filename)
            return True
        except Exception:
            logger.exception("Error downloading %s", message_id)
            return False
