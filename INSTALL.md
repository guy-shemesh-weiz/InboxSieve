# InboxSieve - Gmail Rules Engine with Web UI

InboxSieve is a lightweight Gmail organizer that turns labels into folder-like workflows. The backend stays in Python, and the UI is a slim local web app.

## Quick Start

### Prerequisites

- Python 3.8+ (3.10 recommended)
- Gmail account with API access (see setup below)

### Install

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Gmail API setup

1. Go to Google Cloud Console.
2. Create a new project.
3. Enable the Gmail API.
4. Create an OAuth 2.0 Client ID (Desktop Application).
5. Download the JSON credentials.
6. Save as `config/credentials.json`.
7. Add trusted test users (if your app is not yet verified):
   - In Google Cloud Console, open “APIs & Services” → “OAuth consent screen”.
   - Set publishing status to **Testing**.
   - Under “Test users”, add the Gmail accounts you will sign in with (e.g., your own and any collaborators).
   - Save and re-run the app; only listed test users can consent while the app is unverified.

### AI Setup (Optional)

To enable the AI Rules Creator, you need an OpenAI API key.

1. Get an API key from [OpenAI Platform](https://platform.openai.com/).
2. Set it as an environment variable:
   ```bash
   export OPENAI_API_KEY="your-key-here"
   ```

### Run the web UI

```bash
source venv/bin/activate
python main.py
```

Open `http://127.0.0.1:5000`. Override host/port with `INBOXSIEVE_HOST`/`INBOXSIEVE_PORT`.

### Tests

```bash
source venv/bin/activate
pytest
```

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
├── main.py              # Web UI entry point
├── requirements.txt     # Python dependencies
├── src/
│   ├── web_app.py       # FastAPI app + routes/background workers
│   ├── rule_engine.py   # Core rules evaluation logic
│   ├── ai_service.py    # AI rule generation logic
│   ├── config_manager.py# Rule & audit log management
│   └── gmail_service.py # Gmail API wrapper
├── templates/           # HTML templates
├── static/              # CSS/JS
├── config/
│   ├── credentials.json     # Gmail OAuth (create from GCP)
│   ├── token.pickle         # Auth token (auto-generated)
│   ├── rules.yaml           # Saved rules
│   └── audit.log            # Audit trail
└── tests/
    ├── test_rule_engine.py  # Unit tests
    └── test_web_ui.py        # Web UI tests
```
