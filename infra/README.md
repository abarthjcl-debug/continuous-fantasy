# Hosting: Andrew's Mac + Tailscale

Design constraint (confirmed Dec 16, 2026): self-hosted on the Mac for now,
reachable only over the tailnet. No public exposure.

## Shape

- Docker Compose runs Postgres + Redis now; web/API/scoring-worker join later.
- All published ports bind `127.0.0.1` only.
- `tailscale serve` fronts the web app with HTTPS on the tailnet:
  `https://<mac-name>.<tailnet>.ts.net` — reachable by tailnet members only.
- Friends who test need tailnet access (invite them as users, or share the
  Mac node). Tailscale Funnel (public) is a later, explicit decision.

## Bring-up on the Mac

```sh
git clone <repo> && cd continuous-fantasy
cp .env.example .env        # set POSTGRES_PASSWORD
docker compose up -d
# once the web app exists:
tailscale serve --bg http://127.0.0.1:3000
tailscale serve status
```

## Backups

Nightly `pg_dump` to a folder synced off-Mac (iCloud). Schema + seed live in
git; user data does not.
