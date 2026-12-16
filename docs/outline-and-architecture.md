# Continuous Fantasy — Project Outline & Stack Architecture
Draft for Andrew's confirmation — Dec 16, 2026. No repo created yet.

## 1. Concept

A fantasy platform where a player's season never has to end. Users join leagues
across as many sports as they select (NFL, NBA, MLB, NHL, soccer, F1, golf, ...).
Each league is either:

- **Continuous** — dynasty-style, rolls forever: rosters, keepers, draft picks and
  trades persist across real-world seasons.
- **Running-period** — a defined window (one real season, a calendar year, a custom
  date range) after which the league settles, archives, and can spawn a successor.

Within any league, mechanics are standard fantasy: draft (snake/auction), roster
management, waivers/FAAB, trades (players + future picks), head-to-head or
points standings, playoffs where applicable.

The differentiator is the layer above leagues: a **cross-sport meta-standing**.
Because raw points are incomparable across sports, every manager's performance in
each league is converted to a normalized score (normal-distribution based), then
regularized across leagues so that a small or weak league can't inflate a global
ranking. Your global rating is a composite across every league you play in.

## 2. Core domain model

- **User** — account, global rating, league memberships.
- **Sport** — NFL, NBA, MLB, NHL, EPL, F1, PGA, ... each with a data adapter.
- **League** — sport, mode (continuous | running-period), period bounds, scoring
  settings, roster rules, draft type, member count, commissioner.
- **Team / Roster** — per league; players, bench/IR, future draft picks as assets.
- **Player** — real athlete, sport-scoped, external ID mapping per data source.
- **Draft** — order, picks, clock, keeper declarations (continuous leagues).
- **Trade** — multi-asset (players, picks, FAAB), approval/veto rules, deadline.
- **Matchup / ScoringPeriod** — week or custom window; raw points per team.
- **Standing** — per league; wins/points plus normalized score.
- **GlobalRating** — per user; composite of regularized league scores.

## 3. Scoring normalization (the interesting part)

Goal: "How well is this manager doing?" comparable across sports, league sizes,
and league strengths.

Step 1 — within-league standardization. For each league and scoring period,
convert each team's raw points to a z-score against that league's distribution
that period: z = (points - league mean) / league std. Optionally map z to a
percentile via the normal CDF for display ("92nd percentile performance").

Step 2 — season aggregation. Average period z-scores (weighted by period length
for sports with uneven schedules) into a league-season score. Using period-level
z rather than season totals keeps a single blowout week from dominating and
handles sports with different season lengths.

Step 3 — regularization across leagues (shrinkage). A z-score from an 8-team
casual league is weaker evidence than one from a 14-team expert league. Shrink
each league score toward 0 by a factor depending on league size and competitive
depth: score_adj = score * n / (n + k), where n is effective sample size
(members × periods) and k is a tunable prior strength. This is empirical-Bayes
shrinkage: small samples regress to average.

Step 4 — global composite. Weighted mean of adjusted league scores, weights by
league size and (later) opponent strength, so beating strong managers counts
more. Continuous leagues carry a decaying rating across seasons (like Elo with
seasonal regression to the mean); running-period leagues contribute for their
window then freeze into history.

Open design questions for Andrew:
- Head-to-head results vs raw points as the z-score input? (Points is cleaner
  statistically; H2H is what players feel.)
- Should global rating reward breadth (more leagues) or only average quality?
- Opponent-strength adjustment in v1 or later?

## 4. Stack architecture (runs on Andrew's Mac via Tailscale)

Design constraint: self-hosted on his Mac for now, reachable over his tailnet.
No cloud dependency, no public exposure. Everything in Docker Compose so it can
move to a VPS later unchanged.

- **Monorepo** (single GitHub repo): `apps/web`, `apps/api`, `packages/scoring`,
  `packages/data-adapters`, `infra/`.
- **Web**: Next.js (React + TypeScript) — draft room needs real-time UI; SSR for
  standings pages. Tailwind for styling speed.
- **API**: Node/TypeScript (Fastify or Next.js route handlers to start) with
  WebSockets (Socket.IO or native ws) for draft clock, live scoring, trade alerts.
  One language across web/api/scoring keeps a solo project manageable.
- **Scoring engine**: TypeScript package, pure functions (z-scores, shrinkage,
  composite) with unit tests — this is the IP, keep it framework-free. (Python
  alternative if Andrew prefers pandas; TS recommended for one-language simplicity.)
- **Database**: PostgreSQL in Docker. Relational fits leagues/rosters/trades;
  JSONB for sport-specific scoring settings and player stats payloads.
- **Cache/queue**: Redis in Docker — draft state, live-score pub/sub, job queue
  (BullMQ) for stats ingestion and nightly rating recomputation.
- **Sports data**: adapter interface per sport; start with one free source for
  one sport (e.g. nflverse / ESPN unofficial / balldontlie for NBA) and prove the
  pipeline before adding sports. Adapter normalizes players, schedules, stats
  into internal schema; raw payloads stored for replay/debugging.
- **Auth**: email magic-link or OAuth (GitHub/Google) via Auth.js; Tailscale
  already gates network access, app auth still needed for multi-user leagues.
- **Hosting on Mac**: Docker Compose (web, api, postgres, redis, worker).
  Expose only via Tailscale: `tailscale serve` for HTTPS on the tailnet, or bind
  to the Mac's Tailscale IP. Friends join the tailnet (or use Tailscale Funnel
  later if public access is wanted — decision deferred).
- **Backups**: nightly `pg_dump` to a folder synced off-Mac (iCloud/GitHub
  private repo for schema + seed, not data).

## 5. Build order (not all today)

1. **Confirm this outline** ← we are here
2. Repo scaffold: monorepo, Docker Compose, CI (lint/test), README.
3. Domain schema + migrations; scoring package with tests (normalization math
   first — it's the differentiator and testable without any UI).
4. One sport end-to-end: data adapter → league creation → draft → scoring →
   standings. (Pick first sport: NFL is seasonal, NBA is live now.)
5. Trades, waivers, continuous-league rollover (keepers, future picks).
6. Global rating + cross-league dashboard.
7. Second sport adapter; running-period leagues; polish.

## 6. Pseudocode

Next step after confirmation: pseudocode for (a) scoring normalization pipeline,
(b) draft state machine, (c) trade validation, (d) continuous-league season
rollover, (e) data-adapter interface.

## Decisions needed from Andrew
1. First sport to build end-to-end?
2. TypeScript everywhere vs Python scoring service?
3. H2H or points as normalization input? Breadth rewarded or not?
4. Repo name + private/public? (Recommend private: `continuous-fantasy`.)
5. Who else gets tailnet access for testing?

## Decisions confirmed by Andrew (Dec 16, 2026)
1. Sports v1: NBA, NFL, MLS.
2. Stack flexible; Python acceptable (scoring/data services may be Python).
3. Normalization input: raw points. Global rating composition: re-evaluate later.
4. Repo name: continuous-fantasy (private).

## Repo creation note
Muse's GitHub App installation cannot create repositories (403 on POST /user/repos,
Dec 16, 2026) — the app only reaches repositories selected during installation.
Andrew creates the empty private repo `continuous-fantasy` on github.com, adds it
to the Muse app installation, then Muse scaffolds and pushes.
