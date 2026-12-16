"""NFL and MLS adapters.

NFL source: nflverse player stats (parquet/CSV releases, no key).
MLS source: MLS stats API (unofficial JSON endpoints, no key).
Network isolated behind _fetch_*; normalization/scoring testable offline.
"""

from __future__ import annotations

from typing import Any

from .adapters import Game, Player, StatLine

NFL_DEFAULT_SCORING = {
    "pass_yds": 0.04, "pass_td": 4.0, "pass_int": -2.0,
    "rush_yds": 0.1, "rush_td": 6.0,
    "rec": 1.0, "rec_yds": 0.1, "rec_td": 6.0,  # PPR default
    "fumble_lost": -2.0,
}

_NFL_COLUMNS = {
    "passing_yards": "pass_yds", "passing_tds": "pass_td",
    "interceptions": "pass_int", "rushing_yards": "rush_yds",
    "rushing_tds": "rush_td", "receptions": "rec",
    "receiving_yards": "rec_yds", "receiving_tds": "rec_td",
    "fumbles_lost": "fumble_lost",
}

MLS_DEFAULT_SCORING = {
    "goals": 5.0, "assists": 3.0, "clean_sheet": 4.0,
    "saves": 0.5, "yellow": -1.0, "red": -3.0, "minutes": 0.0,
}


class _BaseAdapter:
    sport = ""
    default_scoring: dict[str, float] = {}

    def points(self, stat_line: StatLine, scoring_settings=None) -> float:
        weights = scoring_settings or self.default_scoring
        return sum(
            weights.get(s, 0.0) * float(v)
            for s, v in stat_line.raw_stats.items()
            if isinstance(v, (int, float))
        )

    def schedule(self, season: str) -> list[Game]:
        raise NotImplementedError(f"{self.sport} schedule lands with ingestion job")


class NFLAdapter(_BaseAdapter):
    sport = "nfl"
    default_scoring = NFL_DEFAULT_SCORING

    def list_players(self, payload=None) -> list[Player]:
        rows = payload if payload is not None else self._fetch_players()
        return [
            Player(str(r["player_id"]), r["player_display_name"],
                   r.get("recent_team", ""), (r.get("position", ""),))
            for r in rows
        ]

    def player_stats(self, period_id: str, payload=None) -> list[StatLine]:
        rows = payload if payload is not None else self._fetch_stats(period_id)
        return [
            StatLine(str(r["player_id"]),
                     {internal: r[col] for col, internal in _NFL_COLUMNS.items() if col in r})
            for r in rows
        ]

    def _fetch_players(self):
        raise NotImplementedError("nflverse fetch wired in ingestion job")

    def _fetch_stats(self, period_id: str):
        raise NotImplementedError("nflverse fetch wired in ingestion job")


class MLSAdapter(_BaseAdapter):
    sport = "mls"
    default_scoring = MLS_DEFAULT_SCORING

    def list_players(self, payload=None) -> list[Player]:
        rows = payload if payload is not None else self._fetch_players()
        return [
            Player(str(r["id"]), r["name"], r.get("club", ""), (r.get("position", ""),))
            for r in rows
        ]

    def player_stats(self, period_id: str, payload=None) -> list[StatLine]:
        rows = payload if payload is not None else self._fetch_stats(period_id)
        keys = ("goals", "assists", "clean_sheet", "saves", "yellow", "red", "minutes")
        return [
            StatLine(str(r["id"]), {k: r[k] for k in keys if k in r})
            for r in rows
        ]

    def _fetch_players(self):
        raise NotImplementedError("MLS API fetch wired in ingestion job")

    def _fetch_stats(self, period_id: str):
        raise NotImplementedError("MLS API fetch wired in ingestion job")
