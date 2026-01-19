"""Theme helper for InboxSieve GUI.
Provides theme discovery and apply functions supporting ttkbootstrap when enabled.
"""
import os
from tkinter import ttk

try:
    import ttkbootstrap as tb  # type: ignore
    _HAS_BOOTSTRAP = True
except Exception:
    tb = None  # type: ignore
    _HAS_BOOTSTRAP = False


def available_themes():
    """Return list of available themes. Uses ttkbootstrap if INBOXSIEVE_USE_BOOTSTRAP=1."""
    use_boot = os.environ.get('INBOXSIEVE_USE_BOOTSTRAP') == '1' and _HAS_BOOTSTRAP
    if use_boot:
        try:
            s = tb.Style()  # type: ignore
            return list(s.theme_names())
        except Exception:
            pass
    # fallback to ttk themes
    try:
        s = ttk.Style()
        return list(s.theme_names())
    except Exception:
        return []


def apply_theme(theme_name: str):
    """Apply the named theme. Prefers ttkbootstrap when enabled.
    Returns True on success, False otherwise.
    """
    use_boot = os.environ.get('INBOXSIEVE_USE_BOOTSTRAP') == '1' and _HAS_BOOTSTRAP
    if use_boot:
        try:
            tb.Style(theme_name)  # type: ignore
            return True
        except Exception:
            pass
    try:
        ttk.Style().theme_use(theme_name)
        return True
    except Exception:
        return False
