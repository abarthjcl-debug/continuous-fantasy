"""Continuous Fantasy API (FastAPI).

v1 surface: health, leagues, teams, snake draft, standings.
State is in-process for now; Postgres persistence lands with the Mac stack
bring-up (schema in db/schema.sql already covers these entities).
"""

from __future__ import annotations

import itertools
import os
import sys
import unicodedata

sys.path.insert(
    0,
    os.path.join(os.path.dirname(__file__), "..", "..", "services", "scoring", "src"),
)

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from apps.api.store import Store
from continuous_fantasy_scoring.draft import Draft
from continuous_fantasy_scoring.trades import Trade, execute_trade, validate_trade
from continuous_fantasy_scoring.waivers import WaiverClaim, process_waivers, rollover_continuous
from continuous_fantasy_scoring.jobs import league_period_scores
from continuous_fantasy_scoring.normalization import percentile_display

app = FastAPI(title="Continuous Fantasy")

_ids = itertools.count(1)
store = Store()
leagues: dict[str, dict] = store.load("leagues")
drafts: dict[str, Draft] = {}


def _persist() -> None:
    store.save("leagues", leagues)
    store.save("drafts", {
        lid: {"team_ids": d.team_ids, "rounds": d.rounds, "status": d.status,
              "picks": d.picks, "keepers": d.keepers}
        for lid, d in drafts.items()
    })


for _lid, _d in store.load("drafts").items():
    _draft = Draft(team_ids=_d["team_ids"], rounds=_d["rounds"],
                   status=_d["status"], keepers=_d.get("keepers", {}))
    _draft.picks = [tuple(p) for p in _d.get("picks", [])]
    drafts[_lid] = _draft
if leagues:
    _ids = itertools.count(max(int(i) for i in leagues) + 100)


class LeagueIn(BaseModel):
    name: str
    sport: str  # nba | nfl | mls
    mode: str = "continuous"  # continuous | running_period
    period_start: str | None = None
    period_end: str | None = None


class TeamIn(BaseModel):
    name: str
    user_id: str


class DraftIn(BaseModel):
    rounds: int = 13


class PickIn(BaseModel):
    team_id: str
    player_id: str


class TradeIn(BaseModel):
    team_a: str
    team_b: str
    assets_a: list[str] = []  # player ids A sends
    assets_b: list[str] = []  # player ids B sends


class StandingsIn(BaseModel):
    team_points: dict[str, float]


@app.get("/")
def index():
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "..", "web", "index.html")
    )


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/leagues")
def create_league(body: LeagueIn):
    if body.sport not in ("nba", "nfl", "mls"):
        raise HTTPException(422, "sport must be nba, nfl, or mls")
    if body.mode == "running_period" and not (body.period_start and body.period_end):
        raise HTTPException(422, "running_period leagues need period bounds")
    league_id = str(next(_ids))
    leagues[league_id] = {**body.model_dump(), "id": league_id, "teams": {}}
    _persist()
    return leagues[league_id]


@app.post("/leagues/{league_id}/teams")
def add_team(league_id: str, body: TeamIn):
    league = leagues.get(league_id) or _404("league")
    team_id = str(next(_ids))
    league["teams"][team_id] = {"id": team_id, **body.model_dump()}
    _persist()
    return league["teams"][team_id]


@app.post("/leagues/{league_id}/draft")
def start_draft(league_id: str, body: DraftIn):
    league = leagues.get(league_id) or _404("league")
    team_ids = list(league["teams"])
    if len(team_ids) < 2:
        raise HTTPException(422, "need at least 2 teams to draft")
    draft = Draft(team_ids=team_ids, rounds=body.rounds)
    draft.start()
    drafts[league_id] = draft
    _persist()
    return {"status": draft.status, "on_clock": draft.on_clock, "order": draft.order}


