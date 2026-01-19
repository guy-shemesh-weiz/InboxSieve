# InboxSieve - Gmail Rules Engine with Web UI

InboxSieve is a lightweight Gmail organizer that turns labels into folder-like workflows. The backend stays in Python, and the UI is a slim local web app.

## Quick Start

### Prerequisites

- Python 3.8+
- Gmail account with API access (see setup below)

### Install

```bash
pip install -r requirements.txt
```

### Gmail API setup

1. Go to Google Cloud Console.
2. Create a new project.
3. Enable the Gmail API.
4. Create an OAuth 2.0 Client ID (Desktop Application).
5. Download the JSON credentials.
6. Save as `config/credentials.json`.

### Run the web UI

```bash
python gui_main.py
```

Open `http://127.0.0.1:5000`.

## Usage

### Add a rule

1. Open the Rules page.
2. Fill in a name, at least one condition, and at least one action.
3. Save the rule.

### Review audits and cached emails

- `Audit` shows recent rule evaluations written to `config/audit.log`.
- `Email Cache` shows cached metadata loaded from `config/emails.parquet`.

## Project structure

```
InboxSieve/
├── gui_main.py              # Web UI entry point
├── requirements.txt         # Python dependencies
├── src/
│   ├── web_app.py           # Flask app + routes
│   ├── rule_engine.py       # Core rules evaluation logic
│   ├── config_manager.py    # Rule & audit log management
│   └── gmail_service.py     # Gmail API wrapper
├── templates/               # HTML templates
├── static/                  # CSS styles
├── config/
│   ├── credentials.json     # Gmail OAuth (create from GCP)
│   ├── token.pickle         # Auth token (auto-generated)
│   ├── rules.yaml           # Saved rules
│   └── audit.log            # Audit trail
└── tests/
    ├── test_rule_engine.py  # Unit tests
    └── test_web_ui.py        # Web UI tests
```
