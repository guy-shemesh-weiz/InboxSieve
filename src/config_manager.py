"""
Configuration and rule management.
Loads/saves rules from YAML, manages audit logs.
"""

import json
import os
from datetime import datetime
from typing import List, Dict, Any
import yaml
import pandas as pd

from src.rule_engine import Rule, EmailMetadata


class ConfigManager:
    """Load and save rule configurations."""
    
    LABEL_PRESETS = {
        "Finance": "💰 Finance",
        "School": "🎓 School",
        "Work": "💼 Work",
        "Receipts": "🧾 Receipts",
        "Subscriptions": "📬 Subscriptions"
    }
    
    def __init__(self, config_dir: str = 'config'):
        self.config_dir = config_dir
        os.makedirs(config_dir, exist_ok=True)
        self.rules_file = os.path.join(config_dir, 'rules.yaml')
        self.audit_file = os.path.join(config_dir, 'audit.log')
        self.emails_file = os.path.join(config_dir, 'emails.parquet')
        self.token_file = os.path.join(config_dir, 'token.pickle')
    
    def load_rules(self) -> List[Rule]:
        """Load rules from YAML file."""
        if not os.path.exists(self.rules_file):
            return self._create_default_rules()
        
        try:
            with open(self.rules_file, 'r') as f:
                rules_data = yaml.safe_load(f) or {"rules": []}
        except Exception as e:
            print(f"Error loading rules: {e}")
            return []
        
        rules = []
        for rule_data in rules_data.get('rules', []):
            rule = Rule(
                name=rule_data['name'],
                conditions=rule_data.get('conditions', {}),
                actions=rule_data.get('actions', [])
            )
            rules.append(rule)
        
        return rules
    
    def save_rules(self, rules: List[Rule]):
        """Save rules to YAML file."""
        rules_data = {
            'rules': [r.to_dict() for r in rules]
        }
        
        os.makedirs(self.config_dir, exist_ok=True)
        try:
            with open(self.rules_file, 'w') as f:
                yaml.dump(rules_data, f, default_flow_style=False)
        except Exception as e:
            print(f"Error saving rules: {e}")
    
    def _create_default_rules(self) -> List[Rule]:
        """Create default starter rules."""
        default_rules = [
            Rule(
                name="Finance",
                conditions={"from": "regex:bank|paypal|stripe|amex"},
                actions=[{"type": "label", "value": "Finance"}]
            ),
            Rule(
                name="Receipts",
                conditions={"subject": "regex:order|receipt|invoice|confirmation"},
                actions=[{"type": "label", "value": "Receipts"}]
            ),
            Rule(
                name="Subscriptions",
                conditions={"from": "regex:noreply|no-reply", "subject": "regex:subscription|billing"},
                actions=[{"type": "label", "value": "Subscriptions"}]
            )
        ]
        self.save_rules(default_rules)
        return default_rules
    
    def log_action(self, action_plan: Dict[str, Any]):
        """Log an executed action plan to audit log."""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "email_id": action_plan.get("email_id"),
            "email_subject": action_plan.get("email_subject"),
            "matched_rule": action_plan.get("matched_rule"),
            "actions": action_plan.get("actions"),
            "dry_run": action_plan.get("dry_run", True)
        }
        
        os.makedirs(self.config_dir, exist_ok=True)
        try:
            with open(self.audit_file, 'a') as f:
                f.write(json.dumps(log_entry) + '\n')
        except Exception as e:
            print(f"Error writing audit log: {e}")
    
    def get_audit_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Read recent audit log entries."""
        if not os.path.exists(self.audit_file):
            return []
        
        entries = []
        try:
            with open(self.audit_file, 'r') as f:
                for line in f:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        except Exception as e:
            print(f"Error reading audit log: {e}")
        
        return entries[-limit:]
    
    def save_emails(self, emails: List[EmailMetadata]):
        """Save fetched emails to a Parquet file."""
        os.makedirs(self.config_dir, exist_ok=True)
        df = pd.DataFrame([e.to_dict() for e in emails])
        try:
            df.to_parquet(self.emails_file, index=False)
        except Exception as e:
            print(f"Error saving emails: {e}")

    def load_emails(self) -> pd.DataFrame:
        """Load emails from the Parquet cache."""
        if not os.path.exists(self.emails_file):
            return pd.DataFrame()
        
        try:
            return pd.read_parquet(self.emails_file)
        except Exception as e:
            print(f"Error loading emails: {e}")
            return pd.DataFrame()

    @staticmethod
    def get_label_presets() -> Dict[str, str]:
        """Return standard label presets."""
        return ConfigManager.LABEL_PRESETS
