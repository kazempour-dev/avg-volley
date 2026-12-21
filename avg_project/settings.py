"""Development defaults. Production uses avg_project.settings_production."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Values already present in the environment win over the .env file.
load_dotenv(BASE_DIR / ".env")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "unsafe-development-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"


def env_list(name, default):
    return [value.strip() for value in os.environ.get(name, default).split(",") if value.strip()]


PUBLIC_HOSTS = env_list("AVG_PUBLIC_HOSTS", "public.localhost,avgvolley.ch")
PANEL_HOSTS = env_list("AVG_PANEL_HOSTS", "panel.localhost,panel.avgvolley.ch")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver") + PUBLIC_HOSTS + PANEL_HOSTS
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "club",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "club.middleware.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "club.middleware.HostSurfaceMiddleware",
    "club.middleware.FrenchDefaultLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "club.middleware.PanelMfaMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "avg_project.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "club.context_processors.club",
                "club.context_processors.documents",
                "club.context_processors.seo",
            ]
        },
    }
]
WSGI_APPLICATION = "avg_project.wsgi.application"
# E2E runs set both variables, isolating their database and uploads from the
# development data a manager sees in the editor.
database_url = os.environ.get("AVG_DATABASE_URL", "")
if database_url.startswith(("postgresql://", "postgres://")):
    from urllib.parse import unquote, urlparse

    parsed = urlparse(database_url)
    postgres_config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": parsed.username or "",
        "HOST": parsed.hostname or "",
        "PORT": parsed.port or "5432",
    }
    # The QA runner deliberately keeps the password out of AVG_DATABASE_URL.
    # Leaving PASSWORD absent lets psycopg use its process-local PGPASSWORD.
    if parsed.password is not None:
        postgres_config["PASSWORD"] = unquote(parsed.password)
    DATABASES = {"default": postgres_config}
else:
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ.get("AVG_DB_PATH", BASE_DIR / "db.sqlite3")}
    }
AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("en", "English"), ("de", "Deutsch"), ("fa", "فارسی")]
TIME_ZONE = "Europe/Zurich"
USE_I18N = True
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("AVG_MEDIA_ROOT", BASE_DIR / "media"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/dashboard/login/"
# Do not set a parent cookie domain: manager sessions remain host-only for the
# panel hostname, instead of being sent to the public site.
SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_DOMAIN = None
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "https://avgvolley.ch,https://panel.avgvolley.ch")
SECURE_CONTENT_TYPE_NOSNIFF = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "False").lower() == "true"
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "0"))
X_FRAME_OPTIONS = "DENY"

# Without AVG_EMAIL_HOST, messages are printed to the console, not sent.
EMAIL_HOST = os.environ.get("AVG_EMAIL_HOST", "")
EMAIL_BACKEND = f"django.core.mail.backends.{'smtp' if EMAIL_HOST else 'console'}.EmailBackend"
EMAIL_PORT = int(os.environ.get("AVG_EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("AVG_EMAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("AVG_EMAIL_PASSWORD", "")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 5
# Who receives contact requests; empty means the address in the club profile.
CONTACT_RECIPIENTS = env_list("AVG_CONTACT_RECIPIENTS", "")
DEFAULT_FROM_EMAIL = os.environ.get("AVG_EMAIL_FROM", "AVG Volley <noreply@avgvolley.ch>")

# Issued by the club's Volley Manager; without it only dates and halls update.
SWISS_VOLLEY_KEY = os.environ.get("AVG_SWISS_VOLLEY_KEY", "")
# One-time links for a new password, made by a club administrator.
PASSWORD_RESET_TIMEOUT = 3 * 24 * 3600
# Managers sign in again after half a day.
SESSION_COOKIE_AGE = 12 * 3600
