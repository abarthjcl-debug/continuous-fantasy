"""Cross-league scoring normalization.

Pipeline (see docs/pseudocode.md):
  raw points per team per period
    -> period z-scores within the league
    -> weighted season score per team
    -> empirical-Bayes shrinkage (regularization) across leagues

Global-rating composition across a user's leagues is intentionally NOT
implemented here yet; Andrew deferred that decision (breadth vs. average
quality) on Dec 16, 2026.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Hashable, TypeVar

TeamId = TypeVar("TeamId", bound=Hashable)


def period_z_scores(points_by_team: Mapping[TeamId, float]) -> dict[TeamId, float]:
    """Standardize one period's raw points within the league.

    Uses the sample standard deviation. A period with fewer than two teams,
    or with zero spread (everyone tied), carries no information, so every
    team gets 0.0 rather than a divide-by-zero or an inflated score.
    """
    if len(points_by_team) < 2:
        return {team: 0.0 for team in points_by_team}
    values = list(points_by_team.values())
    mu = statistics.fmean(values)
    sigma = statistics.stdev(values)  # sample stdev, per pseudocode decision
    if sigma == 0:
        return {team: 0.0 for team in points_by_team}
    return {team: (pts - mu) / sigma for team, pts in points_by_team.items()}


def league_season_scores(
    periods: Sequence[tuple[Mapping[TeamId, float], float]],
) -> dict[TeamId, float]:
    """Weighted mean of period z-scores per team.

    `periods` is a sequence of (z_by_team, weight); weight is typically the
    period length in days so uneven schedules (NBA weeks vs. NFL weeks)
    aggregate fairly. Teams missing from a period simply don't accrue that
    period's weight.
    """
    weighted_sum: dict[TeamId, float] = {}
    total_weight: dict[TeamId, float] = {}
    for z_by_team, weight in periods:
        if weight <= 0:
            raise ValueError("period weight must be positive")
        for team, z in z_by_team.items():
            weighted_sum[team] = weighted_sum.get(team, 0.0) + z * weight
            total_weight[team] = total_weight.get(team, 0.0) + weight
    return {team: weighted_sum[team] / total_weight[team] for team in weighted_sum}


def regularize(
    score: float,
    n_members: int,
    n_periods: int,
    k: float = 40.0,
) -> float:
    """Shrink a league score toward 0 by evidence strength.

    score_adj = score * n_eff / (n_eff + k), where n_eff = members x periods
    and k is a tunable prior strength. An 8-team league over a few periods is
    weaker evidence than a 14-team league over a full season, so it regresses
    harder to average.
    """
    if n_members <= 0 or n_periods <= 0:
        raise ValueError("n_members and n_periods must be positive")
    if k < 0:
        raise ValueError("k must be non-negative")
    n_eff = n_members * n_periods
    return score * n_eff / (n_eff + k)


def percentile_display(z: float) -> float:
    """Map a z-score to a percentile for UI display only (never for ranking)."""
    return 50.0 * (1.0 + math.erf(z / math.sqrt(2.0)))


def carry_continuous_rating(
    previous_rating: float,
    season_score: float,
    decay: float = 0.5,
) -> float:
    """Roll a continuous league's rating into the next real season.

    rating_new = decay * rating_old + (1 - decay) * season_score.
    Running-period leagues don't use this; their scores freeze at period end.
    """
    if not 0.0 <= decay <= 1.0:
        raise ValueError("decay must be between 0 and 1")
    return decay * previous_rating + (1.0 - decay) * season_score
