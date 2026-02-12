"""
Main entry point for InboxSieve web UI.
Run this to launch the local web application.
"""

import os
import sys
import argparse
import uvicorn
import logging
from pathlib import Path

# Configure logging before other imports
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    """Main entry point for InboxSieve Web UI."""
    parser = argparse.ArgumentParser(description="InboxSieve Web UI")
    parser.add_argument("--mock", action="store_true", help="Run in mock mode with simulated data")
    args = parser.parse_args()

    # Check for credentials using pathlib
    config_dir = Path("config")
    creds_exist = (config_dir / "credentials.json").exists()
    token_exists = (config_dir / "token.pickle").exists()

    if args.mock:
        # Set mock mode in global context
        import src.app_context
        src.app_context.is_mock_mode = True
        logger.info("Mock mode enabled via --mock flag.")
    elif not creds_exist and not token_exists:
        logger.error("Invalid arguments - No credentials and no mock flag")
        return

    host = os.environ.get("INBOXSIEVE_HOST", "127.0.0.1")
    port = int(os.environ.get("INBOXSIEVE_PORT", "5000"))
    logger.info("Starting InboxSieve Web UI on http://%s:%s", host, port)
    
    # Import app after configuring context to ensure it picks up any potential early state if needed
    # though context is imported at runtime in web_app typically.
    from src.web_app import app
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
