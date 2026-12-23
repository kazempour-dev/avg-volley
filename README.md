# AVG Volley

[![CI](https://github.com/kazempour-dev/avg-volley/actions/workflows/ci.yml/badge.svg)](https://github.com/kazempour-dev/avg-volley/actions/workflows/ci.yml)
![Django 5.2](https://img.shields.io/badge/Django-5.2-0C4B33)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1)
![Languages](https://img.shields.io/badge/languages-FR%20·%20EN%20·%20DE%20·%20FA-F0B400)

The website and admin panel of **Afghan Volleyball Genève**, a volleyball club
playing in the men's second league of Swiss Volley Région Genève.

**Live:** <https://avgvolley.ch> · Built by [Hossein Kazempour](https://kazempour.dev) ·
[راهنمای فارسی](README_FA.md)

![The site on a computer and, in Persian, on a phone](docs/screenshots/hero.webp)

## What it does

- **Results that update themselves.** Every half hour the site reads fixtures,
  set-by-set scores and the league table from the official Swiss Volley API.
  If the API is down, it falls back to the public calendar. A result typed in
  by a person is never overwritten.
- **Four languages, including right-to-left.** French, English, German and
  Persian. Scores are laid out so that right-to-left text can never turn a
  3–1 into a 1–3.
- **A panel for volunteers.** Plain words, a guide on every page and a live
  set tally while you type a score. A result stays private until you publish it.
- **Safe accounts.** Password plus a one-time code (TOTP), recovery codes,
  personal one-time access links and roles limited to what each volunteer needs.
- **For fans.** Match calendars (`.ics`), story-sized posters to share, an
  online membership form and a gallery.
- **Privacy built in.** Uploaded photos are re-encoded to WebP, which strips
  GPS data. Player names and photos stay hidden until the person agrees.

## Screenshots

| Results and set scores | On a phone: Persian, league table, score entry |
|---|---|
| ![Latest results with points for every set](docs/screenshots/results.webp) | ![Three phones: Persian home page, league table, live set tally](docs/screenshots/phones.webp) |

| Panel overview | Matches in the panel |
|---|---|
| ![Panel overview with to-dos and the Swiss Volley sync state](docs/screenshots/panel-overview.webp) | ![Match list with filters and results that arrived automatically](docs/screenshots/panel-matches.webp) |

Panel screenshots show a demo account with sample data.

## How it is built

| Layer | Choice |
|---|---|
| Application | Python, Django 5.2: services for writes, selectors for reads, thin views |
| Data | PostgreSQL in production, SQLite for local work |
| League data | Swiss Volley REST API, public iCal calendar as fallback, systemd timer |
| Security | django-otp (TOTP), strict Content-Security-Policy, rate limits in nginx |
| Server | Ubuntu, nginx, Gunicorn, Let's Encrypt |
| Quality | 129 unit tests, Playwright end-to-end runs, Ruff, GitHub Actions |

A few decisions worth knowing about:

- **Results have history.** Entering a score creates an immutable revision, and
  visitors see only the published one. A save from an outdated browser tab is
  rejected.
- **The page works without JavaScript.** Scripts only add motion and
  conveniences, and motion is skipped for visitors who prefer reduced motion.
  Only scripts from `static/` may run.
- **Releases cannot break the site.** Each release is tested on the server
  against a copy of the real database. If the site does not answer after the
  switch, the previous release comes back automatically.

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

```sh
make setup      # virtual environment, packages, database
make demo       # optional: fictional sample data and panel roles
venv/bin/python manage.py create_local_manager --username me --role "Club manager"
make run
```

- Site: <http://public.localhost:8012/>
- Panel: <http://panel.localhost:8012/>

| Command | Purpose |
|---|---|
| `make -j6 test` | Unit and regression tests |
| `make e2e` | Real browser, temporary database |
| `make lint` | Ruff and missing migrations |

Windows without `make`: create a virtual environment, install
`requirements-dev.txt`, then use the commands listed in the `Makefile`.

Configuration is described in [.env.example](.env.example). Server files and
recovery steps are in [deployment/](deployment/ROLLBACK_FA.md).

## License

The code is released under the [MIT License](LICENSE).

The license does not cover the club's own material: the name and logo of
Afghan Volleyball Genève, the texts and documents in `data/`, and its photos.
They belong to the club. The fonts in `static/club/fonts/` keep their own
licenses (SIL Open Font License). Photos of people are deliberately kept out of
this repository; the import skips them when they are missing.
