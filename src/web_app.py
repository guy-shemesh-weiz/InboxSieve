import os
import re
import sys
import threading
import time
import signal
from typing import Dict, Any, List
from contextlib import asynccontextmanager

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from jinja2 import pass_context

from src.config_manager import ConfigManager
from src.rule_engine import Rule, RuleEngine, EmailMetadata
from src.gmail_service import GmailService
from src.ai_service import AIService

# --- Helpers ---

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

def _parse_conditions(form_data: Dict[str, Any]) -> Dict[str, Any]:
    fields = {
        "from": form_data.get("cond_from"),
        "subject": form_data.get("cond_subject"),
        "to": form_data.get("cond_to"),
        "body_contains": form_data.get("cond_body"),
        "has_label": form_data.get("cond_label"),
        "exclude_label": form_data.get("cond_exclude"),
        "mailbox": form_data.get("cond_mailbox"),
        "size_min": form_data.get("cond_size_min"),
        "size_max": form_data.get("cond_size_max"),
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

def _parse_actions(form_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    actions = []
    labels_field = form_data.get("action_labels") or ""
    labels = [label.strip() for label in labels_field.split(",") if label.strip()]
    for label in labels:
        actions.append({"type": "label", "value": label})
    if form_data.get("action_archive"):
        actions.append({"type": "archive"})
    if form_data.get("action_read"):
        actions.append({"type": "mark_read"})
    if form_data.get("action_skip"):
        actions.append({"type": "skip"})
    if form_data.get("action_download"):
        actions.append({"type": "download"})
    if form_data.get("action_delete") and not form_data.get("action_spam"):
        actions.append({"type": "delete"})
    if form_data.get("action_spam") and not form_data.get("action_delete"):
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

def _breakdown(df: "pd.DataFrame", criterion: str, limit: int = 1000) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    if criterion == "from":
        series = df["sender"].fillna("").apply(lambda value: _extract_domain(str(value))).replace("", "Unknown")
    elif criterion == "sender":
        series = df["sender"].fillna("").replace("", "Unknown")
    elif criterion == "subject":
        series = df["subject"].fillna("").replace("", "(No Subject)")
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
    total_count = grouped["count"].sum()
    threshold = total_count * 0.90
    accumulated = 0
    
    # Add buckets until we cover 90% of the data
    for label, row in grouped.iterrows():
        buckets.append({
            "label": str(label),
            "value": str(label),
            "count": int(row["count"]),
            "size_bytes": float(row["bytes"]),
            "selectable": True
        })
        accumulated += row["count"]
        if accumulated >= threshold:
            break
            
    # Add 'Other' if there is a remainder
    if accumulated < total_count:
        other_df = grouped.iloc[len(buckets):]
        buckets.append({
            "label": "Other",
            "value": None,
            "count": int(other_df["count"].sum()),
            "size_bytes": float(other_df["bytes"].sum()),
            "selectable": False
        })
        
    return buckets

# --- Configuration & Global State ---

config_manager = ConfigManager(config_dir="config")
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
    "updated_at": time.time(),
}

# --- Run Rules State ---
run_lock = threading.Lock()
run_cancel_event = threading.Event()
run_state = {
    "running": False,
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "total": 0,
    "processed": 0,
    "success": 0,
    "failed": 0,
    "current_action": "",
    "error": None,
    "updated_at": time.time(),
}

# --- Background Logic ---

def _set_refresh_state(**updates):
    updates.setdefault("updated_at", time.time())
    with refresh_lock:
        refresh_state.update(updates)

def _get_refresh_state():
    with refresh_lock:
        return dict(refresh_state)

def _set_run_state(**updates):
    updates.setdefault("updated_at", time.time())
    with run_lock:
        run_state.update(updates)

def _get_run_state():
    with run_lock:
        return dict(run_state)

def _load_live_emails():
    global live_dirty_count, last_flush_time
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
    global live_dirty_count, last_flush_time
    with live_emails_lock:
        now = time.time()
        if not force and live_dirty_count < 200 and (now - last_flush_time) < 15:
            return
        config_manager.save_emails(list(live_emails.values()))
        live_dirty_count = 0
        last_flush_time = now

def _add_live_email(metadata: EmailMetadata):
    global live_dirty_count
    with live_emails_lock:
        live_emails[metadata.id] = metadata
        live_dirty_count += 1
    _flush_live_emails()

def _calculate_plans_and_stats(df, mode="dry"):
    if df.empty:
        return [], [], {"mode": mode, "matched": 0, "total": 0}

    rules = config_manager.load_rules()
    engine = RuleEngine(rules)
    emails_to_process = [EmailMetadata(**row) for row in df.to_dict(orient="records")]
    plans = engine.evaluate_batch(emails_to_process, dry_run=(mode == "dry"))

    run_results = [p for p in plans if p["actions"]]

    stats = {}
    total = len(df)
    for plan in run_results:
        rule_name = plan["matched_rule"] or "No rule"
        stats.setdefault(rule_name, {"count": 0, "bytes": 0})
        stats[rule_name]["count"] += 1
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
        "total": total,
    }
    return run_results, stats_rows, summary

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
        label_map = gmail_service.get_label_lookup()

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
            # Filter out existing IDs to avoid unnecessary work
            ids_to_fetch = [mid for mid in message_ids if mid not in unique_ids]
            
            # Process in batches of 20 to avoid rate limits
            batch_size = 20
            for i in range(0, len(ids_to_fetch), batch_size):
                if refresh_cancel_event.is_set():
                    _set_refresh_state(
                        running=False,
                        finished_at=time.time(),
                        status="cancelled",
                        error="Cancelled",
                    )
                    return

                batch_ids = ids_to_fetch[i : i + batch_size]
                metadatas = gmail_service.fetch_batch_metadata_minimal(batch_ids, mailbox_name)
                
                for metadata in metadatas:
                    if label_map:
                        metadata.labels = [label_map.get(lbl, lbl) for lbl in metadata.labels]
                    _add_live_email(metadata)
                    unique_ids.add(metadata.id)
                    chunk_counter += 1
                
                fetched_now = _get_refresh_state().get("fetched", 0) + len(metadatas)
                _set_refresh_state(fetched=fetched_now, total_cached=len(unique_ids))
                
                if chunk_counter >= 100:
                    _flush_live_emails()
                    chunk_counter = 0
                
                # Sleep briefly to respect rate limits
                time.sleep(0.2)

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

