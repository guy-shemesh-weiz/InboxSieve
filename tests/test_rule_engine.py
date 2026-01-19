"""
Unit tests for the rules engine and components.
Run with: python -m pytest tests/
"""

import pytest
from src.rule_engine import Rule, EmailMetadata, RuleEngine, ActionType, Action


class TestRule:
    """Tests for individual rule matching."""
    
    def test_simple_from_match(self):
        rule = Rule(
            "test",
            {"from": "sender@example.com"},
            [{"type": "label", "value": "Test"}]
        )
        
        email = EmailMetadata(
            id="1", subject="Test", sender="sender@example.com",
            recipients=[], body_snippet="", labels=[]
        )
        
        assert rule.matches(email)
    
    def test_regex_subject_match(self):
        rule = Rule(
            "test",
            {"subject": "regex:invoice|receipt"},
            [{"type": "label", "value": "Receipts"}]
        )
        
        email = EmailMetadata(
            id="1", subject="Your invoice #123", sender="",
            recipients=[], body_snippet="", labels=[]
        )
        
        assert rule.matches(email)
    
    def test_multiple_conditions_all_match(self):
        rule = Rule(
            "test",
            {
                "from": "bank@example.com",
                "subject": "regex:statement|alert"
            },
            [{"type": "label", "value": "Finance"}]
        )
        
        email = EmailMetadata(
            id="1", subject="Account statement", sender="bank@example.com",
            recipients=[], body_snippet="", labels=[]
        )
        
        assert rule.matches(email)
    
    def test_multiple_conditions_one_fails(self):
        rule = Rule(
            "test",
            {
                "from": "bank@example.com",
                "subject": "statement"
            },
            [{"type": "label", "value": "Finance"}]
        )
        
        email = EmailMetadata(
            id="1", subject="Newsletter", sender="bank@example.com",
            recipients=[], body_snippet="", labels=[]
        )
        
        assert not rule.matches(email)
    
    def test_has_label_condition(self):
        rule = Rule(
            "test",
            {"has_label": "IMPORTANT"},
            [{"type": "skip"}]
        )
        
        email = EmailMetadata(
            id="1", subject="", sender="",
            recipients=[], body_snippet="", labels=["IMPORTANT"]
        )
        
        assert rule.matches(email)
    
    def test_exclude_label_condition(self):
        rule = Rule(
            "test",
            {"exclude_label": "SPAM"},
            [{"type": "label", "value": "Inbox"}]
        )
        
        email = EmailMetadata(
            id="1", subject="", sender="",
            recipients=[], body_snippet="", labels=["INBOX"]
        )
        
        assert rule.matches(email)


class TestRuleEngine:
    """Tests for rule engine evaluation."""
    
    def test_first_matching_rule_wins(self):
        rules = [
            Rule("Rule1", {"from": "test@example.com"}, [{"type": "label", "value": "A"}]),
            Rule("Rule2", {"from": "test@example.com"}, [{"type": "label", "value": "B"}]),
        ]
        engine = RuleEngine(rules)
        
        email = EmailMetadata(
            id="1", subject="", sender="test@example.com",
            recipients=[], body_snippet="", labels=[]
        )
        
        plan = engine.evaluate(email)
        assert plan["matched_rule"] == "Rule1"
    
    def test_idempotent_labeling(self):
        rules = [
            Rule("Receipts", {"subject": "receipt"}, [{"type": "label", "value": "Receipts"}])
        ]
        engine = RuleEngine(rules)
        
        # Email already has Receipts label
        email = EmailMetadata(
            id="1", subject="receipt", sender="",
            recipients=[], body_snippet="", labels=["Receipts"]
        )
        
        plan = engine.evaluate(email)
        # Should not add duplicate label
        assert len(plan["actions"]) == 0
    
    def test_no_matching_rule(self):
        rules = [
            Rule("Finance", {"from": "bank@example.com"}, [{"type": "label", "value": "Finance"}])
        ]
        engine = RuleEngine(rules)
        
        email = EmailMetadata(
            id="1", subject="", sender="shop@example.com",
            recipients=[], body_snippet="", labels=[]
        )
        
        plan = engine.evaluate(email)
        assert plan["matched_rule"] is None
        assert len(plan["actions"]) == 0
    
    def test_batch_evaluation(self):
        rules = [
            Rule("Test", {"from": "test@example.com"}, [{"type": "label", "value": "Test"}])
        ]
        engine = RuleEngine(rules)
        
        emails = [
            EmailMetadata("1", "Email 1", "test@example.com", [], "", []),
            EmailMetadata("2", "Email 2", "other@example.com", [], "", []),
            EmailMetadata("3", "Email 3", "test@example.com", [], "", []),
        ]
        
        plans = engine.evaluate_batch(emails)
        assert len(plans) == 3
        assert plans[0]["matched_rule"] == "Test"
        assert plans[1]["matched_rule"] is None
        assert plans[2]["matched_rule"] == "Test"


class TestAction:
    """Tests for action objects."""
    
    def test_action_to_dict(self):
        action = Action(ActionType.LABEL, "Finance")
        assert action.to_dict() == {"type": "label", "value": "Finance"}
    
    def test_archive_action(self):
        action = Action(ActionType.ARCHIVE)
        assert action.to_dict() == {"type": "archive", "value": None}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
