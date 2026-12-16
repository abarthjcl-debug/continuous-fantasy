# Continuous Fantasy — Pseudocode
Draft Dec 16, 2026. Sports v1: NBA, NFL, MLS. Raw-points normalization.
Global rating composition deferred for re-evaluation.

## A. Scoring normalization pipeline (Python service)

```
# Inputs: per league, per scoring period, raw points per team
# Output: per user, per league-season normalized score (pre-global-composite)

def period_z_scores(points_by_team):
    mu = mean(points); sigma = std(points)  # population or sample: pick sample, document
    if sigma == 0: return {team: 0.0}
    return {team: (pts - mu) / sigma}

def league_season_score(periods):           # periods: list of (z_by_team, weight)
    # weight = period length in days, so NBA weeks vs NFL weeks aggregate fairly
    for team: score = weighted_mean(z[team] for each period, weights)
    return score_by_team

def regularize(score, n_members, n_periods, k=40):
    # empirical-Bayes shrinkage toward 0; k = prior strength, tunable
    n_eff = n_members * n_periods
    return score * n_eff / (n_eff + k)

def percentile_display(z):
    return normal_cdf(z) * 100              # "92nd percentile" for UI only

# Nightly job:
for league in active_leagues:
    for period in completed_periods_since_last_run:
        store period_z_scores(raw_points(league, period))
    recompute league_season_score + regularize -> user_league_scores
# Global composite: DEFERRED (Andrew to re-evaluate breadth vs average quality)
```

Notes:
- Continuous leagues: carry score across real seasons with decay:
  `rating_new = decay * rating_old + (1-decay) * season_score`, decay ~0.5.
- Running-period leagues: freeze score at period end into history.

## B. Draft state machine

```
states: SCHEDULED -> LIVE -> PAUSED -> COMPLETE
on start: order = snake(teams) or auction budgets; clock = pick_seconds
on pick(team, player):
    validate: state==LIVE, team is on clock, player available, roster slot legal
    record pick; advance clock; broadcast via websocket
on clock expiry: auto-pick best available by ADP/projection (configurable)
keepers (continuous leagues): declared before draft, consume pick round = cost
auction variant: nomination rotation, bid increments, budget validation
```

## C. Trade validation

```
def propose_trade(assets_a, assets_b):  # players, future picks, FAAB
    validate ownership of every asset; roster legality post-trade for both teams
    check trade deadline (league setting; continuous leagues may allow offseason)
    status = PENDING -> ACCEPTED -> (veto window if enabled) -> EXECUTED
on execute: move assets atomically in one DB transaction; write audit log
future picks: asset rows (league, season, round, original_team, current_owner)
```

## D. Continuous-league season rollover

```
on real_season_end(league):
    archive standings + normalized scores
    apply keeper rules (max keepers, cost escalation)
    generate next season: rosters carry, draft order = reverse standings
    future-pick assets roll forward; rookie/free-agent draft scheduled
running-period league on period_end:
    settle standings, freeze scores, mark ARCHIVED, offer successor league clone
```

## E. Data adapter interface (per sport: NBA, NFL, MLS)

```
class SportAdapter:
    list_players() -> [Player(external_id, name, team, positions)]
    schedule(season) -> [Game(id, start, home, away)]
    player_stats(period) -> [StatLine(player_id, raw_stats dict)]
    scoring_rules(settings) -> points(stat_line)   # league-configurable weights
# Implementations: nba_adapter, nfl_adapter, mls_adapter
# Raw payloads stored verbatim (JSONB) before normalization, for replay.
# Ingestion job: poll on game days, nightly reconcile, idempotent upserts.
```

## F. Service layout (Mac + Tailscale)

```
docker compose services:
  web        Next.js (UI + draft room websockets client)
  api        TypeScript API + websocket server (draft clock, live scores)
  scoring    Python worker (normalization, rating jobs, adapter ingestion)
  postgres   domain data + raw payloads
  redis      draft state, pub/sub, job queue
exposure: tailscale serve -> https://<mac>.<tailnet>.ts.net (tailnet only)
backups: nightly pg_dump off-Mac
```
