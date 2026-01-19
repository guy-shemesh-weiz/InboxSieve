# Copilot instructions for InboxSieve

Purpose

- Make AI contributors productive quickly by describing the app architecture, key files, workflows, and guardrails.

Where to start

- Read the project overview: [README.md](README.md) — it describes the core flow and quick-start commands.
- Open the desktop GUI entrypoint: [gui_main.py](gui_main.py) and the GUI module: [src/gui.py](src/gui.py) to see UI setup and event handling.
- Read the rules and config files: [config/rules.yaml](config/rules.yaml) and [src/config_manager.py](src/config_manager.py).
- Inspect the engine: [src/rule_engine.py](src/rule_engine.py) for matching, evaluation order, and idempotency.

Big picture (dataflow & responsibilities)

- GmailService ([src/gmail_service.py](src/gmail_service.py)) handles OAuth2 and all Gmail API calls (fetch, labels, modify).
- Email objects are lightweight `EmailMetadata` instances produced by `GmailService.get_message_metadata()`.
- `RuleEngine` ([src/rule_engine.py](src/rule_engine.py)) evaluates ordered `Rule` objects against `EmailMetadata` and returns an action plan.
- `ConfigManager` persists rules to `config/rules.yaml`, manages `audit.log`, and exposes `LABEL_PRESETS`.
- The desktop GUI ([src/gui.py](src/gui.py)) wires services together using tkinter: rules tab, email browser tab, and audit log viewer.

Key repo-specific conventions and patterns

- Rule evaluation: rules are evaluated in order; first matching rule wins. Preserve rule order when changing APIs or persistence.
- Pattern matching: conditions support substring and regex patterns. Regex is indicated by prefix `regex:` (see `Rule._match_pattern`).
- Actions: action dicts use `type` values `label`, `archive`, `mark_read`, `skip`; `label` actions include `value`.
- Idempotency: `RuleEngine._deduplicate_actions()` removes label actions already present on the message. Keep this behavior when adding new action types.
- Label presets: use `ConfigManager.LABEL_PRESETS` for consistent label names (Finance, School, Work, Receipts, Subscriptions).
- Auditing: every applied plan should call `ConfigManager.log_action()` so `config/audit.log` contains JSON lines describing the change.

Developer workflows & commands

- Install deps: `pip install -r requirements.txt`.
- Run desktop GUI: `python gui_main.py` (launches PySimpleGUI window).
- Run tests: `python -m pytest tests/` or `PYTHONPATH=. pytest tests/test_rule_engine.py` (tests focus on matching and idempotency).
- Gmail credentials: place `credentials.json` in `config/` per `INSTALL.md` to enable `GmailService`.

When making code changes (guardrails)

- Prefer small, reversible changes. Adding behavior that applies to Gmail must preserve `dry_run` mode and maintain audit logging.
- If adding an action that affects Gmail, ensure:
  - It integrates with `/api/apply` and the UI flow.
  - It respects idempotency semantics (do not re-apply the same effect repeatedly).
  - An audit entry is written via `ConfigManager.log_action()`.
- Preserve YAML shape for `config/rules.yaml` (top-level `rules: - name: ... conditions: ... actions: ...`). Backwards-compatible migrations only.

Tests and verification

- Unit tests live in `tests/` and cover rule matching (`tests/test_rule_engine.py`). Run them after changes.
- If you modify matching or action logic, add targeted tests that construct `EmailMetadata` objects and assert expected `evaluate()` outputs.

Examples (from repo)

- Rule with regex condition and label action (see `config/rules.yaml`):

  ```yaml
  - name: Finance
    conditions:
      from: regex:bank|paypal|stripe|amex
    actions:
      - type: label
        value: Finance
  ```

Files to inspect for context

- [gui_main.py](gui_main.py) — Desktop GUI entry point.
- [src/gui.py](src/gui.py) — PySimpleGUI window layout, event handlers, and service integration.
- [src/rule_engine.py](src/rule_engine.py) — matching, regex vs substring, action deduplication.
- [src/config_manager.py](src/config_manager.py) — rule persistence, label presets, audit logging.
- [src/gmail_service.py](src/gmail_service.py) — Gmail API integration and message extraction.
- [config/rules.yaml](config/rules.yaml) — canonical rule examples.

If anything is missing

- Tell me which runtime scripts, CI workflows, or credential steps you'd like added to this document and I will update it.

Next step

- I can run the unit tests and/or refine specific sections if you want more detail (e.g., HTTP payload shapes for each API). Please indicate preference.

# Copilot instructions for InboxSieve

Purpose

- Help contributors and AI agents quickly understand and edit InboxSieve: a lightweight Gmail rules engine that evaluates ordered rules and produces an action plan (dry-run or apply).

Where to start

- Read the project overview: [README.md](README.md). It describes the core flow: read Gmail metadata → evaluate rules in order → generate action plan → dry-run or apply.
- Inspect the Git history for design rationale in commits under `.git/` when deeper context is needed.

Key concepts (from repo)

- Rule evaluation order: rules are intentionally applied in sequence; preserve ordering when modifying logic.
- Action plan: the system generates a list of actions per message (label, archive, skip). Implementations should keep action plans idempotent.
- Modes: `dry-run` (print plan) and `backfill` (apply rules to historical mail). Changes must be reversible and logged.

Agent tasks and guardrails

- When proposing code changes, preserve idempotency and dry-run behavior. If adding side effects, include a dry-run flag and audit output.
- Keep labels and presets consistent with the README examples (Finance, School, Work, Receipts, Subscriptions). Avoid renaming label presets without updating docs.
- Prefer minimal, reversible patches (small PRs) because this project edits user mail if applied incorrectly.

Patterns to follow

- Configuration: expect rules to be declarative and ordered. Look for any rule files or config formats and keep migrations backward-compatible.
- Logging/Audit: every applied change should produce an explanation in an audit log. If adding new actions, add corresponding audit messages.

Files and places to inspect

- [README.md](README.md): authoritative summary and feature list.
- `.git/` commit history: design discussions and rationale may live in commits.

What I did when updating the repo

- Created this file to centralize guidance for AI contributors. If you already have an AI-agent doc, merge useful sections rather than replacing them.

If anything is missing

- Point me to code files (scripts, modules, or config directories) and any CI or runtime scripts; I'll extract concrete commands (run/test/build) and add them here.

Questions for you

- Are there runtime scripts, entrypoints, or CI actions I should reference (e.g., `scripts/`, `src/`, or `.github/workflows`)?
