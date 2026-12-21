# Architecture

One Django project serves two hosts from one database: the public site
(`avgvolley.ch`) and the management panel (`panel.avgvolley.ch`).
`club/middleware.py` keeps them apart and enforces two-factor sign-in.

## Where things live

| Question | Place |
|---|---|
| What is stored? | `club/models.py` |
| How is data changed? | `club/services/` (locks, validates, writes the audit log) |
| How is public data read? | `club/selectors.py` (published content only) |
| What does a URL show? | `club/urls.py` → `club/views/` |
| Who may do what? | `club/permissions.py` |
| What can the panel manage? | `club/panel.py`: `RESOURCES`, grouped by `SECTIONS` |
| How are uploads checked? | `club/forms/uploads.py` |
| How does it look and move? | `templates/club/`, `static/club/css/`, `static/club/js/` |

Dependencies point one way: views → forms/services/selectors → models.

## Rules worth knowing

- **Scores.** Entering a result creates an immutable `MatchRevision`. Visitors
  see it only after it becomes `Match.published_revision`. `Match.version`
  rejects saves from a stale browser tab.
- **Scores in Persian.** Never print `3–0` inline: right-to-left text reverses
  it. Use `_scoreboard.html`, which puts each number beside its team. Wrap time
  ranges in `<bdi dir="ltr">`.
- **Absolute URLs.** Use `club/origins.py`. Django's own port detection returns
  gunicorn's internal port behind nginx.
- **Uploads.** Images are re-encoded to WebP, which also removes GPS data.
  Files of unknown type are only ever downloaded.
- **Motion.** The HTML is complete without JavaScript. Effects are skipped for
  visitors who prefer reduced motion.
- **CSP.** Only scripts from `static/` run; inline `<script>` and `onclick` do not.

## League data

`club/services/league.py` feeds two commands, both safe to repeat:

- `import_avg_content` loads `data/avg-content.json`. Texts already on the site
  are kept unless you add `--replace-texts`. Phone number, coach, history and
  referees stay in the file: the club has not confirmed them for publication.
- `sync_svrg` runs every half hour (`avg-sync.timer`) and behind the panel's
  "Update now" button. With `AVG_SWISS_VOLLEY_KEY` it reads the official API
  (`services/swiss_volley.py`): matches, dates, halls, results and the table.
  Without a key, or while the API fails, it reads the public calendar, which has
  only dates and halls. `LeagueSync` keeps the outcome for the panel.
- Official results replace official results, never one entered by a person.
- The API's own documentation was offline when this was written. The format was
  taken from two open-source clients (`touilleio/volley-manager-public-api`,
  `sensslen/Senss.VolleyballScoresheet`) and is not yet proven with our key.
- The key is set on the server with `avg-league-key`.

## Documents, photos and consent

- `data/documents/<slug>.<language>.md` and `data/media/` are the starting
  point; after the import the panel is where they are edited.
- A document with a `[placeholder]` left in any language cannot be published.
  The membership form opens when statutes, house rules and privacy policy are
  public, because applicants declare that they have read them.
- Photos of people, the coach and every player are hidden until someone records
  in the panel that they agreed.
- `import_avg_content --show-drafts` ignores both rules for `make preview` and
  is refused when `DEBUG=False`.
- Facebook reels are linked, not embedded: an embed sets third-party cookies,
  which the privacy policy rules out.

## Retention

The privacy policy promises two limits. `purge_messages` (run by
`avg-sync.timer`) deletes answered contact requests after 12 months, and
`deployment/journald-retention.conf` keeps server logs for 30 days.

## Panel accounts

Administrators (superusers) create accounts under Club > Accounts. The person
receives a one-time link, chooses a password and connects an authenticator app.
If nobody can sign in any more, run on the server:
`avg-manage panel_access NAME` (new account: add `--role Administrator`).

`club/guide.py` holds the guide once; it feeds the guide page, the cards of the
overview and the "How does it work?" box of each page.

## Email

`docs/club/07-email-setup-guide.md` explains mailbox and DNS. This project
prefixes its variables: `AVG_EMAIL_HOST`, `AVG_EMAIL_PORT`, `AVG_EMAIL_USER`,
`AVG_EMAIL_PASSWORD`, `AVG_EMAIL_FROM` and `AVG_CONTACT_RECIPIENTS`. On the
server they belong in `/etc/avg/production.env`.

## Common changes

**A new managed type:** model, migration, form in `forms/panel.py`, one entry
in `RESOURCES`. List, create, edit, delete, menu and permissions follow.

**A new text:** write English in `{% translate %}` or `_()`, add it to the four
files in `locale/`, run `make translations`. A test fails if one is missing.
