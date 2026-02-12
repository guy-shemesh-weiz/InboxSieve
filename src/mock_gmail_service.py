import logging
import time
import random
from typing import List, Optional, Dict
from datetime import datetime, timedelta
from src.rule_engine import EmailMetadata

logger = logging.getLogger(__name__)

LABELS_BY_NAME = {
    "INBOX": "INBOX",
    "SENT": "SENT",
    "SPAM": "SPAM",
    "TRASH": "TRASH",
    "Finance": "Label_1",
    "Receipts": "Label_2",
}
LABEL_LOOKUP = {label_id: name for name, label_id in LABELS_BY_NAME.items()}

class MockGmailService:
    """
    Mock implementation of GmailService for testing and demonstration.
    Generates fake data and logs actions without calling Gmail API.
    """

    def __init__(self, credentials_file: str = None, token_file: str = None):
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.service = None  # No real service
        logger.info("Initialized MockGmailService")

    def authenticate(self):
        pass

    def _generate_mock_data(self, count: int = 20, mailbox: str = 'inbox') -> List[EmailMetadata]:
        """Generate fake email data for mock mode."""
        senders = [
            "support@amazon.com", "billing@netflix.com", "newsletter@tech.com",
            "friend@example.com", "recruiter@linkedin.com", "alert@bank.com",
            "promo@shop.com", "notifications@github.com", "info@conference.org"
        ]
        subjects = [
            "Your order has shipped", "Subscription renewal", "Weekly Digest",
            "Hey, catching up?", "Job opportunity", "Security Alert",
            "50% Off Sale", "New comment on issue", "Call for papers"
        ]
        
        mock_emails = []
        for i in range(count):
            msg_id = f"mock_{int(time.time())}_{i}"
            sender = random.choice(senders)
            subject = random.choice(subjects)
            date_obj = datetime.now() - timedelta(days=random.randint(0, 30))
            date_str = date_obj.strftime("%a, %d %b %Y %H:%M:%S +0000")
            
            mock_emails.append(EmailMetadata(
                id=msg_id,
                subject=f"{subject} {i+1}",
                sender=sender,
                recipients=["me@example.com"],
                body_snippet=f"This is a mock email body for {subject}. Random value: {random.randint(1, 100)}.",
                labels=["UNREAD", "INBOX"] if mailbox == 'inbox' else ["SENT"],
                size=random.randint(1000, 500000),
                mailbox=mailbox,
                date=date_str
            ))
        return mock_emails

    def fetch_messages(self, query: str = '', max_results: int = 10, mailbox: str = 'inbox'):
        """Yield mock messages."""
        for email in self._generate_mock_data(max_results if max_results > 0 else 10, mailbox):
            yield email

    def list_message_ids(self, query: str = '', max_results: int = 10, mailbox: str = 'inbox') -> List[str]:
        """Return mock message IDs."""
        return [e.id for e in self._generate_mock_data(max_results if max_results > 0 else 10, mailbox)]
    
    def get_message_metadata(self, message_id: str, mailbox: str) -> Optional[EmailMetadata]:
        """Return a single mock message."""
        email = self._generate_mock_data(1, mailbox)[0]
        email.id = message_id
        return email

    def get_message_metadata_minimal(self, message_id: str, mailbox: str) -> Optional[EmailMetadata]:
        """Return minimal mock metadata."""
        return self.get_message_metadata(message_id, mailbox)

    def fetch_batch_metadata_minimal(self, message_ids: List[str], mailbox: str) -> List[EmailMetadata]:
        """Return batch of mock metadata."""
        results = []
        for mid in message_ids:
            email = self._generate_mock_data(1, mailbox)[0]
            email.id = mid 
            results.append(email)
        return results

    def get_message_full_text(self, message_id: str) -> str:
        return f"Mock full text for {message_id}"
    
    def apply_labels(self, message_id: str, label_ids: List[str]) -> bool:
        return self._log_action("Applied labels %s to %s", label_ids, message_id)
    
    def archive_message(self, message_id: str) -> bool:
        return self._log_action("Archived %s", message_id)
    
    def mark_as_read(self, message_id: str) -> bool:
        return self._log_action("Marked %s as read", message_id)
    
    def get_labels(self) -> Dict[str, str]:
        return dict(LABELS_BY_NAME)

    def get_label_lookup(self) -> Dict[str, str]:
        return dict(LABEL_LOOKUP)

    def create_label(self, label_name: str) -> Optional[str]:
        logger.info("Mock: Created label %s", label_name)
        return f"MockLabel_{label_name}"
    
    def delete_message(self, message_id: str) -> bool:
        return self._log_action("Deleted %s", message_id)

    def mark_as_spam(self, message_id: str) -> bool:
        return self._log_action("Marked %s as spam", message_id)
    
    def download_message(self, message_id: str, output_dir: str = 'downloads') -> bool:
        return self._log_action("Downloaded %s to %s", message_id, output_dir)

    @staticmethod
    def _log_action(message: str, *args) -> bool:
        logger.info("Mock: " + message, *args)
        return True
