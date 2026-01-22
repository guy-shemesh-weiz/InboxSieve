"""
Main entry point for InboxSieve web UI.
Run this to launch the local web application.
"""

import os
import uvicorn
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if __name__ == "__main__":
    host = os.environ.get("INBOXSIEVE_HOST", "127.0.0.1")
    port = int(os.environ.get("INBOXSIEVE_PORT", "5000"))
    logger.info("Starting InboxSieve Web UI on http://%s:%s", host, port)
    uvicorn.run("src.web_app:app", host=host, port=port, reload=False)
