"""NBA data adapter.

Source: stats.nba.com via the `nba_api` package (unofficial, no key required).
Network calls are isolated behind `_fetch_*` methods so normalization and
scoring are unit-testable offline with fixture payloads.

Fantasy points use league-configurable weights over a fixed stat vocabulary:
pts, reb, ast, stl, blk, tov, fg3m, fg_pct... (percentages excluded from v1
points; counting stats only, matching the raw-points normalization design).
"""

from __future__ import annotations

from typing import Any

from .adapters import Game, Player, StatLine

# Default points-league weights (ESPN-style), overridable per league.
DEFAULT_SCORING: dict[str, float] = {
    "pts": 1.0,
    "reb": 1.0,
    "ast": 1.0,
    "stl": 1.0,
    "blk": 1.0,
    "tov": -1.0,
    "fg3m": 0.0,
}

# stats.nba.com column -> internal stat key
_STAT_COLUMNS = {
    "PTS": "pts",
    "REB": "reb",
    "AST": "ast",
    "STL": "stl",
    "BLK": "blk",
    "TOV": "tov",
    "FG3M": "fg3m",
    "FGM": "fgm",
    "FGA": "fga",
    "FTM": "ftm",
    "FTA": "fta",
    "MIN": "min",
}


class NBAAdapter:
    sport = "nba"

    def __init__(self, season: str = "2026-27") -> None:
        self.season = season

    # --- network layer (only place that touches stats.nba.com) ---
    def _fetch_players(self) -> list[dict[str, Any]]:
        from nba_api.stats.static import players as static_players

        return static_players.get_active_players()

    def _fetch_player_game_logs(self, date_from: str, date_to: str) -> list[dict[str, Any]]:
        from datetime import date

        from nba_api.stats.endpoints import playergamelogs

        def fmt(iso: str) -> str:  # stats.nba.com wants MM/DD/YYYY
            return date.fromisoformat(iso).strftime("%m/%d/%Y")

        last_exc: Exception | None = None
        for _ in range(3):  # stats.nba.com is flaky; retry timeouts
            try:
                logs = playergamelogs.PlayerGameLogs(
                    season_nullable=self.season,
                    date_from_nullable=fmt(date_from),
                    date_to_nullable=fmt(date_to),
                    timeout=60,
                )
                return logs.get_data_frames()[0].to_dict("records")
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        raise last_exc

    # --- adapter interface ---
    def list_players(self, payload: list[dict[str, Any]] | None = None) -> list[Player]:
        rows = payload if payload is not None else self._fetch_players()
        return [self._normalize_player(r) for r in rows]

    def schedule(self, season: str) -> list[Game]:
        raise NotImplementedError("NBA schedule ingestion lands with the API service")

    def player_stats(
        self,
        period_id: str,
        payload: list[dict[str, Any]] | None = None,
    ) -> list[StatLine]:
        """period_id is 'YYYY-MM-DD:YYYY-MM-DD' (inclusive date range)."""
        if payload is None:
            date_from, date_to = period_id.split(":")
            payload = self._fetch_player_game_logs(date_from, date_to)
        return [self._normalize_stat_line(r) for r in payload]

    def points(
        self,
        stat_line: StatLine,
        scoring_settings: dict[str, float] | None = None,
    ) -> float:
        weights = scoring_settings or DEFAULT_SCORING
        return sum(
            weights.get(stat, 0.0) * float(value)
            for stat, value in stat_line.raw_stats.items()
            if isinstance(value, (int, float))
        )

    # --- normalization ---
    @staticmethod
    def _normalize_player(row: dict[str, Any]) -> Player:
        return Player(
            external_id=str(row["id"]),
            name=row["full_name"],
            team=row.get("team_abbreviation", ""),
            positions=tuple(p.strip() for p in str(row.get("position", "")).split("-") if p.strip()),
        )

    @staticmethod
    def _normalize_stat_line(row: dict[str, Any]) -> StatLine:
        raw = {
            internal: row[column]
            for column, internal in _STAT_COLUMNS.items()
            if column in row
        }
        raw["game_id"] = str(row.get("GAME_ID", ""))
        raw["game_date"] = str(row.get("GAME_DATE", ""))[:10]
        raw["player_name"] = str(row.get("PLAYER_NAME", ""))
        return StatLine(player_external_id=str(row["PLAYER_ID"]), raw_stats=raw)