def _background_run_rules(df: pd.DataFrame):
    run_cancel_event.clear()
    total = len(df)
    _set_run_state(
        running=True,
        status="running",
        started_at=time.time(),
        finished_at=None,
        total=total,
        processed=0,
        success=0,
        failed=0,
        current_action="Evaluating rules...",
        error=None
    )

    try:
        # 1. Evaluate all first (fast)
        run_results, _, _ = _calculate_plans_and_stats(df, mode="apply")
        
        # Filter for those with actions
        to_process = [p for p in run_results if p["actions"]]
        
        _set_run_state(total=len(to_process), processed=0, current_action="Connecting to Gmail...")
        
        if not to_process:
             _set_run_state(running=False, status="completed", current_action="No actions to apply", finished_at=time.time())
             return

        gmail_service = GmailService(
            credentials_file=config_manager.config_dir + "/credentials.json",
            token_file=config_manager.token_file,
        )
        labels = gmail_service.get_labels()
        
        for i, plan in enumerate(to_process):
            if run_cancel_event.is_set():
                _set_run_state(running=False, status="cancelled", finished_at=time.time(), processed=i, current_action="Cancelled")
                return
            
            _set_run_state(
                processed=i, 
                current_action=f"Processing {plan.get('email_subject')[:30]}..."
            )
            
            message_id = plan["email_id"]
            success = True
            
            try:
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
                with run_lock:
                    if success:
                        run_state["success"] += 1
                    else:
                        run_state["failed"] += 1
                        
            except Exception as e:
                with run_lock:
                    run_state["failed"] += 1
                    run_state["error"] = str(e)
            
            # Rate limiting
            time.sleep(0.1)

        _set_run_state(running=False, status="completed", current_action="Done", processed=len(to_process), finished_at=time.time())

    except Exception as exc:
        _set_run_state(running=False, status="failed", error=str(exc), finished_at=time.time())

