"""Conditional branch grammar unit tests."""

from __future__ import annotations

from core.branch import evaluate_condition, select_branches


def test_equality_true() -> None:
    assert evaluate_condition("x.v == 5", {"x": {"v": 5}}) is True


def test_equality_false() -> None:
    assert evaluate_condition("x.v == 6", {"x": {"v": 5}}) is False


def test_comparison_operators() -> None:
    assert evaluate_condition("x.v > 3", {"x": {"v": 5}}) is True
    assert evaluate_condition("x.v <= 4", {"x": {"v": 5}}) is False


def test_catch_all_keywords_always_match() -> None:
    assert evaluate_condition("true", {}) is True
    assert evaluate_condition("else", {}) is True
    assert evaluate_condition("default", {}) is True


def test_malformed_condition_is_false() -> None:
    assert evaluate_condition("garbage here now", {}) is False
    assert evaluate_condition("x.v", {"x": {"v": 5}}) is False


_CONFIG = {"cases": [{"when": "x.v == 5", "to": ["a"]}, {"when": "else", "to": ["b"]}]}


def test_select_picks_first_matching_case() -> None:
    assert select_branches(_CONFIG, {"x": {"v": 5}}) == ["a"]


def test_select_falls_through_to_else() -> None:
    assert select_branches(_CONFIG, {"x": {"v": 9}}) == ["b"]


def test_select_returns_empty_when_nothing_matches() -> None:
    config = {"cases": [{"when": "x.v == 5", "to": ["a"]}]}
    assert select_branches(config, {"x": {"v": 9}}) == []
