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
| What can the panel manage? | `club/panel.py`, the `RESOURCES` table |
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

## Common changes

**A new managed type:** model, migration, form in `forms/panel.py`, one entry
in `RESOURCES`. List, create, edit, delete, menu and permissions follow.

**A new text:** write English in `{% translate %}` or `_()`, add it to the four
files in `locale/`, run `make translations`. A test fails if one is missing.
