"""Locale default, host separation, panel MFA and security headers."""
from django.conf import settings
from django.http import Http404
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect
from django.utils import translation

LANGUAGE_CODES = frozenset(code for code, _ in settings.LANGUAGES)


def path_without_language(request):
    path = request.path_info
    first, separator, rest = path.lstrip("/").partition("/")
    return "/" + rest if separator and first in LANGUAGE_CODES else path


def hostname(request):
    return request.get_host().split(":", 1)[0].lower()


def is_private(path):
    return path.startswith(("/dashboard/", "/admin/"))


class FrenchDefaultLocaleMiddleware(LocaleMiddleware):
    """Use French before a visitor chooses a language.

    Stock LocaleMiddleware honours Accept-Language for an unprefixed URL. AVG
    has an explicit French default; cookies and language paths take precedence.
    """

    def process_request(self, request):
        response = super().process_request(request)
        prefix = request.path_info.lstrip("/").split("/", 1)[0]
        if not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) and prefix not in LANGUAGE_CODES:
            translation.activate(settings.LANGUAGE_CODE)
            request.LANGUAGE_CODE = translation.get_language()
        return response


class HostSurfaceMiddleware:
    """Expose either the fan site or the management surface, per host name."""

    shared_prefixes = ("/i18n/", "/static/", "/media/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host, path = hostname(request), path_without_language(request)
        if path.startswith("/media/media/"):
            raise Http404("Private media is served through an authorised route.")
        if host in settings.PUBLIC_HOSTS and is_private(path):
            raise Http404("Management is available only on the panel host.")
        if host not in settings.PANEL_HOSTS:
            return self.get_response(request)
        if path == "/":
            return redirect("/dashboard/")
        if not is_private(path) and not path.startswith(self.shared_prefixes):
            raise Http404("The public site is available only on the public host.")
        response = self.get_response(request)
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response


class PanelMfaMiddleware:
    """A signed-in account still needs a verified OTP, on every host."""

    allowed = (
        "/dashboard/login/", "/dashboard/logout/", "/dashboard/two-factor/", "/dashboard/recover/", "/dashboard/access/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = path_without_language(request)
        if is_private(path) and not path.startswith(self.allowed):
            if request.user.is_authenticated and not request.user.is_verified():
                return redirect("dashboard-two-factor")
        return self.get_response(request)


class ContentSecurityPolicyMiddleware:
    """Only our own scripts run, even if markup is ever injected."""

    policy = "; ".join((
        "default-src 'self'", "img-src 'self' data: blob:", "style-src 'self' 'unsafe-inline'", "script-src 'self'",
        "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
    ))

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.policy)
        return response
