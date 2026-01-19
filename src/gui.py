import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import os
import sys
import math
import webbrowser
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from src.rule_engine import RuleEngine, Rule, EmailMetadata
from src.config_manager import ConfigManager
from src.gmail_service import GmailService
from src.gui_theme import apply_theme, available_themes


# UI constants
UI_FONT_TITLE = ('Segoe UI', 18, 'bold')
UI_FONT_SUB = ('Segoe UI', 10)
UI_FONT_LABEL = ('Segoe UI', 9)


class LoginWindow:
    """A simple login window for Gmail authentication."""

    def __init__(self, parent, login_callback):
        self.parent = parent
        self.login_callback = login_callback
        self.window = tk.Toplevel(parent)
        self.window.title("Connect to Gmail")
        self.window.geometry("400x200")
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()

        self.create_widgets()

    def create_widgets(self):
        """Create the widgets for the login window."""
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Please connect to your Gmail account.", font=UI_FONT_SUB).pack(pady=10)

        ttk.Button(main_frame, text="Connect to Gmail", command=self.handle_login).pack(pady=20)

    def handle_login(self):
        """Handle the login process."""
        self.window.destroy()
        self.login_callback()
class CustomDialog(tk.Toplevel):
    def __init__(self, parent, title, message):
        super().__init__(parent)
        self.title(title)
        self.message = message
        self.result = None

        ttk.Label(self, text=self.message).pack(padx=20, pady=20)
        
        button_frame = ttk.Frame(self)
        button_frame.pack(pady=10)

        ttk.Button(button_frame, text="Continue", command=self.on_continue).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Log in with a different account", command=self.on_login).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Exit", command=self.on_exit).pack(side=tk.LEFT, padx=5)

        self.transient(parent)
        self.grab_set()
        self.wait_window()

    def on_continue(self):
        self.result = "continue"
        self.destroy()

    def on_login(self):
        self.result = "login"
        self.destroy()

    def on_exit(self):
        self.result = "exit"
        self.destroy()

