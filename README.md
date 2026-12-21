# AVG Volley — local development

Run the project with its isolated interpreter:

```powershell
.\.venv\Scripts\python.exe manage.py compile_locales
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8012 --noreload
```

Two independently tested local hostnames use the same codebase and database:

- Public fan site: `http://public.localhost:8012/`
- Private manager panel: `http://panel.localhost:8012/dashboard/login/`

`*.localhost` resolves to the local machine in current browsers; no Windows
hosts-file or external DNS change is needed. The server-side host middleware
returns 404 for `/dashboard/` and `/admin/` on the public hostname, and for
fan-site pages on the panel hostname. Manager session cookies are host-only;
no parent cookie domain is configured.

## Future production hand-off (do not apply locally)

Point `avgvolley.ch` at the public deployment and `panel.avgvolley.ch` at the
panel deployment. Set `AVG_PUBLIC_HOSTS=avgvolley.ch` and
`AVG_PANEL_HOSTS=panel.avgvolley.ch`, restrict `DJANGO_ALLOWED_HOSTS`, set
HTTPS-only secure session/CSRF cookies, add both HTTPS origins to
`DJANGO_CSRF_TRUSTED_ORIGINS`, and provision separate TLS certificates before
enabling `DJANGO_SECURE_SSL_REDIRECT=True`. Do not set a shared cookie domain.
