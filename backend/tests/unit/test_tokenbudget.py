"""Uses the real tiktoken encoding (downloaded once, then cached)."""
import pytest

from app.modules.chatbot.tokenbudget import TokenBudget


def test_counts_tokens():
    budget = TokenBudget()
    assert budget.get_token_count("") == 0
    assert budget.get_token_count("hello world") == 2


def test_limit_is_inclusive():
    text = "What notice must a landlord give before entering?"
    n = TokenBudget().get_token_count(text)
    assert TokenBudget(n).check_budget(text) == (True, n)
    assert TokenBudget(n - 1).check_budget(text) == (False, n)


def test_default_limit_is_4000():
    assert TokenBudget().check_budget(" hello" * 4000) == (True, 4000)
    assert TokenBudget().check_budget(" hello" * 4001) == (False, 4001)


def test_stats_start_empty():
    assert TokenBudget().get_stats == {
        "total_input": 0, "total_output": 0, "requests": 0,
        "total_tokens": 0, "avg_per_request": 0,
    }


def test_record_usage_accumulates():
    budget = TokenBudget()
    budget.record_usage(10, 20)
    budget.record_usage(30, 40)
    stats = budget.get_stats
    assert (stats["total_input"], stats["total_output"], stats["requests"]) == (40, 60, 2)
    assert stats["total_tokens"] == 100
    assert stats["avg_per_request"] == 50


def test_special_token_text_is_counted_not_raised():
    assert TokenBudget().check_budget("<|endoftext|>")[0] is True
