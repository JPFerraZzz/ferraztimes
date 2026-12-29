# Ferraz Times

A personal daily newspaper, "The New York Ferraz". A home server builds the edition at 9:30 and an iPhone app shows it at 10:00. The newspaper and the app are in European Portuguese.

```
iPhone (xtool app) ──Tailscale──> ferraz-times (Python) ──> Claude (selection and translation)
        │                              │
        └── sends calendar and tasks   ├── RSS feeds (Portugal, tech, AI, cybersecurity)
                                       ├── containers, RAM, disk
                                       ├── Seerr (popular films you can already download)
                                       ├── GitHub (pushes) and profile.json (interests, courses, projects)
                                       └── Open-Meteo (weather)
```

Claude picks three stories per section and translates and summarises the English ones. Portuguese stories keep the newspaper's own title and lead (no AI rewriting, so nothing is made up or slanted). Sport, opinion pieces, radio bulletins and Público Brasil are left out. If Claude fails, the original texts are published and the paper still comes out.

Claude runs inside the container with `claude -p` and no tools, because feed text comes from outside.

Task list: `data/lista.md`, under `## Hoje`, one task per line (`- text`). `- [x]` hides a finished task and `- 2026-12-28: text` only shows from that day on. You can tick today's tasks and write tomorrow's on the app's first page. If nothing is written by 21:00 (and again at 23:00), the server sends an ntfy reminder (`NTFY_URL` and `REMIND_AT` in `.env`).

## 1. Server

Deploy to `~/docker/ferraz-times` on your server. In `.env`, fill in `FERRAZ_TOKEN` (`openssl rand -hex 24`), `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`, valid for 1 year), `TAILSCALE_IP` (`tailscale ip -4`) and `SEERR_*`. Port 8787 is only published on the Tailscale IP.

```
# from the project root
tar czf - --exclude=__pycache__ server .env.example docker-compose.yml \
  | ssh user@server 'cd ~/docker/ferraz-times && tar xzf - && docker compose up -d --build ferraz-times'
```

Build an edition right away (use the token from `.env`):

```
curl -X POST -H "Authorization: Bearer TOKEN" "http://server:8787/build?force=1"
docker compose logs -f ferraz-times
```

`localhost` does not answer, because the port is bound to the Tailscale IP only.

Profile: copy `data/profile.example.json` to `data/profile.json` on the server and set your interests and weights, projects and courses. To change the news sources, create `data/feeds.json` (same format as `DEFAULT_FEEDS` in `collectors.py`).

## 2. App

```
cd app
xtool dev
```

In the app, open the gear icon and enter `http://server:8787` (or the server's Tailscale 100.x IP) and the token. Allow Calendar access when asked. The calendar is sent every time you open the app.

With a free Apple ID the app expires every 7 days. It tries to fetch the paper around 9:55, but iOS decides whether to wake it; otherwise it fetches when you open it.

## Tests

```
cd server && python3 -m unittest discover -s tests
```
