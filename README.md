<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img src="assets/banner.svg" alt="snip. Long links, snipped." width="100%">
  </picture>
</p>

Snip is a small, open source URL shortener written in Python. You can read the whole thing in an afternoon and run it with one command.

## Features

- Short links with a random code, or a custom name you pick yourself
- Sign-in with Clerk, so every link belongs to an account
- Click counts and an analytics page for each account
- QR codes for any link or address, as PNG or SVG
- A small JSON API for creating and listing links
- Light and dark themes
- A per-account limit on new links per hour
- A `/health` route that checks Flask and the database

## Quick start with Docker

Copy the example environment file and fill it in:

```sh
cp .env.example .env
```

Then build and start it:

```sh
docker compose up --build
```

Open http://127.0.0.1:8000. Set `CLERK_AUTHORIZED_PARTIES` to `http://127.0.0.1:8000` so Clerk accepts the session.

## Quick start with Python

You need Python 3.12 or newer.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
flask --app app run
```

Open http://127.0.0.1:5000.

## Environment variables

Set these in `.env`. The names are listed here, and the values are yours to supply.

| Name | What it is for |
|------|----------------|
| `DATABASE_URL` | Postgres connection string |
| `CLERK_SECRET_KEY` | Clerk secret key, from the Clerk dashboard |
| `CLERK_PUBLISHABLE_KEY` | Clerk publishable key, from the Clerk dashboard |
| `CLERK_AUTHORIZED_PARTIES` | The origin Snip is served from |
| `NEW_LINK_LIMIT` | New links allowed per account per hour (default `30`) |
| `SNIP_DISPLAY_HOST` | Optional. The host shown in front of short links on the pages (default `snip.example`) |
| `SNIP_GITHUB_URL`, `SNIP_DOCS_URL`, `SNIP_LICENCE_URL`, `SNIP_ISSUES_URL` | Optional. Footer links on the public pages |

## API

| Method and path | What it does |
|-----------------|--------------|
| `GET /health` | `200` with `{"ok": true}` when Flask and the database answer, otherwise `503` |
| `POST /api/links` | Create a link. Body: `{"url": "https://example.com", "code": "docs"}`. `code` is optional. `201` for a new link, `200` when the account already has that exact URL. |
| `GET /api/links` | The account's links, newest first |
| `GET /<code>/stats` | Destination, creation time and click count for the owner. Anyone else gets `404`. |
| `GET /<code>` | Add one click, then `302` to the destination |

A JSON route without a Clerk session returns `401` and `{"error": "Sign in to do that."}`. Stats and the redirect keep their `404` and `302` answers.

## Running the tests

```sh
pytest
ruff check .
```

## License

MIT. See the `LICENSE` file.
