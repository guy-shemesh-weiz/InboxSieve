# InboxSieve

InboxSieve is a lightweight Gmail organizer with a slim web UI and Python backend. It pulls only email metadata by default, lets you preview rule impact safely, and applies changes to Gmail when you are ready.

## What it does

- Caches Gmail metadata locally (IDs, participants, subject, labels, size, date) and auto-starts a background refresh on launch.
- Live status bar shows background fetch progress; you can stop, restart, or clear the cache.
- Interactive pie/filters to explore cached email (sender, recipient, label, mailbox, size buckets).
- Rule builder with multiple conditions and actions; ordering controls with refresh to keep the list in sync.
- Dry-run preview with per-rule stats (count/percent/bytes) before applying.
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

See [INSTALL.md](INSTALL.md) for Google Cloud setup details.

## Running the app

```bash
source venv/bin/activate
python gui_main.py  # opens http://127.0.0.1:5000 by default
```

Environment:
- `INBOXSIEVE_HOST` and `INBOXSIEVE_PORT` override the listen address/port.

On startup InboxSieve begins a background metadata refresh (Inbox + Sent, all results). You can change the query/mailbox/max results and restart or stop the refresh from **Manage**.

## Using the UI

- **Manage**: Start/stop background refresh, watch live progress, clear cache (forces a full pull next run).
- **Preview**: Browse cached metadata, run rules in dry or apply mode, and see per-rule stats (counts/percent/bytes). The global status bar remains visible while refreshing.
- **Rules**: Create/edit rule conditions (from/to/subject/labels/mailbox/size buckets), choose a single legend metric for the pie, and pick actions (label/archive/mark read/download/trash/spam). Labels are comma-separated chips. Use the refresh button to reload ordering/state.

Only matched messages fetch full content when an action needs it; metadata pulls remain fast and incremental, and cached messages are reused.

## Tests

```bash
source venv/bin/activate
pytest -q
```

## Notes

- Clearing cache removes local metadata; start a refresh afterward to repopulate.
- The app writes download attachments and message bodies to `downloads/`.
- If you see Gmail permission errors, re-authorize with scopes that include modify/trash/spam. Test with dry-run first when adjusting scopes.***
