"""Ingestion + standings jobs for the scoring worker.

Flow: adapter -> players/stat_lines tables (raw payload kept) -> per-period
team raw points -> period z-scores -> regularized league scores.

Database access is isolated in `connect()` (psycopg, DATABASE_URL env).
Pure aggregation helpers are unit-tested offline.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from typing import Any, Iterable

from .adapters import StatLine
from .normalization import league_season_scores as _season_scores
from .normalization import period_z_scores, regularize
from .nba import NBAAdapter


def connect():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"])


def upsert_players(conn, sport: str, players: Iterable[Any]) -> int:
    rows = [(sport, p.external_id, p.name, p.team, list(p.positions)) for p in players]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO players (sport, external_id, name, team, positions)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (sport, external_id) DO UPDATE
              SET name = EXCLUDED.name, team = EXCLUDED.team,
                  positions = EXCLUDED.positions
            """,
            rows,
        )
    conn.commit()
    return len(rows)


def team_raw_points(
    roster: dict[str, str],
    stat_lines: Iterable[StatLine],
    points_fn,
    scoring_settings: dict[str, float] | None = None,
) -> dict[str, float]:
    """roster maps player_external_id -> team_id. Returns team_id -> points."""
    totals: dict[str, float] = defaultdict(float)
    for line in stat_lines:
        team = roster.get(line.player_external_id)
        if team is not None:
            totals[team] += points_fn(line, scoring_settings)
    return dict(totals)


def roster_period_breakdown(
    rosters: dict[str, list[str]],
    stat_lines: Iterable[StatLine],
    points_fn,
    scoring_settings: dict[str, float] | None = None,
) -> dict[str, dict]:
    """Per-team, per-player points for a period, with match diagnostics.

    A drafted player with no stat lines in the period (injured, no games,
    or an ID that does not match the data source) shows up as unmatched
    instead of silently contributing zero, so a broken ID mapping is
    visible in the standings rather than hidden inside a team total.
    """
    lines = list(stat_lines)
    names = {
        str(line.player_external_id): str(line.raw_stats.get("player_name", ""))
        for line in lines
    }
    by_player: dict[str, list[StatLine]] = defaultdict(list)
    for line in lines:
        by_player[str(line.player_external_id)].append(line)
    out: dict[str, dict] = {}
    for team, players in rosters.items():
        rows = []
        for pid in players:
            pid = str(pid)
            player_lines = by_player.get(pid, [])
            rows.append({
                "player_id": pid,
                "name": names.get(pid, ""),
                "games": len(player_lines),
                "points": round(
                    sum(points_fn(line, scoring_settings) for line in player_lines), 1
                ),
                "matched": bool(player_lines),
            })
        out[team] = {
            "raw_points": round(sum(r["points"] for r in rows), 1),
            "players": rows,
            "unmatched_player_ids": [r["player_id"] for r in rows if not r["matched"]],
        }
    return out


def league_period_scores(team_points: dict[str, float]) -> dict[str, float]:
    """Raw points -> within-league z-scores for one scoring period."""
    return period_z_scores(team_points)


def regularized_league_scores(
    periods: list[tuple[dict[str, float], float]],
    n_members: int,
    k: float = 40.0,
) -> dict[str, float]:
    """Weighted season score per team, shrunk by evidence strength."""
    season = _season_scores(periods)
    return {
        team: regularize(score, n_members, len(periods), k)
        for team, score in season.items()
    }


def ingest_nba_period(period_id: str) -> dict[str, int]:
    """Fetch NBA players + stat lines for a date range and store them."""
    adapter = NBAAdapter()
    conn = connect()
    try:
        n_players = upsert_players(conn, "nba", adapter.list_players())
        lines = adapter.player_stats(period_id)
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO stat_lines (sport, player_external_id, period_id, raw_stats)
                VALUES ('nba', %s, %s, %s)
                ON CONFLICT (sport, player_external_id, period_id) DO UPDATE
                  SET raw_stats = EXCLUDED.raw_stats
                """,
                [(l.player_external_id, period_id, json.dumps(l.raw_stats)) for l in lines],
            )
        conn.commit()
        return {"players": n_players, "stat_lines": len(lines)}
    finally:
        conn.close()


if __name__ == "__main__":
    import sys

    period = sys.argv[1] if len(sys.argv) > 1 else "2026-12-15:2026-12-15"
    print(ingest_nba_period(period))
