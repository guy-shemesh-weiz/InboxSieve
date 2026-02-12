import os
import shutil
import tempfile
from pathlib import Path
import pytest
import httpx

# Import app and config_manager from src.web_app
# We need to patch config_manager BEFORE importing app if it initializes things at module level,
# but here we can just patch the instance used in the app.
from src.web_app import app, config_manager, live_emails, live_emails_lock, _get_refresh_state, _background_refresh

@pytest.fixture
def mock_env():
    # Create a temporary directory for config
    tmp_dir = tempfile.mkdtemp()
    
    # Configure config_manager to use this temp dir
    original_config_dir = config_manager.config_dir
    original_token_file = config_manager.token_file
    original_rules_file = config_manager.rules_file
    original_emails_file = config_manager.emails_file
    original_audit_file = getattr(config_manager, "audit_file", None)
    original_env_flag = os.environ.get("INBOXSIEVE_DISABLE_AUTO_REFRESH")
    tmp_path = Path(tmp_dir)
    
    config_manager.config_dir = tmp_dir
    config_manager.rules_file = str(tmp_path / "rules.yaml")
    config_manager.emails_file = str(tmp_path / "emails.parquet")
    config_manager.audit_file = str(tmp_path / "audit.log")
    config_manager.token_file = str(tmp_path / "token.json")
    os.environ["INBOXSIEVE_DISABLE_AUTO_REFRESH"] = "1"
    
    # Create dummy token file to simulate logged-in state
    Path(config_manager.token_file).write_text("{}", encoding="utf-8")
        
    yield
    
    # Cleanup
    shutil.rmtree(tmp_dir)
    config_manager.config_dir = original_config_dir
    config_manager.token_file = original_token_file
    config_manager.rules_file = original_rules_file
    config_manager.emails_file = original_emails_file
    if original_audit_file is not None:
        config_manager.audit_file = original_audit_file
    if original_env_flag is None:
        os.environ.pop("INBOXSIEVE_DISABLE_AUTO_REFRESH", None)
    else:
        os.environ["INBOXSIEVE_DISABLE_AUTO_REFRESH"] = original_env_flag
    
    # Reset live_emails
    live_emails.clear()


@pytest.fixture
async def client_fixture(mock_env):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

@pytest.mark.anyio
async def test_index_loads(client_fixture):
    response = await client_fixture.get("/")
    assert response.status_code == 200
    assert "InboxSieve" in response.text
    assert "Slim Gmail rules console" in response.text

@pytest.mark.anyio
async def test_login_redirect(client_fixture):
    # Remove token file to simulate logged out
    Path(config_manager.token_file).unlink()
    response = await client_fixture.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/login"

@pytest.mark.anyio
async def test_login_page_loads(client_fixture):
    Path(config_manager.token_file).unlink()
    response = await client_fixture.get("/login")
    assert response.status_code == 200
    assert 'action="http://testserver/login"' in response.text

