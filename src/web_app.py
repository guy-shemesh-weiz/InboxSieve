import os
import re
import sys
import threading
import time
import atexit
import signal
from typing import Dict, Any, List

import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify

from src.config_manager import ConfigManager
from src.rule_engine import Rule, RuleEngine, EmailMetadata
from src.gmail_service import GmailService


def _format_conditions(conditions: Dict[str, Any]) -> str:
    if not conditions:
        return "None"
    return ", ".join(f"{key}: {value}" for key, value in conditions.items())


def _format_actions(actions: List[Dict[str, Any]]) -> str:
    if not actions:
        return "None"
    readable = []
    for action in actions:
        action_type = action.get("type")
        value = action.get("value")
        if action_type == "label" and value:
            readable.append(f"label: {value}")
        else:
            readable.append(action_type)
    return ", ".join(readable)


def _parse_conditions(form: Dict[str, Any]) -> Dict[str, Any]:
    fields = {
        "from": form.get("cond_from"),
        "subject": form.get("cond_subject"),
        "to": form.get("cond_to"),
        "body_contains": form.get("cond_body"),
        "has_label": form.get("cond_label"),
        "exclude_label": form.get("cond_exclude"),
        "mailbox": form.get("cond_mailbox"),
        "size_min": form.get("cond_size_min"),
        "size_max": form.get("cond_size_max"),
    }
    parsed = {}
    for key, value in fields.items():
        if not value or value == "any":
            continue
        if key in {"size_min", "size_max"}:
            try:
                parsed[key] = int(value) * 1024  # KB to bytes
            except ValueError:
                continue
        else:
            parsed[key] = value
    return parsed


def _parse_actions(form: Dict[str, Any]) -> List[Dict[str, Any]]:
    actions = []
    labels_field = form.get("action_labels") or ""
    labels = [label.strip() for label in labels_field.split(",") if label.strip()]
    for label in labels:
        actions.append({"type": "label", "value": label})
    if form.get("action_archive"):
        actions.append({"type": "archive"})
    if form.get("action_read"):
        actions.append({"type": "mark_read"})
    if form.get("action_skip"):
        actions.append({"type": "skip"})
    if form.get("action_download"):
        actions.append({"type": "download"})
    if form.get("action_delete") and not form.get("action_spam"):
        actions.append({"type": "delete"})
    if form.get("action_spam") and not form.get("action_delete"):
        actions.append({"type": "spam"})
    return actions


def _match_pattern(text: str, pattern: str) -> bool:
    if pattern.startswith("regex:"):
        try:
            regex_pattern = pattern[6:]
            return bool(re.search(regex_pattern, text, re.IGNORECASE))
        except re.error:
            return False
    return pattern.lower() in text.lower()


def _normalize_list(entries: Any) -> List[Any]:
    if entries is None:
        return []
    if isinstance(entries, str):
        return [entries] if entries else []
    if isinstance(entries, (list, tuple, set)):
        return list(entries)
    if hasattr(entries, "tolist"):
        try:
            return list(entries.tolist())
        except Exception:
            return [entries]
    return [entries]


def _apply_condition(df: "pd.DataFrame", condition_type: str, condition_value: Any) -> "pd.Series":
    if condition_type == "from":
        return df["sender"].fillna("").apply(lambda val: _match_pattern(str(val), condition_value))
    if condition_type == "subject":
        return df["subject"].fillna("").apply(lambda val: _match_pattern(str(val), condition_value))
    if condition_type == "to":
        return df["recipients"].fillna("").apply(
            lambda recipients: any(_match_pattern(str(recipient), condition_value) for recipient in _normalize_list(recipients))
        )
    if condition_type == "has_label":
        return df["labels"].fillna("").apply(lambda labels: condition_value in _normalize_list(labels))
    if condition_type == "exclude_label":
        return df["labels"].fillna("").apply(lambda labels: condition_value not in _normalize_list(labels))
    if condition_type == "body_contains":
        return df["body_snippet"].fillna("").apply(lambda val: _match_pattern(str(val), condition_value))
    if condition_type == "mailbox":
        return df["mailbox"].fillna("").apply(lambda val: str(val).upper() == str(condition_value).upper())
    if condition_type == "size_min":
        return df["size"].fillna(0).apply(lambda val: float(val) >= float(condition_value))
    if condition_type == "size_max":
        return df["size"].fillna(0).apply(lambda val: float(val) <= float(condition_value))
    return df.index.to_series().apply(lambda _: True)


