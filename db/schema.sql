-- Continuous Fantasy — initial domain schema draft (Postgres).
-- Draft for review; becomes migrations once the API stack is scaffolded.

CREATE TYPE sport AS ENUM ('nba', 'nfl', 'mls');
CREATE TYPE league_mode AS ENUM ('continuous', 'running_period');
CREATE TYPE league_status AS ENUM ('forming', 'drafting', 'active', 'settled', 'archived');
CREATE TYPE trade_status AS ENUM ('pending', 'accepted', 'vetoed', 'executed', 'rejected');

CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    global_rating DOUBLE PRECISION,  -- composite formula deferred; see docs
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE leagues (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sport            sport NOT NULL,
    mode             league_mode NOT NULL,
    status           league_status NOT NULL DEFAULT 'forming',
    name             TEXT NOT NULL,
    commissioner_id  BIGINT NOT NULL REFERENCES users (id),
    -- running-period bounds; NULL for continuous leagues
    period_start     DATE,
    period_end       DATE,
    scoring_settings JSONB NOT NULL DEFAULT '{}',
    roster_rules     JSONB NOT NULL DEFAULT '{}',
    draft_type       TEXT NOT NULL DEFAULT 'snake',  -- snake | auction
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (mode = 'continuous' OR (period_start IS NOT NULL AND period_end IS NOT NULL))
);

CREATE TABLE teams (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    league_id  BIGINT NOT NULL REFERENCES leagues (id),
    user_id    BIGINT NOT NULL REFERENCES users (id),
    name       TEXT NOT NULL,
    UNIQUE (league_id, user_id)
);

CREATE TABLE players (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sport       sport NOT NULL,
    external_id TEXT NOT NULL,  -- per data source; mapping lives in the adapter
    name        TEXT NOT NULL,
    team        TEXT,
    positions   TEXT[] NOT NULL DEFAULT '{}',
    UNIQUE (sport, external_id)
);

CREATE TABLE roster_spots (
    team_id   BIGINT NOT NULL REFERENCES teams (id),
    player_id BIGINT NOT NULL REFERENCES players (id),
    slot      TEXT NOT NULL,  -- starter slot / bench / IR, sport-specific
    PRIMARY KEY (team_id, player_id)
);

-- Future draft picks are tradeable assets, so they are rows, not counters.
CREATE TABLE draft_picks (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    league_id      BIGINT NOT NULL REFERENCES leagues (id),
    season         TEXT NOT NULL,
    round          INT NOT NULL,
    original_team  BIGINT NOT NULL REFERENCES teams (id),
    current_owner  BIGINT NOT NULL REFERENCES teams (id),
    player_id      BIGINT REFERENCES players (id)  -- set once the pick is made
);

CREATE TABLE trades (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    league_id    BIGINT NOT NULL REFERENCES leagues (id),
    status       trade_status NOT NULL DEFAULT 'pending',
    assets       JSONB NOT NULL,  -- [{team_id, gives: [player_id|pick_id|faab]}]
    proposed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    executed_at  TIMESTAMPTZ
);

CREATE TABLE scoring_periods (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    league_id  BIGINT NOT NULL REFERENCES leagues (id),
    label      TEXT NOT NULL,  -- e.g. '2026-W12'
    starts_on  DATE NOT NULL,
    ends_on    DATE NOT NULL,
    UNIQUE (league_id, label)
);

-- Raw points are the normalization input (confirmed Dec 16, 2026).
CREATE TABLE period_scores (
    period_id  BIGINT NOT NULL REFERENCES scoring_periods (id),
    team_id    BIGINT NOT NULL REFERENCES teams (id),
    raw_points DOUBLE PRECISION NOT NULL,
    z_score    DOUBLE PRECISION,  -- filled by the scoring service
    PRIMARY KEY (period_id, team_id)
);

CREATE TABLE user_league_scores (
    user_id          BIGINT NOT NULL REFERENCES users (id),
    league_id        BIGINT NOT NULL REFERENCES leagues (id),
    season           TEXT NOT NULL,
    season_score     DOUBLE PRECISION NOT NULL,  -- weighted mean of period z
    regularized_score DOUBLE PRECISION NOT NULL, -- after shrinkage
    n_members        INT NOT NULL,
    n_periods        INT NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, league_id, season)
);

-- Raw adapter payloads, stored verbatim for replay/debugging.
CREATE TABLE raw_payloads (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sport      sport NOT NULL,
    source     TEXT NOT NULL,
    payload    JSONB NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Normalized per-player stat lines from adapters (raw_stats keeps source keys
-- mapped to internal vocabulary; raw_payloads keeps the verbatim source).
CREATE TABLE stat_lines (
    sport              sport NOT NULL,
    player_external_id TEXT NOT NULL,
    period_id          TEXT NOT NULL,  -- adapter period, e.g. '2026-12-15:2026-12-21'
    raw_stats          JSONB NOT NULL,
    fetched_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (sport, player_external_id, period_id)
);

-- API state persistence (leagues/teams/drafts JSON) until full relational
-- mapping lands; survives API container restarts.
CREATE TABLE app_state (
    key        TEXT PRIMARY KEY,
    value      JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
