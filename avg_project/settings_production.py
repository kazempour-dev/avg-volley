"""Production-only switch: deploy with DJANGO_SETTINGS_MODULE=avg_project.settings_production."""
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403

# Fail closed instead of silently starting with a development secret, SQLite,
# or the local hostnames when a production service is misconfigured.
if not os.environ.get("DJANGO_SECRET_KEY") or SECRET_KEY == "unsafe-development-key-change-me":
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be configured for production.")
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires AVG_DATABASE_URL pointing to PostgreSQL.")
for required in ("DJANGO_ALLOWED_HOSTS", "AVG_PUBLIC_HOSTS", "AVG_PANEL_HOSTS", "DJANGO_CSRF_TRUSTED_ORIGINS"):
    if not os.environ.get(required):
        raise ImproperlyConfigured(f"{required} must be configured for production.")

STATIC_ROOT = Path(os.environ.get("AVG_STATIC_ROOT", BASE_DIR / "staticfiles"))
# Hashed file names: browsers may cache assets forever and still see updates.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"},
}
# Without a mail server, contact requests stay in the panel inbox; the console
# backend would write visitors' messages into the service log.
if not EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

DEBUG = False
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31_536_000
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
