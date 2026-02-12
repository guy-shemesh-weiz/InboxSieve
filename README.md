# InboxSieve

InboxSieve is a lightweight Gmail organizer with a slim web UI and Python backend. It pulls only email metadata by default, lets you preview rule impact safely, and applies changes to Gmail when you are ready.

## What it does

- Caches Gmail metadata locally (IDs, participants, subject, labels, size, date) and auto-starts a background refresh on launch.
- Unified status line shows fetch and apply progress (one at a time) with an Abort button and live polling; you can stop, restart, or clear the cache.
- Interactive pie/filters to explore cached email (sender, recipient, label, mailbox, size buckets).
- Rule builder with multiple conditions and actions; ordering controls with refresh to keep the list in sync.
- Dry-run preview with per-rule stats (count/percent/bytes) before applying.
- **:sparkles:AI Rules Creator**: Generate rule suggestions based on a natural language description (uses OpenAI ChatGPT).
- Actions: label, archive, mark read, download, trash (move to Gmail Trash), spam (move to Spam). Trash and Spam are mutually exclusive.
- Rule data stored in `config/rules.yaml`; cached metadata stored in `config/emails.parquet`; actions logged to `config/audit.log`.

## Setup

1) Create and activate a virtualenv (recommended):
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2) Add Gmail API credentials:
- Place `credentials.json` under `config/`.
- The first run will create `config/token.pickle` after consent. Use Gmail scopes that allow modify/trash/spam if you plan to apply rules.

3) Add OpenAI API Key (Optional):
- Set the `OPENAI_API_KEY` environment variable to enable the AI Rules Creator.
```bash
export OPENAI_API_KEY="your-key-here"
```

See [INSTALL.md](INSTALL.md) for Google Cloud and AI setup details.

## Running the app

```bash
source venv/bin/activate
python main.py  # opens http://127.0.0.1:5000 by default
```

### Mock Mode

If you don't have Gmail credentials, you can run the app in simulation mode using the `--mock` flag. This uses generated fake data and logs actions without contacting Google APIs.

```bash
python main.py --mock
```

If neither credentials nor the `--mock` flag are present, the application will fail to start.

Environment:
- `INBOXSIEVE_HOST` and `INBOXSIEVE_PORT` override the listen address/port.

On startup InboxSieve begins a background metadata refresh (Inbox + Sent, all results). You can change the query/mailbox/max results and restart or stop the refresh from **Manage**.
After a successful Google login, InboxSieve clears local cache and immediately kicks off a fresh background refresh.

## Using the UI

- **Manage**: Start/stop background refresh, watch live progress, clear cache (forces a full pull next run).
- **Preview**: Browse cached metadata, run rules in dry or apply mode, and see per-rule stats (counts/percent/bytes). The global status bar remains visible while refreshing.
- **Rules**: Create/edit rule conditions (from/to/subject/labels/mailbox/size buckets), choose a single legend metric for the pie, and pick actions (label/archive/mark read/download/trash/spam).
- **✨ AI Creator**: Found on the Rules page. Describe your intent (e.g., "Find newsletter spam") to get AI-generated suggestions, see their impact, and add them to your list.

Only matched messages fetch full content when an action needs it; metadata pulls remain fast and incremental, and cached messages are reused.

## Tests

```bash
source venv/bin/activate
pytest -q
```

## Notes

- In mock mode, cached metadata is cleared before refresh starts, so mock data does not accumulate across restarts.
- Clearing cache removes local metadata; start a refresh afterward to repopulate.
- The app writes download attachments and message bodies to `downloads/`.
- If you see Gmail permission errors, re-authorize with scopes that include modify/trash/spam. Test with dry-run first when adjusting scopes.

## Screenshots

**Rules**
![Rules](screenshots/Rules%20window.png)
- Build conditions/actions, reorder, and edit rules inline. The unified status line stays visible at the top.

**AI Rules Assistant**
![AI Rules Assistant](screenshots/AI%20Rules%20Assistant.png)
- Describe intent in plain English, preview impact, and add suggested rules.

**Run Rules**
![Run Rules](screenshots/Run%20Rules%20window.png)
- Dry-run results with per-rule stats; apply rules to Gmail when ready. Live status shows progress and supports abort.

**Manage Cache**
![Manage Cache](screenshots/Manage%20cache%20window.png)
- Start/stop background refresh, adjust query/mailbox, view progress, or clear cached metadata.

**Add Rule**
![Add Rule](screenshots/Add%20rule%20window.png)
- Quick form to create or edit a rule inline.

**Audit**
![Audit](screenshots/Audit%20window.png)
- View the audit log of applied actions.

## Developer's Manual

**Architecture & Decisions**

1.  **Python-Centric Design**:
    -   *Why?* To keep the stack simple and maintainable by a single developer or small team familiar with Python. Logic resides in one place (backend) rather than split between a complex React frontend and an API.
    -   *Result*: The UI is server-side rendered (SSR) using Jinja2 templates. Interactivity is added via lightweight vanilla JavaScript (`static/rules.js`), avoiding the build complexity of npm/webpack.
    -   *UI shell choice*: We ship the GUI in the browser because experiments with desktop Python GUI toolkits were slower, less consistent across platforms, and looked worse than the web UI.

2.  **Local Caching (Parquet)**:
    -   *Why?* Gmail API rate limits are strict. Fetching the entire inbox for every rule test is too slow.
    -   *Solution*: We fetch metadata *once* (background thread), store it in a fast columnar format (`emails.parquet`), and run all rule logic against this local cache. This makes the UI instant and rule testing 100% safe (dry-run).

3.  **FastAPI Migration**:
    -   Originally built with Flask, the app was migrated to FastAPI to leverage modern async capabilities, better performance (ASGI), and automatic data validation, positioning it well for future extensions (like real-time WebSocket updates).

4.  **AI Integration**:
    -   The AI service is stateless and decoupled. It receives a *summary* of the data (top senders, size stats) rather than the raw emails, preserving privacy while enabling context-aware suggestions.

***
