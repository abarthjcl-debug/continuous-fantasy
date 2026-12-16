# Continuous Fantasy

Fantasy leagues that don't have to end: join leagues across as many sports as
you select (v1: **NBA, NFL, MLS**), each league either **continuous**
(dynasty-style, rolls forever) or **running-period** (settles after a defined
window). Draft, picks, waivers, and trades work like standard fantasy inside
each league. The layer above leagues normalizes raw points into z-scores
within each league, then regularizes across leagues so a small or weak league
can't inflate a global rating. Global-rating composition (breadth vs. average
quality) is deliberately deferred for re-evaluation.

Status: scaffold. Outline and pseudocode in `docs/`; scoring core implemented
and tested; web/API and sport adapters are the next milestones.

## Layout

- `docs/` — confirmed outline + stack architecture, pseudocode
- `services/scoring/` — Python scoring/ingestion service. The normalization
  math (period z-scores → weighted season score → empirical-Bayes shrinkage)
  is framework-free and unit-tested.
- `db/schema.sql` — initial Postgres domain schema draft
- `apps/web/`, `apps/api/` — Next.js web + TypeScript API (next milestone)
- `infra/` — Mac + Tailscale hosting notes
- `docker-compose.yml` — Postgres + Redis for local development

## Run the scoring tests

```sh
cd services/scoring
python3 -m unittest discover -s tests -v
```

No third-party dependencies yet (standard library only).

## Local infrastructure

```sh
cp .env.example .env   # set a real POSTGRES_PASSWORD
docker compose up -d   # postgres on 5432, redis on 6379, localhost only
```

Exposure on Andrew's Mac is tailnet-only via Tailscale — see
`infra/README.md`. Nothing here binds publicly by default.

## Build order

1. ~~Confirm outline~~ (Dec 16, 2026: NBA/NFL/MLS, Python OK, raw points)
2. Repo scaffold ← this commit
3. Domain schema + migrations; scoring package tests ← schema draft + scoring core done
4. One sport end-to-end (NBA first — in season): adapter → league → draft → scoring → standings
5. Trades, waivers, continuous-league rollover
6. Global rating + cross-league dashboard
7. NFL + MLS adapters; running-period leagues
