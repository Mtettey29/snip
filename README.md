<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img src="assets/banner.svg" alt="snip. Long links, snipped." width="100%">
  </picture>
</p>

Snip is a small, open source URL shortener written in Python, built with Flask, Clerk and Postgres.

## Features

- Short links with a random code, or a custom name you pick yourself
- Clerk for authentication and account management
- Click counts and an analytics page for each account
- QR codes for any short link, or for any http or https address you enter, as PNG or SVG
- A small JSON API for creating and listing links
- Light and dark themes
- A per-account limit on new links per hour
- A `/health` route that checks the database connection

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="assets/screenshots/home.png" alt="The Snip home page with the shorten form, totals and recent links"><br><sub>Home: shorten a link, then see totals and recent links.</sub></td>
    <td width="50%"><img src="assets/screenshots/links.png" alt="The links list with links and QR codes"><br><sub>Links: every short link and QR code in one searchable list.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/analytics.png" alt="The analytics page with the weekly chart and a tooltip"><br><sub>Analytics: clicks for the week, with a tooltip on each day.</sub></td>
    <td width="50%"><img src="assets/screenshots/qr-details.png" alt="The QR code details page with PNG and SVG downloads"><br><sub>QR details: preview the code and download it as PNG or SVG.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/link-details-dark.png" alt="Link details in the dark theme"><br><sub>Dark theme: link details with its chart and QR code.</sub></td>
    <td width="50%" align="center"><img src="assets/screenshots/home-mobile.png" alt="The home page on a phone" width="170"> <img src="assets/screenshots/analytics-mobile-dark.png" alt="The analytics page on a phone in the dark theme" width="170"><br><sub>On a phone: home, and analytics in the dark theme.</sub></td>
  </tr>
</table>

## Quick start with Docker

Copy the example environment file and fill it in:

```sh
cp .env.example .env
```

Then build and start it:

```sh
docker compose up --build
```

Open http://127.0.0.1:8000. `.env.example` sets `CLERK_AUTHORIZED_PARTIES` to `http://127.0.0.1:5000`, so change it to `http://127.0.0.1:8000` to match the Docker port.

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
| `GET /health` | `200` with `{"ok": true}` when the database answers, otherwise `503` with `{"ok": false}` |
| `POST /api/links` | Create a link. Body: `{"url": "https://example.com", "code": "docs"}`. `code` is optional. `201` for a new link, `200` when the account already has that exact URL. `400` for a bad URL or an invalid or taken custom name, and `429` when the account has used its hourly limit. |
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

© 2026 Wɔte Digital. Released under the MIT License. See the `LICENSE` file.
