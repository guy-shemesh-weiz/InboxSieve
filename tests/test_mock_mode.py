from unittest.mock import patch
from src.gmail_service import get_gmail_service
from src.mock_gmail_service import MockGmailService

def test_gmail_service_mock_mode():
    # Set global mock mode context
    with patch("src.app_context.is_mock_mode", True):
        # When mock mode is True, factory should return MockGmailService
        service = get_gmail_service(credentials_file="non_existent.json", token_file="non_existent.pickle")
        
        assert isinstance(service, MockGmailService)
        assert service.service is None

        # Test data fetching
        messages = list(service.fetch_messages(max_results=5))
        assert len(messages) == 5
        assert messages[0].id.startswith("mock_")
        assert "mock email body" in messages[0].body_snippet

        # Test action simulation
        assert service.mark_as_read("mock_123") is True
        assert service.archive_message("mock_123") is True
