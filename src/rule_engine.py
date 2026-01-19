"""
Core rules engine for InboxSieve.
Evaluates ordered rules against email metadata and generates action plans.
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from enum import Enum


class ActionType(Enum):
    """Supported action types for email messages."""
    LABEL = "label"
    ARCHIVE = "archive"
    SKIP = "skip"
    MARK_READ = "mark_read"
    DOWNLOAD = "download"
    DELETE = "delete"
    SPAM = "spam"


@dataclass
class Action:
    """Represents an action to be applied to an email."""
    action_type: ActionType
    value: Optional[str] = None  # label name for LABEL actions
    
    def to_dict(self):
        return {
            "type": self.action_type.value,
            "value": self.value
        }


@dataclass
class EmailMetadata:
    """Metadata extracted from a Gmail message."""
    id: str
    subject: str
    sender: str
    recipients: List[str]
    body_snippet: str
    labels: List[str]
    size: int = 0
    mailbox: str = "INBOX"
    date: str = ""
    
    def to_dict(self):
        return {
            "id": self.id,
            "subject": self.subject,
            "sender": self.sender,
            "recipients": self.recipients,
            "body_snippet": self.body_snippet,
            "labels": self.labels,
            "size": self.size,
            "mailbox": self.mailbox,
            "date": self.date
        }


class Rule:
    """
    Represents a single email rule.
    Rules are evaluated in order; the first matching rule determines actions.
    """
    
    def __init__(self, name: str, conditions: Dict[str, Any], actions: List[Dict[str, Any]]):
        self.name = name
        self.conditions = conditions
        self.actions = self._parse_actions(actions)
    
    def _parse_actions(self, actions: List[Dict[str, Any]]) -> List[Action]:
        """Convert action dicts to Action objects."""
        parsed = []
        for action in actions:
            action_type = ActionType(action["type"])
            value = action.get("value")
            parsed.append(Action(action_type, value))
        return parsed
    
    def matches(self, email: EmailMetadata) -> bool:
        """Check if email matches all conditions in this rule."""
        for condition_type, condition_value in self.conditions.items():
            if not self._check_condition(email, condition_type, condition_value):
                return False
        return True
    
    def _check_condition(self, email: EmailMetadata, condition_type: str, condition_value: Any) -> bool:
        """Evaluate a single condition against email metadata."""
        if condition_type == "from":
            return self._match_pattern(email.sender, condition_value)
        elif condition_type == "subject":
            return self._match_pattern(email.subject, condition_value)
        elif condition_type == "to":
            return any(self._match_pattern(recipient, condition_value) for recipient in email.recipients)
        elif condition_type == "has_label":
            return condition_value in email.labels
        elif condition_type == "body_contains":
            return self._match_pattern(email.body_snippet, condition_value)
        elif condition_type == "exclude_label":
            return condition_value not in email.labels
        elif condition_type == "mailbox":
            return email.mailbox.upper() == str(condition_value).upper()
        return False
    
    @staticmethod
    def _match_pattern(text: str, pattern: str) -> bool:
        """
        Match text against pattern (supports regex and simple substring matching).
        If pattern starts with 'regex:', treat as regex. Otherwise substring match.
        """
        if pattern.startswith("regex:"):
            try:
                regex_pattern = pattern[6:]
                return bool(re.search(regex_pattern, text, re.IGNORECASE))
            except re.error:
                return False
        else:
            return pattern.lower() in text.lower()
    
    def get_actions(self) -> List[Action]:
        """Return actions for this rule."""
        return self.actions
    
    def to_dict(self):
        return {
            "name": self.name,
            "conditions": self.conditions,
            "actions": [a.to_dict() for a in self.actions]
        }


class RuleEngine:
    """
    Main rules engine: evaluates ordered rules and generates action plans.
    Maintains idempotency by checking existing labels before applying.
    """
    
    def __init__(self, rules: List[Rule]):
        self.rules = rules
    
    def evaluate(self, email: EmailMetadata, dry_run: bool = True) -> Dict[str, Any]:
        """
        Evaluate all rules against an email and return action plan.
        
        Args:
            email: Email metadata to evaluate
            dry_run: If True, return plan without applying
            
        Returns:
            Action plan: {"email_id", "matched_rule", "actions", "dry_run"}
        """
        matched_rule = None
        actions = []
        
        # Evaluate rules in order; first match wins
        for rule in self.rules:
            if rule.matches(email):
                matched_rule = rule.name
                actions = rule.get_actions()
                break
        
        # Filter out duplicate labels (idempotency)
        actions = self._deduplicate_actions(email, actions)
        
        return {
            "email_id": email.id,
            "email_subject": email.subject,
            "matched_rule": matched_rule,
            "actions": [a.to_dict() for a in actions],
            "dry_run": dry_run
        }
    
    def evaluate_batch(self, emails: List[EmailMetadata], dry_run: bool = True) -> List[Dict[str, Any]]:
        """Evaluate multiple emails and return list of action plans."""
        return [self.evaluate(email, dry_run) for email in emails]
    
    @staticmethod
    def _deduplicate_actions(email: EmailMetadata, actions: List[Action]) -> List[Action]:
        """Remove label actions for labels already on the email (idempotency)."""
        filtered = []
        for action in actions:
            if action.action_type == ActionType.LABEL:
                if action.value not in email.labels:
                    filtered.append(action)
            else:
                filtered.append(action)
        return filtered
    
    def add_rule(self, rule: Rule):
        """Add a rule to the engine. Order matters."""
        self.rules.append(rule)
    
    def get_rules(self) -> List[Rule]:
        """Return all rules in order."""
        return self.rules
    
    def set_rules(self, rules: List[Rule]):
        """Replace all rules."""
        self.rules = rules
