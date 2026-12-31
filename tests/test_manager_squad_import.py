"""Offline regression tests for permanent squad selection around Free Hit."""
from manager_squad_import import (
    free_hit_gameweeks,
    permanent_squad_gameweeks,
    same_player_ids,
)


def test_free_hit_gameweeks_are_normalized():
    history = {
        "chips": [
            {"name": "freehit", "event": 18},
            {"name": "wildcard", "event": 7},
            {"name": "free_hit", "event": 24},
            {"name": "bboost", "event": 10},
        ]
    }
    assert free_hit_gameweeks(history) == {18, 24}


def test_permanent_snapshots_skip_free_hit_but_keep_wildcard():
    history = {
        "chips": [
            {"name": "freehit", "event": 18},
            {"name": "wildcard", "event": 7},
        ]
    }
    assert permanent_squad_gameweeks([18, 17, 16, 7, 6], history) == [17, 16, 7, 6]


def test_permanent_snapshots_are_newest_first_and_unique():
    assert permanent_squad_gameweeks([12, 10, 12, 11], {}) == [12, 11, 10]


def test_private_squad_comparison_uses_player_identity():
    squad = set(range(1, 16))
    assert same_player_ids(squad, set(reversed(range(1, 16))))
    assert not same_player_ids(squad, set(range(2, 17)))
    assert not same_player_ids(set(range(1, 15)), set(range(1, 15)))


def test_missing_or_malformed_history_is_safe():
    assert free_hit_gameweeks({}) == set()
    assert free_hit_gameweeks(None) == set()
    assert free_hit_gameweeks({"chips": [{"name": "freehit", "event": "bad"}]}) == set()