def _get_rules_view():
    rules = config_manager.load_rules()
    rules_view = []
    for idx, rule in enumerate(rules):
        rules_view.append({
            "index": idx,
            "name": rule.name,
            "conditions": _format_conditions(rule.conditions),
            "actions": _format_actions([a.to_dict() for a in rule.actions]),
            "raw": rule.to_dict()
        })
    return rules_view, {}

def _kickoff_initial_refresh():
    if os.environ.get("INBOXSIEVE_DISABLE_AUTO_REFRESH"):
        return
    # Don't auto-start if not logged in
    if not os.path.exists(config_manager.token_file):
        return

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

# --- FastAPI App ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    _load_live_emails()
    _kickoff_initial_refresh()
    yield
    # Shutdown
    _flush_live_emails(force=True)

app = FastAPI(lifespan=lifespan)

# Static files
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.join(base_dir, "templates")
static_dir = os.path.join(base_dir, "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Templates
templates = Jinja2Templates(directory=template_dir)
templates.env.filters["format_actions"] = _format_actions

# Middleware
# Using basic SessionMiddleware for 'flash' messages functionality
# SECRET_KEY handled by Starlette
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("INBOXSIEVE_SECRET_KEY", "dev-key"))

# Flash message helpers for FastAPI
def flash(request: Request, message: str, category: str = "message"):
    if "_messages" not in request.session:
        request.session["_messages"] = []
    request.session["_messages"].append({"message": message, "category": category})

@pass_context
def get_flashed_messages(context, with_categories: bool = False):
    request = context["request"]
    messages = request.session.pop("_messages") if "_messages" in request.session else []
    if with_categories:
        return [(m["category"], m["message"]) for m in messages]
    return [m["message"] for m in messages]

templates.env.globals["get_flashed_messages"] = get_flashed_messages

# --- Routes ---

@app.middleware("http")
async def check_login(request: Request, call_next):
    # Allow static files and login endpoint
    if request.url.path.startswith("/static") or request.url.path == "/login" or request.url.path == "/logout":
        return await call_next(request)
    
    if not os.path.exists(config_manager.token_file):
        return RedirectResponse(url="/login")
        
    return await call_next(request)

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    rules_view, _ = _get_rules_view()
    has_ai_key = bool(os.environ.get("OPENAI_API_KEY"))
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "rules": rules_view,
            "presets": {},
            "form_data": {},
            "has_ai_key": has_ai_key,
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if os.path.exists(config_manager.token_file):
         return RedirectResponse(url="/")
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.post("/login")
async def login_post(request: Request):
    try:
        # Force interactive login
        GmailService(
            credentials_file=config_manager.config_dir + "/credentials.json",
            token_file=config_manager.token_file
        )
        return RedirectResponse(url="/", status_code=303)
    except Exception as e:
        flash(request, f"Login failed: {e}", "error")
        return RedirectResponse(url="/login", status_code=303)

@app.get("/logout")
async def logout(request: Request):
    if _get_refresh_state().get("running"):
         refresh_cancel_event.set()
         
    # Clear cache on logout
    with live_emails_lock:
        live_emails.clear()
    config_manager.save_emails([])
    _set_refresh_state(total_cached=0)

    if os.path.exists(config_manager.token_file):
        try:
            os.remove(config_manager.token_file)
        except OSError:
            pass
        
    flash(request, "Logged out and cache cleared.", "success")
    return RedirectResponse(url="/login", status_code=303)