def _apply_conditions(df: "pd.DataFrame", conditions: List[Dict[str, Any]]) -> "pd.DataFrame":
    filtered = df
    for condition in conditions:
        condition_type = condition.get("type")
        condition_value = condition.get("value")
        if not condition_type or not condition_value:
            continue
        mask = _apply_condition(filtered, condition_type, condition_value)
        filtered = filtered[mask]
    return filtered


def _extract_domain(value: str) -> str:
    if "@" in value:
        return value.split("@")[-1].strip(" >")
    return value


def _explode_list_column(df: "pd.DataFrame", column: str) -> "pd.Series":
    return df[column].fillna("").apply(_normalize_list).explode()


def _breakdown(df: "pd.DataFrame", criterion: str, limit: int = 6) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    if criterion == "from":
        series = df["sender"].fillna("").apply(lambda value: _extract_domain(str(value))).replace("", "Unknown")
    elif criterion == "sender":
        series = df["sender"].fillna("").replace("", "Unknown")
    elif criterion == "to":
        series = _explode_list_column(df, "recipients").apply(lambda value: _extract_domain(str(value))).replace("", "Unknown")
    elif criterion == "recipient":
        series = _explode_list_column(df, "recipients").replace("", "Unknown")
    elif criterion == "has_label":
        series = _explode_list_column(df, "labels").replace("", "Unknown")
    elif criterion == "size_bucket":
        def bucket(val):
            kb = float(val) / 1024.0
            if kb < 100:
                return "<100KB"
            if kb < 500:
                return "100-500KB"
            if kb < 1024:
                return "0.5-1MB"
            if kb < 5120:
                return "1-5MB"
            return ">5MB"
        series = df["size"].fillna(0).apply(bucket)
    else:
        return []

    key_df = pd.DataFrame({
        "key": series,
        "size": df["size"].reindex(series.index).fillna(0)
    })
    grouped = key_df.groupby("key").agg(count=("key", "size"), bytes=("size", "sum")).sort_values("count", ascending=False)
    if grouped.empty:
        return []

    buckets = []
    for label, row in grouped.head(limit).iterrows():
        buckets.append({
            "label": str(label),
            "value": str(label),
            "count": int(row["count"]),
            "size_bytes": float(row["bytes"]),
            "selectable": True
        })
    if len(grouped) > limit:
        other = grouped.iloc[limit:]
        buckets.append({
            "label": "Other",
            "value": None,
            "count": int(other["count"].sum()),
            "size_bytes": float(other["bytes"].sum()),
            "selectable": False
        })
    return buckets