def _fold(text: str) -> str:
    """Lowercase, strip accents, collapse spacing: 'LeBron  James' -> 'lebron james'."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.strip().lower().split())


def _canonical_player_id(raw: str) -> str:
    """Resolve a pick to one canonical ID so the same player cannot be
    drafted twice under different spellings (name vs ID, case, accents).
    Accepts full name, last name, or unambiguous partial name."""
    key = _fold(raw)
    for pid, name, _team, _pos in DEMO_PLAYERS:
        if key in (pid.lower(), _fold(name)):
            return pid
    matches = [pid for pid, name, _t, _p in DEMO_PLAYERS
               if key and key in _fold(name)]
    if len(matches) == 1:
        return matches[0]
    return key


@app.post("/leagues/{league_id}/draft/pick")
def make_pick(league_id: str, body: PickIn):
    draft = drafts.get(league_id) or _404("draft")
    player_id = _canonical_player_id(body.player_id)
    if player_id in draft.drafted:
        owner = next(
            (t for t, r in draft.rosters().items() if player_id in r), "another team"
        )
        raise HTTPException(409, f"player {player_id} already drafted by {owner}")
    try:
        draft.pick(body.team_id, player_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    _persist()
    return {"status": draft.status, "on_clock": draft.on_clock,
            "drafted": sorted(draft.drafted), "rosters": draft.rosters()}


class PeriodStandingsIn(BaseModel):
    date_from: str
    date_to: str


@app.post("/leagues/{league_id}/standings")
def standings(league_id: str, body: PeriodStandingsIn):
    """Standings from the actual draft rosters scored over a real period.

    Reuses the backtest pipeline: fetch real stat lines for the period,
    sum fantasy points per roster, normalize within the league.
    """
    league = leagues.get(league_id) or _404("league")
    if league["sport"] != "nba":
        raise HTTPException(
            422,
            f"real-game standings are NBA-only for now; "
            f"{league['sport'].upper()} has no live stat source wired up yet",
        )
    from datetime import date

    try:
        start, end = date.fromisoformat(body.date_from), date.fromisoformat(body.date_to)
    except ValueError as exc:
        raise HTTPException(422, "dates must be YYYY-MM-DD") from exc
    if end < start:
        raise HTTPException(422, "date_to is before date_from")
    if (end - start).days > 366:
        raise HTTPException(422, "period is longer than a year")
    draft = drafts.get(league_id) or _404("draft")
    from continuous_fantasy_scoring.backtest import fetch_stat_lines
    from continuous_fantasy_scoring.jobs import (
        league_period_scores,
        roster_period_breakdown,
    )

    try:
        adapter, lines = fetch_stat_lines(body.date_from, body.date_to)
    except Exception as exc:
        raise HTTPException(502, f"data fetch failed: {exc}") from exc
    rosters = {team: draft.rosters().get(team, []) for team in draft.team_ids}
    breakdown = roster_period_breakdown(rosters, lines, adapter.points)
    points = {team: breakdown[team]["raw_points"] for team in draft.team_ids}
    z = league_period_scores(points)
    return {
        "period": f"{body.date_from}..{body.date_to}",
        "stat_lines": len(lines),
        "standings": {
            team: {
                "raw_points": points[team],
                "z_score": round(z[team], 3),
                "percentile": round(percentile_display(z[team]), 1),
                "roster": [
                    r["name"] or r["player_id"]
                    for r in breakdown[team]["players"]
                ],
                "players": breakdown[team]["players"],
                "unmatched_player_ids": breakdown[team]["unmatched_player_ids"],
            }
            for team in draft.team_ids
        },
    }


def _404(what: str):
    raise HTTPException(404, f"{what} not found")


@app.post("/leagues/{league_id}/trades")
def propose_trade(league_id: str, body: TradeIn):
    """Validate and execute a player-for-player trade against draft rosters."""
    draft = drafts.get(league_id) or _404("draft")
    rosters = draft.rosters()
    ownership = {
        f"player:{player}": team
        for team, players in rosters.items() for player in players
    }
    trade = Trade(
        team_a=body.team_a, team_b=body.team_b,
        assets_a=[f"player:{a}" for a in body.assets_a],
        assets_b=[f"player:{b}" for b in body.assets_b],
    )
    try:
        validate_trade(trade, ownership, {t: len(r) for t, r in rosters.items()}, max_roster=30)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    trade.status = "accepted"
    new_ownership = execute_trade(trade, ownership)
    # Apply back onto rosters via picks rewrite: simplest is keeper-style store
    draft.keepers = {
        team: [a.split(":", 1)[1] for a, owner in new_ownership.items() if owner == team]
        for team in draft.team_ids
    }
    draft.picks = []
    draft.status = "complete"
    _persist()
    return {"status": trade.status, "rosters": draft.rosters()}


DEMO_PLAYERS = [
    ("2544", "LeBron James", "LAL", ["F"]), ("201939", "Stephen Curry", "GSW", ["G"]),
    ("203507", "Giannis Antetokounmpo", "MIL", ["F"]), ("1629029", "Luka Doncic", "LAL", ["G"]),
    ("1628369", "Jayson Tatum", "BOS", ["F"]), ("203954", "Joel Embiid", "PHI", ["C"]),
    ("1627759", "Jaylen Brown", "BOS", ["G", "F"]), ("1641705", "Victor Wembanyama", "SAS", ["C"]),
    ("1628983", "Shai Gilgeous-Alexander", "OKC", ["G"]), ("203999", "Nikola Jokic", "DEN", ["C"]),
    ("1629637", "Ja Morant", "MEM", ["G"]), ("1628378", "Donovan Mitchell", "CLE", ["G"]),
]


@app.get("/players")
def list_players(sport: str = "nba", q: str = ""):
    """Player pool from ingestion (players table); demo seed until first ingest."""
    players = []
    dsn = os.environ.get("DATABASE_URL")
    if dsn:
        try:
            import psycopg

            with psycopg.connect(dsn) as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT external_id, name, team, positions FROM players "
                    "WHERE sport = %s AND name ILIKE %s ORDER BY name LIMIT 100",
                    (sport, f"%{q}%"),
                )
                players = [
                    {"external_id": r[0], "name": r[1], "team": r[2], "positions": r[3]}
                    for r in cur.fetchall()
                ]
        except Exception:
            players = []
    if not players:
        players = [
            {"external_id": pid, "name": name, "team": team, "positions": pos}
            for pid, name, team, pos in DEMO_PLAYERS
            if q.lower() in name.lower()
        ]
    return {"sport": sport, "players": players}


class WaiverIn(BaseModel):
    claims: list[dict]
    faab_balances: dict[str, float] = {}
    priority: list[str] = []


@app.post("/leagues/{league_id}/waivers")
def run_waivers(league_id: str, body: WaiverIn):
    draft = drafts.get(league_id) or _404("draft")
    claims = [WaiverClaim(**c) for c in body.claims]
    balances = body.faab_balances or {t: 100.0 for t in draft.team_ids}
    rosters, balances, winners = process_waivers(
        claims, draft.rosters(), balances,
        body.priority or draft.team_ids, max_roster=30,
    )
    draft.keepers = rosters
    draft.picks = []
    _persist()
    return {"rosters": rosters, "faab_balances": balances,
            "winners": [vars(w) for w in winners]}


class RolloverIn(BaseModel):
    season_scores: dict[str, float]
    keeper_limit: int = 3
    keeper_choices: dict[str, list[str]] | None = None


@app.post("/leagues/{league_id}/rollover")
def rollover(league_id: str, body: RolloverIn):
    league = leagues.get(league_id) or _404("league")
    if league["mode"] != "continuous":
        raise HTTPException(422, "only continuous leagues roll over; running-period leagues settle")
    draft = drafts.get(league_id) or _404("draft")
    try:
        result = rollover_continuous(
            draft.rosters(), body.season_scores,
            keeper_limit=body.keeper_limit, keeper_choices=body.keeper_choices,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"keepers": result.keepers, "draft_order": result.draft_order,
            "archived_standings": result.archived_standings}


class BacktestIn(BaseModel):
    date_from: str = "2026-11-18"
    date_to: str = "2026-12-15"
    n_teams: int = 8
    roster_size: int = 10


@app.post("/backtest")
def backtest(body: BacktestIn):
    """Replay real NBA games through draft + normalization pipeline."""
    from continuous_fantasy_scoring.backtest import run_backtest

    try:
        return run_backtest(body.date_from, body.date_to, body.n_teams, body.roster_size)
    except Exception as exc:  # stats.nba.com timeouts etc.
        raise HTTPException(502, f"data fetch failed: {exc}") from exc