@app.post("/rules")
async def add_rule(request: Request):
    form_data = await request.form()
    name = (form_data.get("rule_name") or "").strip()
    conditions = _parse_conditions(dict(form_data))
    actions = _parse_actions(dict(form_data))
    edit_index = int(form_data.get("edit_index", -1))

    if not name:
        flash(request, "Rule name is required.", "error")
        rules_view, _ = _get_rules_view()
        has_ai_key = bool(os.environ.get("OPENAI_API_KEY"))
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "rules": rules_view, 
                "presets": {}, 
                "form_data": form_data,
                "has_ai_key": has_ai_key,
                "global_refresh_state": _get_refresh_state(),
                "global_run_state": _get_run_state()
            }
        )
    
    # Validation logic simplified for brevity, assuming generic validation passed or handled
    # The original flask logic had validation checks that re-rendered the template.
    # FastAPI can do this too, but for direct port we keep it simple or redirect.
    if not conditions:
        flash(request, "Add at least one condition.", "error")
        rules_view, _ = _get_rules_view()
        has_ai_key = bool(os.environ.get("OPENAI_API_KEY"))
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "rules": rules_view, 
                "presets": {}, 
                "form_data": form_data,
                "has_ai_key": has_ai_key,
                "global_refresh_state": _get_refresh_state(),
                "global_run_state": _get_run_state()
            }
        )
    if not actions:
        flash(request, "Add at least one action.", "error")
        rules_view, _ = _get_rules_view()
        has_ai_key = bool(os.environ.get("OPENAI_API_KEY"))
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "rules": rules_view, 
                "presets": {}, 
                "form_data": form_data,
                "has_ai_key": has_ai_key,
                "global_refresh_state": _get_refresh_state(),
                "global_run_state": _get_run_state()
            }
        )

    rules = config_manager.load_rules()
    new_rule = Rule(name=name, conditions=conditions, actions=actions)
    
    if edit_index >= 0 and edit_index < len(rules):
        rules[edit_index] = new_rule
        flash(request, "Rule updated.", "success")
    else:
        rules.append(new_rule)
        flash(request, "Rule added.", "success")
        
    config_manager.save_rules(rules)
    return RedirectResponse(url="/", status_code=303)

@app.post("/rules/{rule_index}/delete")
async def delete_rule(request: Request, rule_index: int):
    rules = config_manager.load_rules()
    if rule_index < 0 or rule_index >= len(rules):
        flash(request, "Rule not found.", "error")
        return RedirectResponse(url="/", status_code=303)
    removed = rules.pop(rule_index)
    config_manager.save_rules(rules)
    flash(request, f"Removed rule: {removed.name}", "success")
    return RedirectResponse(url="/", status_code=303)

@app.post("/rules/{rule_index}/move")
async def move_rule(request: Request, rule_index: int):
    form_data = await request.form()
    direction = form_data.get("direction")
    rules = config_manager.load_rules()
    if rule_index < 0 or rule_index >= len(rules):
        flash(request, "Rule not found.", "error")
        return RedirectResponse(url="/", status_code=303)
    new_index = rule_index + (-1 if direction == "up" else 1)
    new_index = max(0, min(len(rules) - 1, new_index))
    if new_index == rule_index:
        flash(request, "Cannot move further.", "error")
        return RedirectResponse(url="/", status_code=303)
    rule = rules.pop(rule_index)
    rules.insert(new_index, rule)
    config_manager.save_rules(rules)
    flash(request, f"Moved rule to position {new_index + 1}.", "success")
    return RedirectResponse(url="/", status_code=303)

