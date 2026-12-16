"""Offline tests for roster period breakdown (standings diagnostics)."""

from continuous_fantasy_scoring.adapters import StatLine
from continuous_fantasy_scoring.jobs import roster_period_breakdown
from continuous_fantasy_scoring.nba import NBAAdapter


def _line(pid, name, pts, reb=0, ast=0):
    return StatLine(pid, {"player_name": name, "pts": pts, "reb": reb, "ast": ast,
                          "stl": 0, "blk": 0, "tov": 0})


def test_breakdown_sums_real_games_per_drafted_player():
    adapter = NBAAdapter()
    lines = [_line("2544", "LeBron James", 30, 10, 8),
             _line("2544", "LeBron James", 20, 5, 5),
             _line("201939", "Stephen Curry", 40, 4, 6)]
    out = roster_period_breakdown(
        {"a": ["2544"], "b": ["201939"]}, lines, adapter.points)
    assert out["a"]["raw_points"] == 48.0 + 30.0
    assert out["a"]["players"][0]["games"] == 2
    assert out["a"]["players"][0]["name"] == "LeBron James"
    assert out["b"]["raw_points"] == 50.0


def test_unmatched_drafted_id_is_flagged_not_silent_zero():
    adapter = NBAAdapter()
    out = roster_period_breakdown(
        {"a": ["LeBron James"], "b": []},
        [_line("2544", "LeBron James", 30)], adapter.points)
    # A name typed instead of the external ID must surface as unmatched.
    assert out["a"]["unmatched_player_ids"] == ["LeBron James"]
    assert out["a"]["players"][0]["matched"] is False
    assert out["b"]["raw_points"] == 0.0