def create_app(config_dir: str = "config") -> Flask:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    template_dir = os.path.join(base_dir, "templates")
    static_dir = os.path.join(base_dir, "static")

    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    app.config["SECRET_KEY"] = os.environ.get("INBOXSIEVE_SECRET_KEY", "dev-key")

    config_manager = ConfigManager(config_dir=config_dir)
    refresh_lock = threading.Lock()
    refresh_cancel_event = threading.Event()
    live_emails_lock = threading.Lock()
    live_emails: Dict[str, EmailMetadata] = {}
    live_dirty_count = 0
    last_flush_time = time.time()
    refresh_state = {
        "running": False,
        "started_at": None,
        "finished_at": None,
        "status": "idle",
        "mailbox": None,
        "query": "",
        "max_results": 0,
        "total_expected": 0,
        "fetched": 0,
        "total_cached": 0,
        "error": None,
    }

    def _set_refresh_state(**updates):
        with refresh_lock:
            refresh_state.update(updates)

    def _get_refresh_state():
        with refresh_lock:
            return dict(refresh_state)

    def _load_live_emails():
        nonlocal live_dirty_count, last_flush_time
        df = config_manager.load_emails()
        with live_emails_lock:
            live_emails.clear()
            if not df.empty:
                for row in df.to_dict(orient="records"):
                    live_emails[row["id"]] = EmailMetadata(**row)
            live_dirty_count = 0
            last_flush_time = time.time()

    def _get_live_df() -> pd.DataFrame:
        with live_emails_lock:
            if not live_emails:
                return pd.DataFrame()
            return pd.DataFrame([e.to_dict() for e in live_emails.values()])

    def _flush_live_emails(force: bool = False):
        nonlocal live_dirty_count, last_flush_time
        with live_emails_lock:
            now = time.time()
            if not force and live_dirty_count < 200 and (now - last_flush_time) < 15:
                return
            config_manager.save_emails(list(live_emails.values()))
            live_dirty_count = 0
            last_flush_time = now

    def _add_live_email(metadata: EmailMetadata):
        nonlocal live_dirty_count
        with live_emails_lock:
            live_emails[metadata.id] = metadata
            live_dirty_count += 1
        _flush_live_emails()

    def _background_refresh(query: str, mailbox: str, max_results: int):
        refresh_cancel_event.clear()
        _load_live_emails()
        current_df = _get_live_df()
        unique_ids = set(current_df["id"].tolist()) if not current_df.empty else set()
        _set_refresh_state(
            running=True,
            started_at=time.time(),
            finished_at=None,
            status="running",
            mailbox=mailbox,
            query=query,
            max_results=max_results,
            total_expected=max_results if max_results > 0 else 0,
            fetched=0,
            total_cached=len(unique_ids),
            error=None,
        )
        try:
            gmail_service = GmailService(
                credentials_file=config_manager.config_dir + "/credentials.json",
                token_file=config_manager.token_file,
            )
            mailboxes = ["inbox", "sent"] if mailbox == "all" else [mailbox]
            ids_by_mailbox = {}
            for mailbox_name in mailboxes:
                message_ids = gmail_service.list_message_ids(
                    query=query,
                    max_results=max_results,
                    mailbox=mailbox_name,
                )
                if refresh_cancel_event.is_set():
                    _set_refresh_state(
                        running=False,
                        finished_at=time.time(),
                        status="cancelled",
                        error="Cancelled",
                    )
                    return
                ids_by_mailbox[mailbox_name] = message_ids
            total_expected = sum(len(ids) for ids in ids_by_mailbox.values())
            overlap = sum(1 for ids in ids_by_mailbox.values() for mid in ids if mid in unique_ids)
            effective_total = max(total_expected - overlap, 0)
            if max_results > 0:
                effective_total = min(effective_total, max_results)
            _set_refresh_state(total_expected=effective_total)

            chunk_counter = 0

            for mailbox_name, message_ids in ids_by_mailbox.items():
                for message_id in message_ids:
                    if refresh_cancel_event.is_set():
                        _set_refresh_state(
                            running=False,
                            finished_at=time.time(),
                            status="cancelled",
                            error="Cancelled",
                        )
                        return
                    if message_id in unique_ids:
                        continue
                    metadata = gmail_service.get_message_metadata_minimal(message_id, mailbox_name)
                    if metadata:
                        _add_live_email(metadata)
                        unique_ids.add(metadata.id)
                        chunk_counter += 1
                    fetched_now = _get_refresh_state().get("fetched", 0) + 1
                    _set_refresh_state(fetched=fetched_now, total_cached=len(unique_ids))
                    if chunk_counter >= 100:
                        _flush_live_emails()
                        chunk_counter = 0

            _flush_live_emails(force=True)
            _set_refresh_state(
                running=False,
                finished_at=time.time(),
                status="completed",
                fetched=_get_refresh_state().get("fetched", 0),
                total_cached=len(unique_ids),
            )
        except Exception as exc:
            _set_refresh_state(
                running=False,
                finished_at=time.time(),
                status="failed",
                error=str(exc),
            )

    def _get_rules_view():
        rules = config_manager.load_rules()
        rules_view = []
        for idx, rule in enumerate(rules):
            rules_view.append({
                "index": idx,
                "name": rule.name,
                "conditions": _format_conditions(rule.conditions),
                "actions": _format_actions([a.to_dict() for a in rule.actions]),
            })
        presets = config_manager.get_label_presets()
        return rules_view, presets

    def _render_rules_tbody():
        rules_view, _ = _get_rules_view()
        return render_template("rules_table_body.html", rules=rules_view)

    def _render_index_with_form(form_data: Dict[str, Any]):
        rules_view, presets = _get_rules_view()
        return render_template("index.html", rules=rules_view, presets=presets, form_data=form_data)

    @app.context_processor
    def inject_refresh_state():
        return {"global_refresh_state": _get_refresh_state()}

    @app.get("/")
    def index():
        rules_view, presets = _get_rules_view()
        return render_template("index.html", rules=rules_view, presets=presets, form_data={})

    @app.post("/rules")
    def add_rule():
        name = (request.form.get("rule_name") or "").strip()
        conditions = _parse_conditions(request.form)
        actions = _parse_actions(request.form)

        if not name:
            flash("Rule name is required.", "error")
            return _render_index_with_form(request.form)
        if not conditions:
            flash("Add at least one condition.", "error")
            return _render_index_with_form(request.form)
        if not actions:
            flash("Add at least one action.", "error")
            return _render_index_with_form(request.form)

        rules = config_manager.load_rules()
        rules.append(Rule(name=name, conditions=conditions, actions=actions))
        config_manager.save_rules(rules)
        flash("Rule added.", "success")
        return redirect(url_for("index"))

    @app.post("/rules/<int:rule_index>/delete")
    def delete_rule(rule_index: int):
        rules = config_manager.load_rules()
        if rule_index < 0 or rule_index >= len(rules):
            flash("Rule not found.", "error")
            return redirect(url_for("index"))
        removed = rules.pop(rule_index)
        config_manager.save_rules(rules)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return _render_rules_tbody()
        flash(f"Removed rule: {removed.name}", "success")
        return redirect(url_for("index"))

    @app.post("/rules/<int:rule_index>/move")
    def move_rule(rule_index: int):
        direction = request.form.get("direction")
        rules = config_manager.load_rules()
        if rule_index < 0 or rule_index >= len(rules):
            flash("Rule not found.", "error")
            return redirect(url_for("index"))
        new_index = rule_index + (-1 if direction == "up" else 1)
        new_index = max(0, min(len(rules) - 1, new_index))
        if new_index == rule_index:
            flash("Cannot move further.", "error")
            return redirect(url_for("index"))
        rule = rules.pop(rule_index)
        rules.insert(new_index, rule)
        config_manager.save_rules(rules)
        flash(f"Moved rule to position {new_index + 1}.", "success")
        return redirect(url_for("index"))

    @app.post("/rules/reorder")
    def reorder_rules():
        try:
            from_idx = int(request.form.get("from", -1))
            to_idx = int(request.form.get("to", -1))
        except ValueError:
            return "Invalid indices", 400

        rules = config_manager.load_rules()
        if not rules:
            return "Index out of range", 400

        from_idx = max(0, min(len(rules) - 1, from_idx))
        to_idx = max(0, min(len(rules) - 1, to_idx))

        rule = rules.pop(from_idx)
        rules.insert(to_idx, rule)
        config_manager.save_rules(rules)
        return _render_rules_tbody()

    @app.get("/audit")
    def audit():
        entries = config_manager.get_audit_log(limit=200)
        return render_template("audit.html", entries=entries)

    @app.get("/emails")
    def emails():
        df = _get_live_df()
        records = []
        columns = []
        if not df.empty:
            limited = df.head(200)
            columns = list(limited.columns)
            records = limited.to_dict(orient="records")
        return render_template("emails.html", records=records, columns=columns, run_results=[], run_summary=None)

    @app.get("/manage")
    def manage():
        return render_template("manage.html", run_results=[], run_summary=None, refresh_state=_get_refresh_state())

    @app.post("/emails/refresh")
    def refresh_emails():
        payload = request.get_json(silent=True) or request.form
        query = (payload.get("query") or "").strip()
        mailbox = (payload.get("mailbox") or "inbox").lower()
        max_results = int(payload.get("max_results") or 0)

        state = _get_refresh_state()
        if state.get("running"):
            return jsonify({"ok": False, "message": "Refresh already running", "state": state}), 409

        thread = threading.Thread(
            target=_background_refresh,
            args=(query, mailbox, max_results),
            daemon=True,
        )
        thread.start()
        return jsonify({"ok": True, "state": _get_refresh_state()})

    @app.get("/emails/status")
    def refresh_status():
        return jsonify(_get_refresh_state())

    @app.post("/emails/stop")
    def stop_refresh():
        state = _get_refresh_state()
        if state.get("running"):
            refresh_cancel_event.set()
            _set_refresh_state(
                running=False,
                finished_at=time.time(),
                status="cancelled",
                error="Cancelled",
            )
        return jsonify(_get_refresh_state())

    @app.post("/emails/clear")
    def clear_cache():
        with live_emails_lock:
            live_emails.clear()
        config_manager.save_emails([])
        _set_refresh_state(total_cached=0)
        flash("Cache cleared. Start refresh to pull from Gmail.", "success")
        return redirect(url_for("manage"))

    @app.post("/emails/run")
    def run_rules():
        mode = request.form.get("mode", "dry")
        df = _get_live_df()
        if df.empty:
            flash("No cached emails to process. Refresh data first.", "error")
            return redirect(url_for("emails"))

        rules = config_manager.load_rules()
        engine = RuleEngine(rules)
        emails_to_process = [EmailMetadata(**row) for row in df.to_dict(orient="records")]
        plans = engine.evaluate_batch(emails_to_process, dry_run=(mode == "dry"))

        run_results = [p for p in plans if p["actions"]]

        if mode == "apply":
            try:
                gmail_service = GmailService(
                    credentials_file=config_manager.config_dir + "/credentials.json",
                    token_file=config_manager.token_file,
                )
                labels = gmail_service.get_labels()
                results = []
                for plan in run_results:
                    message_id = plan["email_id"]
                    success = True
                    for action in plan["actions"]:
                        if action["type"] == "label" and action.get("value"):
                            label_name = action["value"]
                            label_id = labels.get(label_name)
                            if not label_id:
                                label_id = gmail_service.create_label(label_name)
                                if label_id:
                                    labels[label_name] = label_id
                            if label_id:
                                success = success and gmail_service.apply_labels(message_id, [label_id])
                        elif action["type"] == "archive":
                            success = success and gmail_service.archive_message(message_id)
                        elif action["type"] == "mark_read":
                            success = success and gmail_service.mark_as_read(message_id)
                        elif action["type"] == "download":
                            success = success and gmail_service.download_message(message_id)
                        elif action["type"] == "delete":
                            success = success and gmail_service.delete_message(message_id)
                        elif action["type"] == "spam":
                            success = success and gmail_service.mark_as_spam(message_id)
                    config_manager.log_action(plan)
                    results.append(success)
                success_count = sum(1 for result in results if result)
                flash(f"Applied actions to {success_count}/{len(results)} emails.", "success")
            except Exception as exc:
                flash(f"Apply failed: {exc}", "error")

        preview_df = df.head(200)
        columns = list(preview_df.columns)
        records = preview_df.to_dict(orient="records")

        stats = {}
        total = len(df)
        for plan in run_results:
            rule_name = plan["matched_rule"] or "No rule"
            stats.setdefault(rule_name, {"count": 0, "bytes": 0})
            stats[rule_name]["count"] += 1
            # look up size from df
            size_match = df[df["id"] == plan["email_id"]]
            if not size_match.empty:
                stats[rule_name]["bytes"] += float(size_match.iloc[0].get("size", 0))
        stats_rows = []
        for name, payload in stats.items():
            pct = (payload["count"] / total * 100) if total else 0
            stats_rows.append({
                "rule": name,
                "count": payload["count"],
                "size_bytes": payload["bytes"],
                "percent": pct,
            })
        stats_rows.sort(key=lambda x: x["count"], reverse=True)

        summary = {
            "mode": mode,
            "matched": len(run_results),
            "total": len(df),
        }
        return render_template(
            "emails.html",
            records=records,
            columns=columns,
            run_results=run_results[:200],
            run_summary=summary,
            run_stats=stats_rows,
        )

    @app.post("/api/preview_counts")
    def preview_counts():
        df = _get_live_df()
        if df.empty:
            return jsonify({"total": 0, "matched": 0, "remaining": 0, "breakdown": []})

        payload = request.get_json(silent=True) or {}
        conditions = payload.get("conditions", [])
        total = len(df)
        remaining_df = df
        breakdown = []
        for condition in conditions:
            condition_type = condition.get("type")
            condition_value = condition.get("value")
            if not condition_type or not condition_value:
                continue
            mask = _apply_condition(remaining_df, condition_type, condition_value)
            remaining_df = remaining_df[mask]
            breakdown.append({
                "type": condition_type,
                "value": condition_value,
                "count": len(remaining_df),
            })

        matched = len(remaining_df)
        return jsonify({
            "total": total,
            "matched": matched,
            "remaining": max(total - matched, 0),
            "breakdown": breakdown,
        })

    @app.post("/api/pie_breakdown")
    def pie_breakdown():
        df = _get_live_df()
        payload = request.get_json(silent=True) or {}
        criterion = payload.get("criterion")
        conditions = payload.get("conditions", [])

        if df.empty or criterion not in {"from", "to", "has_label", "sender", "recipient", "size_bucket"}:
            return jsonify({"total": 0, "buckets": []})

        filtered = _apply_conditions(df, conditions)
        buckets = _breakdown(filtered, criterion)
        return jsonify({"total": len(filtered), "buckets": buckets})

    def _kickoff_initial_refresh():
        state = _get_refresh_state()
        if state.get("running"):
            return
        try:
            thread = threading.Thread(
                target=_background_refresh,
                args=("", "all", 0),
                daemon=True,
            )
            thread.start()
        except Exception:
            pass

    _load_live_emails()
    _kickoff_initial_refresh()
    atexit.register(lambda: _flush_live_emails(force=True))
    try:
        signal.signal(signal.SIGINT, lambda sig, frame: (_flush_live_emails(force=True), sys.exit(0)))
    except Exception:
        pass

    return app