@app.get("/audit", response_class=HTMLResponse)
async def audit(request: Request):
    entries = config_manager.get_audit_log(limit=200)
    return templates.TemplateResponse(
        request=request,
        name="audit.html",
        context={
            "entries": entries,
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.get("/emails", response_class=HTMLResponse)
async def emails(request: Request):
    df = _get_live_df()
    records = []
    columns = []
    if not df.empty:
        limited = df.head(200)
        columns = list(limited.columns)
        records = limited.to_dict(orient="records")
    
    run_results, run_stats, run_summary = _calculate_plans_and_stats(df, mode="dry")
    
    return templates.TemplateResponse(
        request=request,
        name="emails.html",
        context={
            "records": records, 
            "columns": columns, 
            "run_results": run_results, 
            "run_summary": run_summary,
            "run_stats": run_stats,
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.get("/manage", response_class=HTMLResponse)
async def manage(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="manage.html",
        context={
            "run_results": [], 
            "run_summary": None, 
            "refresh_state": _get_refresh_state(),
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.post("/emails/refresh")
async def refresh_emails(request: Request):
    # Try parsing JSON first, then Form
    try:
        payload = await request.json()
    except Exception:
        payload = dict(await request.form())
        
    query = (payload.get("query") or "").strip()
    mailbox = (payload.get("mailbox") or "inbox").lower()
    max_results = int(payload.get("max_results") or 0)

    run_state_snapshot = _get_run_state()
    if run_state_snapshot.get("running"):
        return JSONResponse(
            {"ok": False, "message": "Cannot start a refresh while rules are running.", "state": {"run": run_state_snapshot}},
            status_code=409,
        )

    state = _get_refresh_state()
    if state.get("running"):
        return JSONResponse({"ok": False, "message": "Refresh already running", "state": state}, status_code=409)

    thread = threading.Thread(
        target=_background_refresh,
        args=(query, mailbox, max_results),
        daemon=True,
    )
    thread.start()
    return JSONResponse({"ok": True, "state": _get_refresh_state()})

@app.get("/emails/status")
async def refresh_status():
    return JSONResponse({
        "refresh": _get_refresh_state(),
        "run": _get_run_state()
    })

@app.post("/emails/stop")
async def stop_refresh():
    state = _get_refresh_state()
    if state.get("running"):
        refresh_cancel_event.set()
        _set_refresh_state(
            running=False,
            finished_at=time.time(),
            status="cancelled",
            error="Cancelled",
        )
    return JSONResponse(_get_refresh_state())

@app.post("/emails/clear")
async def clear_cache(request: Request):
    with live_emails_lock:
        live_emails.clear()
    config_manager.save_emails([])
    _set_refresh_state(total_cached=0)
    flash(request, "Cache cleared. Start refresh to pull from Gmail.", "success")
    return RedirectResponse(url="/manage", status_code=303)

@app.post("/emails/run")
async def run_rules(request: Request):
    form_data = await request.form()
    mode = form_data.get("mode", "dry")
    df = _get_live_df()
    
    if mode == "apply":
        if df.empty:
             return JSONResponse({"ok": False, "message": "No cached emails."})
             
        if _get_refresh_state().get("running"):
             return JSONResponse({"ok": False, "message": "A refresh is running. Please wait until it finishes."}, status_code=409)

        state = _get_run_state()
        if state["running"]:
             return JSONResponse({"ok": False, "message": "Already running."})
             
        thread = threading.Thread(
            target=_background_run_rules,
            args=(df,),
            daemon=True
        )
        thread.start()
        return JSONResponse({"ok": True, "mode": "apply"})

    if df.empty:
        flash(request, "No cached emails to process. Refresh data first.", "error")
        return RedirectResponse(url="/emails", status_code=303)

    run_results, run_stats, run_summary = _calculate_plans_and_stats(df, mode=mode)

    return templates.TemplateResponse(
        request=request,
        name="emails.html",
        context={
            "run_results": run_results,
            "run_summary": run_summary,
            "run_stats": run_stats,
            "global_refresh_state": _get_refresh_state(),
            "global_run_state": _get_run_state()
        }
    )

@app.get("/emails/run/status")
async def get_run_status():
    return JSONResponse(_get_run_state())

@app.post("/emails/run/stop")
async def stop_run():
    state = _get_run_state()
    if state["running"]:
        run_cancel_event.set()
        _set_run_state(current_action="Stopping...", status="running")
    return JSONResponse(_get_run_state())

@app.post("/api/preview_counts")
async def preview_counts(request: Request):
    df = _get_live_df()
    if df.empty:
        return JSONResponse({"total": 0, "matched": 0, "remaining": 0, "breakdown": []})

    payload = await request.json()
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
    return JSONResponse({
        "total": total,
        "matched": matched,
        "remaining": max(total - matched, 0),
        "breakdown": breakdown,
    })

@app.post("/api/pie_breakdown")
async def pie_breakdown(request: Request):
    df = _get_live_df()
    payload = await request.json()
    criterion = payload.get("criterion")
    conditions = payload.get("conditions", [])

    if df.empty or criterion not in {"from", "to", "has_label", "sender", "recipient", "size_bucket", "subject"}:
        return JSONResponse({"total": 0, "buckets": []})

    filtered = _apply_conditions(df, conditions)
    buckets = _breakdown(filtered, criterion)
    return JSONResponse({"total": len(filtered), "buckets": buckets})

@app.post("/api/ai_suggest")
async def ai_suggest(request: Request):
    payload = await request.json()
    criteria = payload.get("criteria")
    api_key = payload.get("api_key")
    
    if not criteria:
        return JSONResponse({"error": "Criteria required"}, status_code=400)

    try:
        ai = AIService(api_key=api_key)
        df = _get_live_df()
        suggestions = ai.suggest_rules(df, criteria) or []
        
        # Calculate stats for each suggestion
        results = []
        if not df.empty:
            emails_to_process = [EmailMetadata(**row) for row in df.to_dict(orient="records")]
            
            for s in suggestions:
                if not isinstance(s, dict):
                    continue
                
                name = s.get('name', 'Untitled Rule')
                cond = s.get('conditions', {})
                act = s.get('actions') or []
                
                # Validate actions structure
                valid_actions = []
                if isinstance(act, list):
                    for a in act:
                        if isinstance(a, dict) and 'type' in a:
                            valid_actions.append(a)
                
                rule = Rule(name, cond, valid_actions)
                match_count = 0
                match_bytes = 0
                
                for email in emails_to_process:
                    if rule.matches(email):
                        match_count += 1
                        match_bytes += email.size
                
                results.append({
                    "rule": {"name": name, "conditions": cond, "actions": valid_actions},
                    "stats": {
                        "count": match_count,
                        "bytes": match_bytes,
                        "percent": (match_count / len(df) * 100) if len(df) > 0 else 0
                    }
                })
        else:
             # No emails, just return rules with 0 stats
             for s in suggestions:
                if isinstance(s, dict):
                    results.append({"rule": s, "stats": {"count": 0, "bytes": 0, "percent": 0}})

        return JSONResponse({"suggestions": results})

    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"error": f"Internal error: {str(e)}"}, status_code=500)

@app.post("/api/rules/batch_add")
async def batch_add_rules(request: Request):
    payload = await request.json()
    new_rules_data = payload.get("rules", [])
    
    if not new_rules_data:
        return JSONResponse({"ok": False}, status_code=400)

    current_rules = config_manager.load_rules()
    count = 0
    for r_data in new_rules_data:
        name = r_data.get("name")
        cond = r_data.get("conditions")
        act = r_data.get("actions")
        if name and cond and act:
            current_rules.append(Rule(name=name, conditions=cond, actions=act))
            count += 1
    
    config_manager.save_rules(current_rules)
    flash(request, f"Added {count} new rules.", "success")
    return JSONResponse({"ok": True, "count": count})

# Handle SIGINT gracefully (though Uvicorn handles this, we ensure cleanup)
try:
    def _handle_sigint(sig, frame):
        _flush_live_emails(force=True)
        sys.exit(0)
    signal.signal(signal.SIGINT, _handle_sigint)
except Exception:
    pass
