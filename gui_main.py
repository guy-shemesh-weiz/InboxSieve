#!/usr/bin/env python3
"""
Main entry point for InboxSieve web UI.
Run this to launch the local web application.
"""

import os

from src.web_app import create_app


def main() -> None:
    app = create_app()
    host = os.environ.get("INBOXSIEVE_HOST", "127.0.0.1")
    port = int(os.environ.get("INBOXSIEVE_PORT", "5000"))
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
