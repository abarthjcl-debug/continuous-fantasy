"""Offline tests for the NBA adapter (fixture payloads, no network)."""

from continuous_fantasy_scoring.adapters import StatLine
from continuous_fantasy_scoring.nba import DEFAULT_SCORING, NBAAdapter

PLAYER_ROW = {
    "id": 2544,
    "full_name": "LeBron James",
    "team_abbreviation": "LAL",
    "position": "F",
}

GAME_LOG_ROW = {
    "PLAYER_ID": 2544,
    "GAME_ID": "0022600123",
    "GAME_DATE": "2026-12-15",
    "MIN": 36,
    "PTS": 30,
    "REB": 10,
    "AST": 8,
    "STL": 2,
    "BLK": 1,
    "TOV": 4,
    "FG3M": 3,
    "FGM": 11,
    "FGA": 20,
    "FTM": 5,
    "FTA": 6,
}


def test_normalize_player():
    (player,) = NBAAdapter().list_players(payload=[PLAYER_ROW])
    assert player.external_id == "2544"
    assert player.name == "LeBron James"
    assert player.team == "LAL"
    assert player.positions == ("F",)


def test_normalize_stat_line_maps_columns():
    (line,) = NBAAdapter().player_stats("2026-12-15:2026-12-15", payload=[GAME_LOG_ROW])
    assert line.player_external_id == "2544"
    assert line.raw_stats["pts"] == 30
    assert line.raw_stats["tov"] == 4
    assert line.raw_stats["game_id"] == "0022600123"


def test_default_points():
    adapter = NBAAdapter()
    (line,) = adapter.player_stats("x", payload=[GAME_LOG_ROW])
    # 30 pts + 10 reb + 8 ast + 2 stl + 1 blk - 4 tov = 47
    assert adapter.points(line) == 47.0


def test_custom_scoring_weights():
    adapter = NBAAdapter()
    line = StatLine("1", {"pts": 10, "reb": 10, "fg3m": 4})
    weights = {**DEFAULT_SCORING, "reb": 1.2, "fg3m": 0.5}
    assert adapter.points(line, weights) == 10 + 12 + 2


def test_unknown_stats_ignored():
    adapter = NBAAdapter()
    line = StatLine("1", {"pts": 5, "plus_minus": 99})
    assert adapter.points(line) == 5.0
