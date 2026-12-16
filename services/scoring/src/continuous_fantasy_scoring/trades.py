"""Trade validation: multi-asset (players, future picks, FAAB)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Trade:
    team_a: str
    team_b: str
    assets_a: list[str] = field(default_factory=list)  # asset ids A sends
    assets_b: list[str] = field(default_factory=list)  # asset ids B sends
    status: str = "pending"  # pending | accepted | vetoed | executed | rejected


def validate_trade(
    trade: Trade,
    ownership: dict[str, str],
    roster_sizes: dict[str, int],
    max_roster: int,
) -> None:
    """ownership: asset_id -> team_id. Raises ValueError on any violation."""
    if trade.team_a == trade.team_b:
        raise ValueError("cannot trade with yourself")
    if not trade.assets_a and not trade.assets_b:
        raise ValueError("empty trade")
    for asset in trade.assets_a:
        if ownership.get(asset) != trade.team_a:
            raise ValueError(f"{trade.team_a} does not own {asset}")
    for asset in trade.assets_b:
        if ownership.get(asset) != trade.team_b:
            raise ValueError(f"{trade.team_b} does not own {asset}")
    # Roster legality post-trade (picks/FAAB don't take roster spots; caller
    # passes only player assets in roster_sizes accounting via asset prefixes)
    players_a = [a for a in trade.assets_a if a.startswith("player:")]
    players_b = [a for a in trade.assets_b if a.startswith("player:")]
    if roster_sizes[trade.team_a] - len(players_a) + len(players_b) > max_roster:
        raise ValueError(f"{trade.team_a} roster would exceed {max_roster}")
    if roster_sizes[trade.team_b] - len(players_b) + len(players_a) > max_roster:
        raise ValueError(f"{trade.team_b} roster would exceed {max_roster}")


def execute_trade(trade: Trade, ownership: dict[str, str]) -> dict[str, str]:
    if trade.status != "accepted":
        raise ValueError(f"cannot execute trade in status {trade.status}")
    new_ownership = dict(ownership)
    for asset in trade.assets_a:
        new_ownership[asset] = trade.team_b
    for asset in trade.assets_b:
        new_ownership[asset] = trade.team_a
    trade.status = "executed"
    return new_ownership
