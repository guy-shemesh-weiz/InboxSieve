# InboxSieve

InboxSieve is a lightweight Gmail organizer that turns Gmail labels into folder-like workflows. It helps you automatically categorize, prioritize, and archive email using flexible rules beyond what Gmail’s built-in filters conveniently support, while keeping everything searchable in Gmail.

## Why this exists

Gmail doesn’t have real folders, only labels. While Gmail filters are useful, they become limiting when you want:
- More expressive matching logic (multiple conditions, regex-like behavior)
- Consistent, hierarchical label conventions that feel like folders
- “Smart folders” that behave like saved views
- Bulk re-labeling of historical email using the same rules as new mail
- A safe way to preview rules before they affect your inbox

InboxSieve acts as a transparent rules engine on top of Gmail.

## Features

- Rule-based labeling using sender, subject, recipients, and keywords
- Auto-archive workflows with exception handling
- Folder-like label presets (Finance, School, Work, Receipts, Subscriptions)
- Dry-run mode to preview changes
- Backfill mode for historical email
- Idempotent operations to prevent duplicate labels
- Audit logs explaining what changed and why

## How it works

1. InboxSieve reads email metadata from the Gmail API.
2. Configured rules are evaluated in order.
3. An action plan is generated for each message.
4. Actions are either printed (dry-run) or applied to Gmail.
