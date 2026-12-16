"""Backtest: replay real NBA game logs through the scoring system.

Simulates a league: draft top players by season-average fantasy points
(snake, auto-pick best available), then score weekly periods from real
stat lines and run the full normalization pipeline (period z-scores ->
weighted season score -> shrinkage). Sanity output: standings, spread of
z-scores, and whether the best roster actually wins.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from .draft import Draft
from .jobs import league_period_scores, regularized_league_scores, team_raw_points
from .nba import NBAAdapter


def fetch_stat_lines(date_from: str, date_to: str):
    """Real stat lines from stats.nba.com, fetched in weekly chunks
    (large ranges time out on stats.nba.com)."""
    adapter = NBAAdapter()
    lines = []
    cursor = date.fromisoformat(date_from)
    end = date.fromisoformat(date_to)
    while cursor <= end:
        chunk_end = min(cursor + timedelta(days=6), end)
        lines.extend(adapter.player_stats(f"{cursor.isoformat()}:{chunk_end.isoformat()}"))
        cursor = chunk_end + timedelta(days=1)
    return adapter, lines


def player_averages(adapter, lines) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    games: dict[str, int] = defaultdict(int)
    for line in lines:
        totals[line.player_external_id] += adapter.points(line)
        games[line.player_external_id] += 1
    return {pid: totals[pid] / games[pid] for pid in totals if games[pid] >= 3}


def run_backtest(
    date_from: str,
    date_to: str,
    n_teams: int = 8,
    roster_size: int = 10,
    period_days: int = 7,
) -> dict:
    adapter, lines = fetch_stat_lines(date_from, date_to)
    averages = player_averages(adapter, lines)
    ranked = sorted(averages, key=lambda pid: -averages[pid])

    team_ids = [f"Team {i + 1}" for i in range(n_teams)]
    draft = Draft(team_ids=team_ids, rounds=roster_size)
    draft.start()
    pool = iter(ranked)
    while draft.status == "live":
        draft.pick(draft.on_clock, next(pool))
    rosters = draft.rosters()
    roster_map = {pid: team for team, players in rosters.items() for pid in players}

    start = date.fromisoformat(date_from)
    end = date.fromisoformat(date_to)
    periods: list[tuple[dict[str, float], float]] = []
    period_rows = []
    cursor = start
    while cursor <= end:
        period_end = min(cursor + timedelta(days=period_days - 1), end)
        period_lines = [
            l for l in lines
            if cursor.isoformat() <= str(l.raw_stats.get("game_date", ""))[:10] <= period_end.isoformat()
        ]
        points = team_raw_points(roster_map, period_lines, adapter.points)
        for team in team_ids:
            points.setdefault(team, 0.0)
        z = league_period_scores(points)
        periods.append((z, float((period_end - cursor).days + 1)))
        period_rows.append({
            "period": f"{cursor.isoformat()}..{period_end.isoformat()}",
            "raw_points": {t: round(points[t], 1) for t in team_ids},
            "z_scores": {t: round(z[t], 2) for t in team_ids},
        })
        cursor = period_end + timedelta(days=1)

    final = regularized_league_scores(periods, n_members=n_teams)
    standings = sorted(final.items(), key=lambda kv: -kv[1])
    return {
        "date_from": date_from,
        "date_to": date_to,
        "n_teams": n_teams,
        "roster_size": roster_size,
        "stat_lines": len(lines),
        "periods": period_rows,
        "standings": [
            {"team": team, "regularized_score": round(score, 3),
             "roster_avg_points": round(
                 sum(averages[p] for p in rosters[team]) / len(rosters[team]), 1)}
            for team, score in standings
        ],
    }


if __name__ == "__main__":
    import json
    import sys

    result = run_backtest(sys.argv[1], sys.argv[2])
    print(json.dumps(result, indent=2))
