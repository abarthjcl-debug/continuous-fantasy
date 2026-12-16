"""Waivers/FAAB and continuous-league season rollover."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class WaiverClaim:
    team_id: str
    player_id: str
    bid: float = 0.0  # FAAB dollars; 0 = rolling priority claim
    drop_player_id: str | None = None


def process_waivers(
    claims: list[WaiverClaim],
    rosters: dict[str, list[str]],
    faab_balances: dict[str, float],
    priority: list[str],
    max_roster: int = 15,
) -> tuple[dict[str, list[str]], dict[str, float], list[WaiverClaim]]:
    """Resolve one waiver run. Highest bid wins; ties break by priority order.

    Returns (new_rosters, new_balances, winning_claims).
    """
    rosters = {t: list(r) for t, r in rosters.items()}
    balances = dict(faab_balances)
    taken = {p for r in rosters.values() for p in r}
    rank = {team: i for i, team in enumerate(priority)}
    ordered = sorted(claims, key=lambda c: (-c.bid, rank.get(c.team_id, 999)))
    winners: list[WaiverClaim] = []
    for claim in ordered:
        if claim.player_id in taken:
            continue
        if claim.bid > balances.get(claim.team_id, 0.0):
            continue
        roster = rosters.setdefault(claim.team_id, [])
        if claim.drop_player_id and claim.drop_player_id in roster:
            roster.remove(claim.drop_player_id)
            taken.discard(claim.drop_player_id)
        if len(roster) >= max_roster:
            continue
        roster.append(claim.player_id)
        taken.add(claim.player_id)
        balances[claim.team_id] = balances.get(claim.team_id, 0.0) - claim.bid
        winners.append(claim)
    return rosters, balances, winners


@dataclass
class RolloverResult:
    keepers: dict[str, list[str]] = field(default_factory=dict)
    draft_order: list[str] = field(default_factory=list)
    archived_standings: list[tuple[str, float]] = field(default_factory=list)


def rollover_continuous(
    rosters: dict[str, list[str]],
    season_scores: dict[str, float],
    keeper_limit: int = 3,
    keeper_choices: dict[str, list[str]] | None = None,
) -> RolloverResult:
    """End-of-season rollover for a continuous league.

    Keepers: manager choices if given (validated), else top of roster order.
    Next draft order: reverse standings (worst first).
    """
    keepers: dict[str, list[str]] = {}
    for team, roster in rosters.items():
        chosen = (keeper_choices or {}).get(team, roster[:keeper_limit])
        invalid = [p for p in chosen if p not in roster]
        if invalid:
            raise ValueError(f"{team} cannot keep non-roster players {invalid}")
        keepers[team] = list(chosen[:keeper_limit])
    standings = sorted(season_scores.items(), key=lambda kv: -kv[1])
    return RolloverResult(
        keepers=keepers,
        draft_order=[team for team, _ in reversed(standings)],
        archived_standings=standings,
    )