@pytest.mark.anyio
async def test_login_page_redirects_in_mock_mode(client_fixture):
    from unittest.mock import patch

    Path(config_manager.token_file).unlink()
    with patch("src.app_context.is_mock_mode", True):
        response = await client_fixture.get("/login", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/"

@pytest.mark.anyio
async def test_login_post_clears_cached_data(client_fixture):
    from src.rule_engine import EmailMetadata
    from unittest.mock import patch

    dummy_email = EmailMetadata(
        id="mock_123",
        sender="mock@example.com",
        recipients=["me@me.com"],
        subject="Mock message",
        body_snippet="from mock",
        labels=["INBOX"],
        date="2023-01-01",
    )

    config_manager.save_emails([dummy_email])
    with live_emails_lock:
        live_emails[dummy_email.id] = dummy_email

    with patch("src.web_app.get_gmail_service", return_value=object()), patch(
        "src.web_app._kickoff_initial_refresh"
    ) as kickoff_mock:
        response = await client_fixture.post("/login", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert _get_refresh_state()["total_cached"] == 0
    with live_emails_lock:
        assert live_emails == {}
    assert config_manager.load_emails().empty
    kickoff_mock.assert_called_once()

def test_mock_refresh_clears_existing_cache(mock_env):
    from unittest.mock import patch
    from src.rule_engine import EmailMetadata

    stale_email = EmailMetadata(
        id="stale_cached_id",
        sender="old@example.com",
        recipients=["me@me.com"],
        subject="Old cached",
        body_snippet="old",
        labels=["INBOX"],
        date="2023-01-01",
    )
    config_manager.save_emails([stale_email])
    with live_emails_lock:
        live_emails[stale_email.id] = stale_email

    with patch("src.app_context.is_mock_mode", True):
        _background_refresh(query="", mailbox="inbox", max_results=5)

    df = config_manager.load_emails()
    assert len(df) == 5
    assert "stale_cached_id" not in set(df["id"])
    with live_emails_lock:
        assert "stale_cached_id" not in live_emails

@pytest.mark.anyio
async def test_add_rule(client_fixture):
    # Clear existing rules first
    config_manager.save_rules([])
    
    response = await client_fixture.post(
        "/rules",
        data={
            "rule_name": "Test Rule",
            "cond_from": "example.com",
            "action_archive": "on",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Rule added" in response.text
    
    # Verify rule was actually saved
    rules = config_manager.load_rules()
    assert len(rules) == 1
    assert rules[0].name == "Test Rule"
    assert rules[0].conditions["from"] == "example.com"
    from src.rule_engine import ActionType
    assert rules[0].actions[0].action_type == ActionType.ARCHIVE

@pytest.mark.anyio
async def test_emails_page_loads(client_fixture):
    response = await client_fixture.get("/emails")
    assert response.status_code == 200
    assert "Run Rules" in response.text

@pytest.mark.anyio
async def test_run_rules_post_no_data(client_fixture):
    # Test the run rules endpoint (dry run) with no data
    response = await client_fixture.post("/emails/run", data={"mode": "dry"}, follow_redirects=True)
    # Should show error message about no cached emails
    assert response.status_code == 200
    assert "No cached emails to process" in response.text

@pytest.mark.anyio
async def test_manage_page_loads(client_fixture):
    response = await client_fixture.get("/manage")
    assert response.status_code == 200
    assert "Manage" in response.text

@pytest.mark.anyio
async def test_api_preview_counts(client_fixture):
    # Setup some dummy data
    from src.rule_engine import EmailMetadata
    dummy_email = EmailMetadata(
        id="123", 
        sender="test@example.com", 
        recipients=["me@me.com"], 
        subject="Hello", 
        body_snippet="world", 
        labels=[],
        date="2023-01-01"
    )
    # Inject directly into config/cache
    config_manager.save_emails([dummy_email])
    
    # We need to reload the live_emails cache which normally happens on startup/refresh
    # We can trigger it by calling the internal loader or restarting app, 
    # but here we'll just patch the internal dict since we are in the same process
    # Actually, the app has _load_live_emails which reads from file. 
    # Let's just manually populate the live_emails dict which is imported.
    from src.web_app import live_emails, live_emails_lock
    with live_emails_lock:
        live_emails["123"] = dummy_email

    response = await client_fixture.post(
        "/api/preview_counts", 
        json={"conditions": [{"type": "from", "value": "example.com"}]}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["matched"] == 1
    
    response_fail = await client_fixture.post(
        "/api/preview_counts", 
        json={"conditions": [{"type": "from", "value": "other.com"}]}
    )
    assert response_fail.json()["matched"] == 0

@pytest.mark.anyio
async def test_add_rule_validation_preserves_data(client_fixture):
    # Submit with name but no actions/conditions
    # Note: validation order checks name first, then conditions, then actions.
    # We provide name and condition, but no action to trigger action validation failure.
    response = await client_fixture.post(
        "/rules",
        data={
            "rule_name": "Incomplete Rule",
            "cond_from": "example.com",
            # No actions
        },
        follow_redirects=False, # Should not redirect
    )
    
    assert response.status_code == 200
    assert "Add at least one action" in response.text
    # Ensure the form values are preserved in the re-rendered page
    assert 'value="Incomplete Rule"' in response.text
    assert 'value="example.com"' in response.text

@pytest.mark.anyio
async def test_global_status_bar_presence(client_fixture):
    # Check index page
    response = await client_fixture.get("/")
    assert response.status_code == 200
    # Check for the unified global status bar ID
    assert 'id="global-status"' in response.text
    
    # Check emails page
    response = await client_fixture.get("/emails")
    assert response.status_code == 200
    assert 'id="global-status"' in response.text
    
    # Check that dry-run (POST) also includes it
    response = await client_fixture.post("/emails/run", data={"mode": "dry"}, follow_redirects=True)
    assert response.status_code == 200
    assert 'id="global-status"' in response.text