class InboxSieveGUI:
    """Desktop GUI for managing Gmail rules."""
    
    def __init__(self):
        # Initialize services
        self.config_manager = ConfigManager()
        self.rule_engine = RuleEngine(self.config_manager.load_rules())
        self.gmail_service = None
        self.gmail_connected = False
        
        self.fetched_emails = pd.DataFrame()
        self.all_fetched_emails = pd.DataFrame()
        self.preview_plans = []
        self.dry_run_plans = []
        self.root = None
        self.style = None
        self.selected_pie_conditions = []
        self.pie_chart_rules_label = None
        self.is_fetching = False
        self.rule_name_var = None
        self.cond_from_var = None
        self.cond_subject_var = None
        self.cond_to_var = None
        self.cond_body_var = None
        self.cond_label_var = None
        self.cond_exclude_var = None
        self.action_label_var = None
        self.action_custom_var = None
        self.action_archive_var = None
        self.action_read_var = None
        self.action_skip_var = None
        self.action_download_var = None
        self.action_delete_var = None
        self.status_var = None
        self.filter_var = None
        self.statistic_var = None
        self.email_tree = None
        self.rules_tree = None
        self.audit_listbox = None
        self.preview_text = None
        self.fig = None
        self.ax = None
        self.canvas = None
        self.wedges = None
        self.status_label = None
        self.email_query_var = None
        self.max_results_var = None
        self.audit_limit_var = None
        self.mailbox_var = None
        self.email_mailbox_var = None


    
    def create_window(self):
        """Create the main window layout with improved styling."""
        root = self.root
        if not root:
            root = tk.Tk()
            self.root = root

            self._configure_styles()

            # Form variables
            self.rule_name_var = tk.StringVar()
            self.cond_from_var = tk.StringVar()
            self.cond_subject_var = tk.StringVar()
            self.cond_to_var = tk.StringVar()
            self.cond_body_var = tk.StringVar()
            self.cond_label_var = tk.StringVar()
            self.cond_exclude_var = tk.StringVar()
            self.action_label_var = tk.StringVar()
            self.action_custom_var = tk.StringVar()
            self.action_archive_var = tk.BooleanVar()
            self.action_read_var = tk.BooleanVar()
            self.action_skip_var = tk.BooleanVar()
            self.action_download_var = tk.BooleanVar()
            self.action_delete_var = tk.BooleanVar()

            root.title('InboxSieve')
            root.geometry('1200x800')
            root.minsize(1000, 700)

            # Main container
            main_frame = ttk.Frame(root)
            main_frame.pack(fill=tk.BOTH, expand=True)

            # Header with gradient-like background
            header_frame = ttk.Frame(main_frame)
            header_frame.pack(fill=tk.X, padx=0, pady=0)

            title_frame = ttk.Frame(header_frame)
            title_frame.pack(fill=tk.X, padx=20, pady=15)

            ttk.Label(title_frame, text='📧 InboxSieve', style='Title.TLabel').pack(side=tk.LEFT)
            ttk.Label(title_frame, text='Gmail Rules Engine', style='Subtitle.TLabel').pack(side=tk.LEFT, padx=10)

            self.status_label = ttk.Label(title_frame, text='🔴 Not Connected', style='Status.TLabel')
            self.status_label.pack(side=tk.RIGHT)

            # Separator
            ttk.Separator(main_frame, orient='horizontal').pack(fill=tk.X)

            # Create notebook (tabs)
            self.notebook = ttk.Notebook(main_frame)
            self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

            # Pie Chart tab
            pie_chart_frame = ttk.Frame(self.notebook)
            self.notebook.add(pie_chart_frame, text='📊 Dashboard', compound=tk.LEFT)
            self._build_pie_chart_tab(pie_chart_frame)

            # Rules tab
            rules_frame = ttk.Frame(self.notebook)
            self.notebook.add(rules_frame, text='📋 Rules', compound=tk.LEFT)
            self._build_rules_tab(rules_frame, root)

            # Email browser tab
            email_frame = ttk.Frame(self.notebook)
            self.notebook.add(email_frame, text='📬 Email Browser', compound=tk.LEFT)
            self._build_email_tab(email_frame, root)

            # Audit log tab
            audit_frame = ttk.Frame(self.notebook)
            self.notebook.add(audit_frame, text='📜 Audit Log', compound=tk.LEFT)
            self._build_audit_tab(audit_frame, root)

            # Status bar
            status_bar = ttk.Frame(root)
            status_bar.pack(side=tk.BOTTOM, fill=tk.X)
            self.status_var = tk.StringVar(value="Ready")
            ttk.Label(status_bar, textvariable=self.status_var).pack(side=tk.LEFT, padx=10, pady=5)
        else:
            self._configure_styles()
            
        return root

    def _set_status(self, message):
        """Update the status bar text."""
        self.status_var.set(message)
        self.root.update_idletasks()

    def _build_pie_chart_tab(self, frame):
        """Build the pie chart dashboard tab."""
        ttk.Label(frame, text='Overview of Your Inbox', ).pack(fill=tk.X, padx=10, pady=10)

        # Main content frame
        content_frame = ttk.Frame(frame)
        content_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Left frame for filters
        filters_frame = ttk.Frame(content_frame)
        filters_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        ttk.Label(filters_frame, text='Group By:', ).pack(anchor=tk.W, pady=(0, 5))

        self.filter_var = tk.StringVar(value='sender')
        filter_buttons = [
            ('Sender', 'sender'),
            ('Subject', 'subject'),
            ('Labels', 'labels')
        ]

        for text, value in filter_buttons:
            ttk.Radiobutton(filters_frame, text=text, variable=self.filter_var, value=value,
                            command=self._update_pie_chart).pack(anchor=tk.W, fill=tk.X, pady=2)

        ttk.Separator(filters_frame, orient='horizontal').pack(fill=tk.X, pady=10)

        ttk.Label(filters_frame, text='Mailbox:', ).pack(anchor=tk.W, pady=(0, 5))
        self.mailbox_var = tk.StringVar(value='inbox')
        mailbox_buttons = [
            ('Inbox', 'inbox'),
            ('Sent', 'sent'),
            ('All', 'all')
        ]
        for text, value in mailbox_buttons:
            ttk.Radiobutton(filters_frame, text=text, variable=self.mailbox_var, value=value,
                            command=self._update_pie_chart).pack(anchor=tk.W, fill=tk.X, pady=2)

        ttk.Separator(filters_frame, orient='horizontal').pack(fill=tk.X, pady=10)

        ttk.Label(filters_frame, text='Statistic:', ).pack(anchor=tk.W, pady=(0, 5))
        self.statistic_var = tk.StringVar(value='count')
        statistic_buttons = [
            ('Count', 'count'),
            ('Size', 'size')
        ]
        for text, value in statistic_buttons:
            ttk.Radiobutton(filters_frame, text=text, variable=self.statistic_var, value=value,
                            command=self._update_pie_chart).pack(anchor=tk.W, fill=tk.X, pady=2)


        self.refresh_button = ttk.Button(filters_frame, text='🔄 Refresh Data', command=self._fetch_data_for_pie_chart)
        self.refresh_button.pack(pady=20)


        # Add the new rule form to the dashboard
        self._build_new_rule_form(frame)

        # Right frame for the pie chart
        chart_frame = ttk.Frame(content_frame)
        chart_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.fig = Figure(figsize=(8, 6), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.ax.set_title('Inbox Breakdown')
        self.fig.canvas.mpl_connect('button_press_event', self._on_pie_click)

        # Add a label to display the selected rules
        self.pie_chart_rules_label = ttk.Label(chart_frame, text='Selected conditions: None')
        self.pie_chart_rules_label.pack(fill=tk.X, padx=10, pady=10)

        # Add buttons to clear rules
        pie_rule_buttons_frame = ttk.Frame(chart_frame)
        pie_rule_buttons_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(pie_rule_buttons_frame, text='Clear Selection', command=self._clear_pie_selection).pack(side=tk.LEFT, padx=5)


    def _fetch_data_for_pie_chart(self):
        """Fetch email data for the pie chart."""
        if not self.gmail_connected:
            messagebox.showerror('Error', 'Gmail not connected')
            return
        if self.is_fetching:
            return

        def fetch():
            self.is_fetching = True
            self.root.after(0, lambda: self.refresh_button.config(state='disabled'))
            try:
                _mailbox_val = self.mailbox_var.get()
                self._set_status(f"Fetching emails for pie chart from {_mailbox_val}...")
                
                emails_list = []
                for i, email in enumerate(self.gmail_service.fetch_messages(query='in:inbox', max_results=100, mailbox=_mailbox_val)):
                    emails_list.append(email)
                    self.root.after(0, lambda i=i: self._set_status(f"Fetched {i+1}/100 emails..."))

                self.all_fetched_emails = pd.DataFrame([e.to_dict() for e in emails_list])
                self.config_manager.save_emails(emails_list)
                self.root.after(0, lambda: self._set_status("Updating pie chart..."))
                self.root.after(0, self._update_pie_chart)
                self.root.after(0, lambda: self._set_status("Ready"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror('Error', f"Error fetching emails: {e}"))
                self.root.after(0, lambda: self._set_status("Error fetching emails"))
            finally:
                self.is_fetching = False
                self.root.after(0, lambda: self.refresh_button.config(state='normal'))
        
        threading.Thread(target=fetch, daemon=True).start()

    def _update_pie_chart(self):
        """Update the pie chart with the current data and filter."""
        if self.all_fetched_emails.empty:
            return

        # Filter emails based on selected conditions
        self.fetched_emails = self.all_fetched_emails.copy()
        if self.selected_pie_conditions:
            for feature, value in self.selected_pie_conditions:
                if feature == 'labels':
                    self.fetched_emails = self.fetched_emails[self.fetched_emails['labels'].apply(lambda x: value in x)]
                else:
                    self.fetched_emails = self.fetched_emails[self.fetched_emails[feature] == value]

        filter_by = self.filter_var.get()
        
        if self.fetched_emails.empty:
            self.ax.clear()
            self.ax.text(0.5, 0.5, 'No data to display', ha='center', va='center')
            self.canvas.draw()
            return
            
        df = self.fetched_emails.copy()
        if filter_by == 'labels':
            df = df.explode('labels')

        if self.statistic_var.get() == 'count':
            data = df[filter_by].value_counts()
        else:  # size
            data = df.groupby(filter_by)['size'].sum()
        
        # Sort and limit to top 10 for readability
        sorted_data = data.nlargest(10)
        
        self.ax.clear()
        self.ax.set_title(f'Inbox Breakdown by {filter_by.capitalize()}')
        
        if sorted_data.empty:
            self.ax.text(0.5, 0.5, 'No data to display', ha='center', va='center')
            self.canvas.draw()
            return

        labels = sorted_data.index
        sizes = sorted_data.values

        self.wedges, _ = self.ax.pie(sizes, startangle=90)

        if self.statistic_var.get() == 'size':
            labels = [f"{l} ({self._format_size(s)})" for l, s in sorted_data.items()]
        else:
            labels = [f"{l} ({s})" for l, s in sorted_data.items()]

        self.ax.legend(self.wedges, labels, title="Top 10", loc="center left", bbox_to_anchor=(1.05, 0.5))
        self.fig.tight_layout(rect=[0, 0, 0.8, 1])

        self.canvas.draw()

    def _on_pie_click(self, event):
        """Handle clicks on the pie chart to create a rule."""
        if event.inaxes != self.ax:
            return

        filter_by = self.filter_var.get()
        
        # Find which wedge was clicked
        for i, wedge in enumerate(self.wedges):
            if wedge.contains_point([event.x, event.y]):
                
                df = self.fetched_emails.copy()
                if filter_by == 'labels':
                    df = df.explode('labels')

                if self.statistic_var.get() == 'count':
                    data = df[filter_by].value_counts()
                else:  # size
                    data = df.groupby(filter_by)['size'].sum()

                sorted_data = data.nlargest(10)

                if i < len(sorted_data):
                    chosen_value = sorted_data.index[i]
                    
                    condition = (filter_by, chosen_value)
                    if condition not in self.selected_pie_conditions:
                        self.selected_pie_conditions.append(condition)
                    
                    conditions_str = ', '.join([f"{f}='{v}'" for f, v in self.selected_pie_conditions])
                    self.pie_chart_rules_label.config(text=f"Selected conditions: {conditions_str}")
                    
                    self._update_pie_chart()
                    self._populate_form_from_pie(filter_by, chosen_value)
                break
    
    def _clear_pie_selection(self):
        """Clear the selected pie chart conditions."""
        self.selected_pie_conditions = []
        self.pie_chart_rules_label.config(text='Selected conditions: None')
        self._update_pie_chart()

    def _populate_form_from_pie(self, feature, value):
        """Populate the new rule form based on pie chart selection."""
        
        if feature == 'sender':
            current_val = self.cond_from_var.get()
            if current_val:
                self.cond_from_var.set(f"{current_val} OR {value}")
            else:
                self.cond_from_var.set(value)
        elif feature == 'subject':
            current_val = self.cond_subject_var.get()
            if current_val:
                self.cond_subject_var.set(f"{current_val} OR {value}")
            else:
                self.cond_subject_var.set(value)
        elif feature == 'labels':
            current_val = self.cond_label_var.get()
            if current_val:
                self.cond_label_var.set(f"{current_val} OR {value}")
            else:
                self.cond_label_var.set(value)

        self.rule_name_var.set(f"New rule for {feature} = {value}")
        self._set_status("Rule form populated with the selected conditions.")

    def _configure_styles(self):
        """Configure custom ttk styles for better appearance."""
        theme_name = os.environ.get('INBOXSIEVE_THEME')
        if theme_name and not apply_theme(theme_name):
            theme_name = None

        if not theme_name:
            preferred = 'flatly' if os.environ.get('INBOXSIEVE_USE_BOOTSTRAP') == '1' else 'clam'
            if not apply_theme(preferred):
                for candidate in available_themes():
                    if apply_theme(candidate):
                        break

        self.style = ttk.Style(self.root)
        self.style.configure('.', font=UI_FONT_SUB)
        self.style.configure('Title.TLabel', font=UI_FONT_TITLE)
        self.style.configure('Subtitle.TLabel', font=UI_FONT_SUB)
        self.style.configure('Status.TLabel', font=UI_FONT_LABEL)

        

    def _build_new_rule_form(self, parent):
        """Build the new rule form."""
        form_frame = ttk.LabelFrame(parent, text='New Rule', padding=15)
        form_frame.pack(fill=tk.X, padx=10, pady=5)
        
        # Rule name row
        name_frame = ttk.Frame(form_frame)
        name_frame.pack(fill=tk.X, pady=5)
        ttk.Label(name_frame, text='Rule Name:', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        ttk.Entry(name_frame, textvariable=self.rule_name_var, font=UI_FONT_SUB, width=40).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        
        # Conditions section
        cond_title = ttk.Label(form_frame, text='📌 Conditions (at least one required)')
        cond_title.pack(fill=tk.X, pady=(10, 5))
        
        conds_frame = ttk.Frame(form_frame)
        conds_frame.pack(fill=tk.X, pady=5)
        
        # Conditions in 2 columns
        cond_pairs = [
            ('From:', self.cond_from_var),
            ('Subject:', self.cond_subject_var),
            ('To:', self.cond_to_var),
            ('Body contains:', self.cond_body_var),
            ('Has Label:', self.cond_label_var),
            ('Exclude Label:', self.cond_exclude_var),
        ]
        
        for i, (label, var) in enumerate(cond_pairs):
            col = i % 2
            row = i // 2
            
            col_frame = ttk.Frame(conds_frame)
            col_frame.grid(row=row, column=col, sticky=tk.W, padx=5, pady=3)
            
            ttk.Label(col_frame, text=label, font=UI_FONT_LABEL).pack(side=tk.LEFT, padx=5)
            ttk.Entry(col_frame, textvariable=var, font=UI_FONT_LABEL, width=25).pack(side=tk.LEFT, padx=5)
        
        # Actions section
        act_title = ttk.Label(form_frame, text='⚡ Actions (at least one required)')
        act_title.pack(fill=tk.X, pady=(10, 5))
        
        # Label action
        label_frame = ttk.Frame(form_frame)
        label_frame.pack(fill=tk.X, pady=5)
        ttk.Label(label_frame, text='📌 Label:', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        ttk.Combobox(label_frame, textvariable=self.action_label_var, 
                    values=list(ConfigManager.LABEL_PRESETS.keys()), font=UI_FONT_SUB, width=20).pack(side=tk.LEFT, padx=5)
        ttk.Label(label_frame, text='or custom:', font=UI_FONT_LABEL).pack(side=tk.LEFT, padx=5)
        ttk.Entry(label_frame, textvariable=self.action_custom_var, font=UI_FONT_LABEL, width=15).pack(side=tk.LEFT, padx=5)
        
        # Checkboxes for actions
        checkbox_frame = ttk.Frame(form_frame)
        checkbox_frame.pack(fill=tk.X, pady=8)
        
        actions = [
            ('📦 Archive', self.action_archive_var),
            ('👁️ Mark as Read', self.action_read_var),
            ('⏭️ Skip', self.action_skip_var),
            ('⬇️ Download', self.action_download_var),
            ('🗑️ Delete', self.action_delete_var),
        ]
        
        for i, (label, var) in enumerate(actions):
            ttk.Checkbutton(checkbox_frame, text=label, variable=var).pack(side=tk.LEFT, padx=10)
        
        # Buttons
        button_frame = ttk.Frame(form_frame)
        button_frame.pack(fill=tk.X, pady=10)
        ttk.Button(button_frame, text='➕ Add Rule', command=self._handle_add_rule).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text='🔄 Clear', command=self._clear_rule_form).pack(side=tk.LEFT, padx=5)

    def _build_rules_tab(self, frame, root):
        """Build the rules management tab with improved styling."""
        # Title
        ttk.Label(frame, text='📋 Manage Rules').pack(fill=tk.X, padx=10, pady=10)
        
        # Rules list
        list_title = ttk.Label(frame, text='📋 Active Rules')
        list_title.pack(fill=tk.X, padx=10, pady=(15, 5))
        
        list_frame = ttk.LabelFrame(frame, text='', padding=10)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Use Treeview for a modern, columned rules list
        self.rules_tree = ttk.Treeview(list_frame, columns=('name', 'conds', 'actions'), show='headings', height=6)
        self.rules_tree.heading('name', text='Name')
        self.rules_tree.heading('conds', text='Conditions')
        self.rules_tree.heading('actions', text='Actions')
        self.rules_tree.column('name', width=180, anchor=tk.W)
        self.rules_tree.column('conds', width=360, anchor=tk.W)
        self.rules_tree.column('actions', width=200, anchor=tk.W)

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.rules_tree.yview)
        self.rules_tree.configure(yscroll=scrollbar.set)
        self.rules_tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
        self.rules_tree.bind("<Double-1>", self._edit_rule)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._refresh_rules_display()
        
        # List control buttons
        button_frame = ttk.Frame(frame)
        button_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(button_frame, text='🗑️ Delete', command=self._handle_delete_rule).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text='⬆️ Up', command=lambda: self._handle_reorder_rule('up')).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text='⬇️ Down', command=lambda: self._handle_reorder_rule('down')).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text='🔄 Refresh', command=self._refresh_rules_display).pack(side=tk.LEFT, padx=5)

        # Add apply and dry run buttons
        action_button_frame = ttk.Frame(frame)
        action_button_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(action_button_frame, text='⚡ Apply Rules', command=self._handle_apply_rules).pack(side=tk.LEFT, padx=5)
        ttk.Button(action_button_frame, text='🧪 Dry Run', command=self._handle_dry_run).pack(side=tk.LEFT, padx=5)

    def _edit_rule(self, event):
        """Handle double-click on a rule to edit it."""
        sel = self.rules_tree.selection()
        if not sel:
            return

        rule_idx = int(sel[0])
        rule = self.rule_engine.get_rules()[rule_idx]

        self._clear_rule_form()

        self.rule_name_var.set(rule.name)

        for feature, value in rule.conditions.items():
            if feature == 'from':
                self.cond_from_var.set(value)
            elif feature == 'subject':
                self.cond_subject_var.set(value)
            elif feature == 'to':
                self.cond_to_var.set(value)
            elif feature == 'body_contains':
                self.cond_body_var.set(value)
            elif feature == 'has_label':
                self.cond_label_var.set(value)
            elif feature == 'exclude_label':
                self.cond_exclude_var.set(value)
        
        for action in rule.actions:
            if action.action_type.value == 'label':
                self.action_label_var.set(action.value)
            elif action.action_type.value == 'archive':
                self.action_archive_var.set(True)
            elif action.action_type.value == 'mark_read':
                self.action_read_var.set(True)
            elif action.action_type.value == 'skip':
                self.action_skip_var.set(True)
            elif action.action_type.value == 'download':
                self.action_download_var.set(True)
            elif action.action_type.value == 'delete':
                self.action_delete_var.set(True)

        self.notebook.select(0)

    
    def _open_link(self, url):
        """Open a URL in a new browser window."""
        webbrowser.open_new(url)

    def _build_email_tab(self, frame, root):
        """Build the email browser tab with improved styling."""
        ttk.Label(frame, text='🔍 Search & Preview Emails').pack(fill=tk.X, padx=10, pady=10)
        
        # Search frame
        search_frame = ttk.LabelFrame(frame, text='Search Emails', padding=15)
        search_frame.pack(fill=tk.X, padx=10, pady=5)
        
        search_row = ttk.Frame(search_frame)
        search_row.pack(fill=tk.X, pady=5)
        
        ttk.Label(search_row, text='Mailbox:', ).pack(anchor=tk.W, pady=(0, 5))
        self.email_mailbox_var = tk.StringVar(value='inbox')
        mailbox_buttons = [
            ('Inbox', 'inbox'),
            ('Sent', 'sent'),
            ('All', 'all')
        ]
        for text, value in mailbox_buttons:
            ttk.Radiobutton(search_row, text=text, variable=self.email_mailbox_var, value=value).pack(anchor=tk.W, fill=tk.X, pady=2)

        ttk.Label(search_row, text='Gmail Query:', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        self.email_query_var = tk.StringVar(value='label:INBOX newer_than:7d')
        ttk.Entry(search_row, textvariable=self.email_query_var, font=UI_FONT_SUB, width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        
        # Add search help text
        help_text = "See Gmail search operators: https://support.google.com/mail/answer/7190"
        help_label = ttk.Label(search_frame, text=help_text, font=UI_FONT_LABEL, foreground="blue", cursor="hand2")
        help_label.pack(fill=tk.X, padx=5, pady=5)
        help_label.bind("<Button-1>", lambda e: self._open_link(help_text.split(' ')[-1]))

        ttk.Label(search_row, text='Max:', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        self.max_results_var = tk.StringVar(value='20')
        ttk.Spinbox(search_row, from_=1, to=100, textvariable=self.max_results_var, width=5).pack(side=tk.LEFT, padx=5)
        
        self.fetch_emails_button = ttk.Button(search_row, text='🔍 Fetch Emails', command=self._handle_fetch_emails)
        self.fetch_emails_button.pack(side=tk.LEFT, padx=5)
        
        # Email list
        ttk.Label(frame, text='📬 Matching Emails').pack(fill=tk.X, padx=10, pady=(10, 5))
        
        list_frame = ttk.LabelFrame(frame, text='', padding=10)
        list_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=5, anchor=tk.NW)

        # Modern Treeview for emails
        self.email_tree = ttk.Treeview(list_frame, columns=('idx', 'subject', 'from'), show='headings', height=6)
        self.email_tree.heading('idx', text='#')
        self.email_tree.heading('subject', text='Subject')
        self.email_tree.heading('from', text='From')
        self.email_tree.column('idx', width=40, anchor=tk.CENTER)
        self.email_tree.column('subject', width=520, anchor=tk.W)
        self.email_tree.column('from', width=240, anchor=tk.W)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.email_tree.configure(yscroll=scrollbar.set)
        self.email_tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
        self.email_tree.bind('<<TreeviewSelect>>', lambda e: self._handle_preview())
        scrollbar.config(command=self.email_tree.yview)
        
        # Preview
        ttk.Label(frame, text='👁️ Preview & Action Plan').pack(fill=tk.X, padx=10, pady=(10, 5))
        
        preview_frame = ttk.LabelFrame(frame, text='', padding=10)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        self.preview_text = scrolledtext.ScrolledText(preview_frame, wrap=tk.WORD, font=('Courier', 9), height=15)
        self.preview_text.pack(fill=tk.BOTH, expand=True)
        self.preview_text.config(state=tk.DISABLED)
        
        # Action buttons
        button_frame = ttk.Frame(frame)
        button_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(button_frame, text='✨ Clear Preview', command=self._clear_preview_output).pack(side=tk.LEFT, padx=5)
    
    def _build_audit_tab(self, frame, root):
        """Build the audit log tab with improved styling."""
        ttk.Label(frame, text='📊 Action History & Audit Log').pack(fill=tk.X, padx=10, pady=10)
        
        # Controls frame
        controls_frame = ttk.Frame(frame)
        controls_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Label(controls_frame, text='Show last', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        self.audit_limit_var = tk.IntVar(value=50)
        spin = ttk.Spinbox(controls_frame, from_=10, to=500, textvariable=self.audit_limit_var, width=5)
        spin.pack(side=tk.LEFT, padx=5)
        ttk.Label(controls_frame, text='entries', font=UI_FONT_SUB).pack(side=tk.LEFT, padx=5)
        ttk.Button(controls_frame, text='🔄 Refresh', command=self._refresh_audit_log).pack(side=tk.LEFT, padx=20)
        
        # Audit log display
        log_frame = ttk.LabelFrame(frame, text='Audit Log Entries', padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        scrollbar = ttk.Scrollbar(log_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.audit_listbox = tk.Listbox(log_frame, yscrollcommand=scrollbar.set, font=('Courier', 9))
        self.audit_listbox.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.audit_listbox.yview)
        
        self._refresh_audit_log()
    
    def _get_rules_display(self):
        """Format rules for display."""
        display = []
        for i, rule in enumerate(self.rule_engine.get_rules()):
            conds = ', '.join(f"{k}={v}" for k, v in rule.conditions.items())
            actions = ', '.join(f"{a.action_type.value}" for a in rule.actions)
            display.append(f"{i}: {rule.name} | {conds} → {actions}")
        return display
    
    def run(self):
        """Main event loop."""
        window = self.create_window()
        self.root.after(0, self._startup_sequence)
        window.mainloop()

    def _startup_sequence(self):
        """Run startup actions after the mainloop begins."""
        # Load cached emails on startup
        self.all_fetched_emails = self.config_manager.load_emails()
        if not self.all_fetched_emails.empty:
            print(f"Loaded {len(self.all_fetched_emails)} emails from cache.")
            self._update_pie_chart()

        # Check for existing token
        if os.path.exists(self.config_manager.token_file):
            dialog = CustomDialog(self.root, "Existing Account", "An existing account token was found. Do you want to continue with this account?")
            if dialog.result == "login":
                if os.path.exists(self.config_manager.token_file):
                    os.remove(self.config_manager.token_file)
                if os.path.exists(self.config_manager.emails_file):
                    os.remove(self.config_manager.emails_file)
                self.all_fetched_emails = pd.DataFrame()
                self.show_login_window()
            elif dialog.result == "exit":
                self.root.destroy()
                return
            else:  # continue
                self._connect_gmail_background()
        else:
            self.show_login_window()

    def show_login_window(self):
        """Show the login window."""
        LoginWindow(self.root, self._handle_login)

    def _handle_login(self):
        """Handle the authentication process."""
        self._connect_gmail_background()

    def _connect_gmail_background(self):
        """Connect to Gmail without blocking the UI."""
        self._set_status("Connecting to Gmail...")

        def connect():
            try:
                self.gmail_service = GmailService()
                self.gmail_connected = True
                self.root.after(0, lambda: self.status_label.config(text='🟢 Connected'))
                self.root.after(0, lambda: messagebox.showinfo('Success', 'Successfully connected to Gmail!'))
                self.root.after(0, lambda: self._set_status("Ready"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror('Error', f"Failed to connect to Gmail: {e}"))
                self.root.after(0, lambda: self.status_label.config(text='🔴 Not Connected'))
                self.root.after(0, lambda: self._set_status("Not Connected"))

        threading.Thread(target=connect, daemon=True).start()

    
    def _handle_add_rule(self):
        """Handle adding a new rule."""
        try:
            name = self.rule_name_var.get().strip()
            if not name:
                messagebox.showerror('Error', 'Rule name cannot be empty')
                return
            
            conditions = {}
            if self.cond_from_var.get():
                conditions['from'] = self.cond_from_var.get()
            if self.cond_subject_var.get():
                conditions['subject'] = self.cond_subject_var.get()
            if self.cond_to_var.get():
                conditions['to'] = self.cond_to_var.get()
            if self.cond_body_var.get():
                conditions['body_contains'] = self.cond_body_var.get()
            if self.cond_label_var.get():
                conditions['has_label'] = self.cond_label_var.get()
            if self.cond_exclude_var.get():
                conditions['exclude_label'] = self.cond_exclude_var.get()
            
            if not conditions:
                messagebox.showerror('Error', 'At least one condition is required')
                return
            
            actions = []
            label = self.action_label_var.get() or self.action_custom_var.get().strip()
            if label:
                actions.append({'type': 'label', 'value': label})
            if self.action_archive_var.get():
                actions.append({'type': 'archive'})
            if self.action_read_var.get():
                actions.append({'type': 'mark_read'})
            if self.action_skip_var.get():
                actions.append({'type': 'skip'})
            if self.action_download_var.get():
                actions.append({'type': 'download'})
            if self.action_delete_var.get():
                actions.append({'type': 'delete'})
            
            if not actions:
                messagebox.showerror('Error', 'At least one action is required')
                return
            
            rule = Rule(name=name, conditions=conditions, actions=actions)
            self.rule_engine.add_rule(rule)
            self.config_manager.save_rules(self.rule_engine.get_rules())
            
            messagebox.showinfo('Success', f"Rule '{name}' added successfully!")
            self._clear_rule_form()
            self._refresh_rules_display()
        
        except Exception as e:
            messagebox.showerror('Error', f"Error adding rule: {e}")
    
    def _clear_rule_form(self):
        """Clear all rule form inputs."""
        self.rule_name_var.set('')
        self.cond_from_var.set('')
        self.cond_subject_var.set('')
        self.cond_to_var.set('')
        self.cond_body_var.set('')
        self.cond_label_var.set('')
        self.cond_exclude_var.set('')
        self.action_label_var.set('')
        self.action_custom_var.set('')
        self.action_archive_var.set(False)
        self.action_read_var.set(False)
        self.action_skip_var.set(False)
        self.action_download_var.set(False)
        self.action_delete_var.set(False)
    
    def _refresh_rules_display(self):
        """Refresh the rules listbox."""
        self.rule_engine.rules = self.config_manager.load_rules()
        # refresh treeview
        for row in self.rules_tree.get_children():
            self.rules_tree.delete(row)
        for i, item in enumerate(self._get_rules_display()):
            # split display into parts for columns
            parts = item.split(' | ')
            name_part = parts[0]
            rest = parts[1] if len(parts) > 1 else ''
            conds, actions = ('', '')
            if '→' in rest:
                left, right = rest.split('→')
                conds = left.strip()
                actions = right.strip()
            self.rules_tree.insert('', tk.END, iid=str(i), values=(name_part, conds, actions))
    
    def _handle_delete_rule(self):
        """Handle deleting a rule."""
        sel = self.rules_tree.selection()
        if not sel:
            messagebox.showerror('Error', 'Select a rule to delete')
            return

        rule_idx = int(sel[0])
        rules = self.rule_engine.get_rules()
        deleted_name = rules[rule_idx].name
        
        if messagebox.askyesno('Confirm', f"Delete rule '{deleted_name}'?"):
            rules.pop(rule_idx)
            self.rule_engine.set_rules(rules)
            self.config_manager.save_rules(rules)
            self._refresh_rules_display()
            messagebox.showinfo('Success', 'Rule deleted')
    
    def _handle_reorder_rule(self, direction):
        """Handle moving rules up/down."""
        sel = self.rules_tree.selection()
        if not sel:
            messagebox.showerror('Error', 'Select a rule to move')
            return

        idx = int(sel[0])
        rules = self.rule_engine.get_rules()
        
        if direction == 'up' and idx > 0:
            rules[idx], rules[idx - 1] = rules[idx - 1], rules[idx]
        elif direction == 'down' and idx < len(rules) - 1:
            rules[idx], rules[idx + 1] = rules[idx + 1], rules[idx]
        else:
            messagebox.showerror('Error', 'Cannot move rule in that direction')
            return
        
        self.rule_engine.set_rules(rules)
        self.config_manager.save_rules(rules)
        self._refresh_rules_display()
    
    def _handle_fetch_emails(self):
        """Fetch emails from Gmail in background."""
        if not self.gmail_service:
            messagebox.showerror('Error', 'Gmail not connected')
            return
        if self.is_fetching:
            return

        query = self.email_query_var.get()
        max_results = int(self.max_results_var.get())
        mailbox = self.email_mailbox_var.get()
        
        def fetch():
            self.is_fetching = True
            self.root.after(0, lambda: self.fetch_emails_button.config(state='disabled'))
            try:
                _mailbox_val = self.email_mailbox_var.get()
                self.root.after(0, lambda: self._set_status(f"Fetching {max_results} emails from {_mailbox_val}..."))
                
                emails_list = []
                for i, email in enumerate(self.gmail_service.fetch_messages(query=query, max_results=max_results, mailbox=_mailbox_val)):
                    emails_list.append(email)
                    self.root.after(0, lambda i=i: self._set_status(f"Fetched {i+1}/{max_results} emails..."))

                self.fetched_emails = pd.DataFrame([e.to_dict() for e in emails_list])

                # populate treeview
                self.root.after(0, lambda: self.email_tree.delete(*self.email_tree.get_children()))
                
                if not self.fetched_emails.empty:
                    for i, row in self.fetched_emails.iterrows():
                        subject = row['subject'][:70]
                        sender = row['sender'][:40]
                        self.root.after(0, lambda i=i, subject=subject, sender=sender: self.email_tree.insert('', tk.END, iid=str(i), values=(i, subject, sender)))
                self.root.after(0, lambda: self._set_status("Ready"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror('Error', f"Error fetching emails: {e}"))
                self.root.after(0, lambda: self._set_status("Error fetching emails."))
            finally:
                self.is_fetching = False
                self.root.after(0, lambda: self.fetch_emails_button.config(state='normal'))
        
        thread = threading.Thread(target=fetch, daemon=True).start()
    
    def _handle_preview(self):
        """Preview rules against selected emails."""
        sel = self.email_tree.selection()
        if not sel:
            return

        selected_indices = [int(iid) for iid in sel]
        
        if self.dry_run_plans:
            selected_ids = self.fetched_emails.iloc[selected_indices]['id']
            plans = [p for p in self.dry_run_plans if p['email_id'] in selected_ids.values]
            self.preview_plans = plans
        else:
            if self.fetched_emails.empty or any(i >= len(self.fetched_emails) for i in selected_indices):
                messagebox.showerror('Error', 'Fetched email data is inconsistent or missing. Please fetch emails again.')
                return

            selected_rows = self.fetched_emails.iloc[selected_indices]
            selected_emails = [EmailMetadata(**row) for index, row in selected_rows.iterrows()]
            self.preview_plans = self.rule_engine.evaluate_batch(selected_emails, dry_run=True)

        try:
            output = "=== ACTION PREVIEW (DRY RUN) ===\n\n"
            for plan in self.preview_plans:
                output += f"Email: {plan.get('email_subject', 'N/A')[:50]}\n"
                output += f"Matched Rule: {plan.get('matched_rule', 'None')}\n"
                actions = plan.get('actions', [])
                if actions:
                    output += "Actions:\n"
                    for action in actions:
                        output += f"  - {action.get('type', 'N/A')}"
                        if action.get('value'):
                            output += f": {action.get('value')}"
                        output += "\n"
                else:
                    output += "Actions: None\n"
                output += "\n"
            
            self.preview_text.config(state=tk.NORMAL)
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(tk.END, output)
            self.preview_text.config(state=tk.DISABLED)
        except Exception as e:
            print(f"Error during preview generation: {e}")
            messagebox.showerror('Error', f"An unexpected error occurred during preview: {e}")
    
    def _clear_preview_output(self):
        """Clear preview output."""
        self.preview_text.config(state=tk.NORMAL)
        self.preview_text.delete(1.0, tk.END)
        self.preview_text.config(state=tk.DISABLED)
        self.preview_plans = []
    
    def _handle_dry_run(self, show_all=False):
        """Perform a dry run of all rules against all fetched emails."""
        if self.all_fetched_emails.empty:
            messagebox.showerror('Error', 'Fetch emails first')
            return

        def dry_run_thread():
            emails_to_process = [EmailMetadata(**row) for index, row in self.all_fetched_emails.iterrows()]
            self.dry_run_plans = self.rule_engine.evaluate_batch(emails_to_process, dry_run=True)
            
            # Filter emails with actions
            emails_with_actions_df = self.all_fetched_emails[self.all_fetched_emails['id'].isin([p['email_id'] for p in self.dry_run_plans if p['actions']])]
            
            # Switch to email browser tab and populate
            self.root.after(0, lambda: self.notebook.select(2))
            self.root.after(0, lambda: self.email_tree.delete(*self.email_tree.get_children()))

            if not emails_with_actions_df.empty:
                for i, row in emails_with_actions_df.iterrows():
                    subject = row['subject'][:70]
                    sender = row['sender'][:40]
                    self.root.after(0, lambda i=i, subject=subject, sender=sender: self.email_tree.insert('', tk.END, iid=str(i), values=(i, subject, sender)))
            
            self.root.after(0, lambda: self._set_status(f"Dry run complete. Found {len(emails_with_actions_df)} emails with actions."))
        
        threading.Thread(target=dry_run_thread, daemon=True).start()


    def _handle_apply_rules(self):
        """Apply all rules to all fetched emails."""
        if self.all_fetched_emails.empty:
            self.root.after(0, lambda: messagebox.showerror('Error', 'Fetch emails first'))
            return

        if not messagebox.askyesno('Confirm', 'Apply all rules to all fetched emails? This may take a while.'):
            return

        def apply_rules_thread():
            emails_to_process = [EmailMetadata(**row) for index, row in self.all_fetched_emails.iterrows()]
            plans = self.rule_engine.evaluate_batch(emails_to_process, dry_run=False)
            
            try:
                results = []
                for plan in plans:
                    if not plan['actions']:
                        continue
                    
                    message_id = plan['email_id']
                    success = True
                    
                    for action in plan['actions']:
                        if action['type'] == 'label' and action.get('value'):
                            label_name = action['value']
                            labels = self.gmail_service.get_labels()
                            label_id = labels.get(label_name)
                            if not label_id:
                                label_id = self.gmail_service.create_label(label_name)
                            
                            if label_id:
                                success = success and self.gmail_service.apply_labels(message_id, [label_id])
                        elif action['type'] == 'archive':
                            success = success and self.gmail_service.archive_message(message_id)
                        elif action['type'] == 'mark_read':
                            success = success and self.gmail_service.mark_as_read(message_id)
                        elif action['type'] == 'download':
                            success = success and self.gmail_service.download_message(message_id)
                        elif action['type'] == 'delete':
                            success = success and self.gmail_service.delete_message(message_id)
                    
                    self.config_manager.log_action(plan)
                    results.append({'email_id': message_id, 'success': success})
                
                success_count = sum(1 for r in results if r['success'])
                self.root.after(0, lambda: messagebox.showinfo('Success', f"Applied actions to {success_count}/{len(results)} emails"))
                self.root.after(0, self._clear_preview_output)
            
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror('Error', f"Error applying actions: {e}"))

        threading.Thread(target=apply_rules_thread, daemon=True).start()

    
    def _refresh_audit_log(self):
        """Refresh and display audit log."""
        try:
            limit = int(self.audit_limit_var.get())
            entries = self.config_manager.get_audit_log(limit=limit)
            
            self.audit_listbox.delete(0, tk.END)
            
            for entry in reversed(entries):
                timestamp = entry.get('timestamp', 'N/A').split('.')[0]
                rule = entry.get('matched_rule', 'No rule')
                subject = entry.get('email_subject', 'N/A')[:40]
                actions = entry.get('actions', [])
                
                actions_str = ', '.join([f"{a['type']}:{a.get('value', '')}" for a in actions]) if actions else "None"

                display = f"[{timestamp}] Rule: {rule} | Sub: {subject}... | Actions: {actions_str}"
                self.audit_listbox.insert(tk.END, display)
        except Exception as e:
            messagebox.showerror('Error', f"Error loading audit log: {e}")

    @staticmethod
    def _format_size(size_bytes):
        """Format size in bytes to a human-readable string."""
        if size_bytes == 0:
            return "0 B"
        size_name = ("B", "KB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB")
        i = int(math.floor(math.log(size_bytes, 1024)))
        p = math.pow(1024, i)
        s = round(size_bytes / p, 2)
        return f"{s} {size_name[i]}"

def main():
    """Entry point for the GUI."""
    gui = InboxSieveGUI()
    gui.run()
