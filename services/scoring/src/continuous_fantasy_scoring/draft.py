"""Draft logic: snake order, pick validation, keeper costs.

Pure functions/state, no I/O — the API layer persists and broadcasts.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def snake_order(team_ids: list[str], rounds: int) -> list[str]:
    """Pick sequence for a snake draft: forward, reverse, forward, ..."""
    order: list[str] = []
    for r in range(rounds):
        order.extend(team_ids if r % 2 == 0 else reversed(team_ids))
    return order


@dataclass
class Draft:
    team_ids: list[str]
    rounds: int
    status: str = "scheduled"  # scheduled | live | paused | complete
    picks: list[tuple[str, str]] = field(default_factory=list)  # (team, player)
    keepers: dict[str, list[str]] = field(default_factory=dict)  # team -> players

    @property
    def order(self) -> list[str]:
        return snake_order(self.team_ids, self.rounds)

    @property
    def on_clock(self) -> str | None:
        if self.status != "live" or len(self.picks) >= len(self.order):
            return None
        return self.order[len(self.picks)]

    @property
    def drafted(self) -> set[str]:
        kept = {p for players in self.keepers.values() for p in players}
        return kept | {player for _, player in self.picks}

    def start(self) -> None:
        if self.status != "scheduled":
            raise ValueError(f"cannot start draft in status {self.status}")
        self.status = "live"

    def pick(self, team_id: str, player_id: str) -> None:
        if self.status != "live":
            raise ValueError("draft is not live")
        if team_id != self.on_clock:
            raise ValueError(f"{team_id} is not on the clock ({self.on_clock} is)")
        if player_id in self.drafted:
            raise ValueError(f"player {player_id} already drafted/kept")
        self.picks.append((team_id, player_id))
        if len(self.picks) >= len(self.order):
            self.status = "complete"

    def rosters(self) -> dict[str, list[str]]:
        result = {t: list(self.keepers.get(t, [])) for t in self.team_ids}
        for team, player in self.picks:
            result[team].append(player)
        return result
