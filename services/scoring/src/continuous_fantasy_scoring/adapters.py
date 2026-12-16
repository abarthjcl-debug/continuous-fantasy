"""Per-sport data adapter interface (v1 sports: NBA, NFL, MLS).

Adapters normalize an external source into internal shapes; raw payloads are
stored verbatim (JSONB) before normalization so ingestion can be replayed.
Concrete adapters land one sport at a time, NBA first (in season).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

SUPPORTED_SPORTS = ("nba", "nfl", "mls")


@dataclass(frozen=True)
class Player:
    external_id: str
    name: str
    team: str
    positions: tuple[str, ...]


@dataclass(frozen=True)
class Game:
    external_id: str
    starts_at: str  # ISO 8601
    home: str
    away: str


@dataclass(frozen=True)
class StatLine:
    player_external_id: str
    raw_stats: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class SportAdapter(Protocol):
    sport: str

    def list_players(self) -> list[Player]: ...

    def schedule(self, season: str) -> list[Game]: ...

    def player_stats(self, period_id: str) -> list[StatLine]: ...

    def points(self, stat_line: StatLine, scoring_settings: dict[str, float]) -> float:
        """League-configurable scoring weights applied to a raw stat line."""
        ...
