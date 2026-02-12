"""
Configuration and rule management.
Loads/saves rules from YAML, manages audit logs.
"""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
import yaml
import pandas as pd

from src.rule_engine import Rule, EmailMetadata

logger = logging.getLogger(__name__)


class ConfigManager:
    """Load and save rule configurations."""
    
    def __init__(self, config_dir: str = 'config'):
        self.config_dir = Path(config_dir)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.rules_file = self.config_dir / 'rules.yaml'
        self.audit_file = self.config_dir / 'audit.log'
        self.emails_file = self.config_dir / 'emails.parquet'
        self.token_file = self.config_dir / 'token.pickle'

    @staticmethod
    def _as_path(path_value: Any) -> Path:
        if isinstance(path_value, Path):
            return path_value
        return Path(path_value)
    
    def load_rules(self) -> List[Rule]:
        """Load rules from YAML file."""
        rules_file = self._as_path(self.rules_file)
        if not rules_file.exists():
            return self._create_default_rules()
        
        try:
            rules_data = yaml.safe_load(rules_file.read_text(encoding="utf-8")) or {"rules": []}
        except Exception:
            logger.exception("Error loading rules")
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
        
        config_dir = self._as_path(self.config_dir)
        rules_file = self._as_path(self.rules_file)
        config_dir.mkdir(parents=True, exist_ok=True)
        try:
            rules_text = yaml.safe_dump(rules_data, default_flow_style=False, sort_keys=False)
            rules_file.write_text(rules_text, encoding="utf-8")
        except Exception:
            logger.exception("Error saving rules")
    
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
        
        config_dir = self._as_path(self.config_dir)
        audit_file = self._as_path(self.audit_file)
        config_dir.mkdir(parents=True, exist_ok=True)
        try:
            with audit_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry) + '\n')
        except Exception:
            logger.exception("Error writing audit log")
    
    def get_audit_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Read recent audit log entries."""
        audit_file = self._as_path(self.audit_file)
        if not audit_file.exists():
            return []
        
        entries = []
        try:
            with audit_file.open("r", encoding="utf-8") as f:
                for line in f:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        except Exception:
            logger.exception("Error reading audit log")
        
        return entries[-limit:]
    
    def save_emails(self, emails: List[EmailMetadata]):
        """Save fetched emails to a Parquet file."""
        config_dir = self._as_path(self.config_dir)
        emails_file = self._as_path(self.emails_file)
        config_dir.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame([e.to_dict() for e in emails])
        try:
            df.to_parquet(str(emails_file), index=False)
        except Exception:
            logger.exception("Error saving emails")

    def load_emails(self) -> pd.DataFrame:
        """Load emails from the Parquet cache."""
        emails_file = self._as_path(self.emails_file)
        if not emails_file.exists():
            return pd.DataFrame()
        
        try:
            return pd.read_parquet(str(emails_file))
        except Exception:
            logger.exception("Error loading emails")
            return pd.DataFrame()
