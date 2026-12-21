"""Locale behavior specific to AVG's public French default."""
from django.conf import settings
from django.utils import translation
from django.middleware.locale import LocaleMiddleware
from django.http import Http404
from django.shortcuts import redirect


class FrenchDefaultLocaleMiddleware(LocaleMiddleware):
    """Use French before a visitor chooses a language.

    Stock LocaleMiddleware honors Accept-Language for an unprefixed URL. AVG
    instead has an explicit French default; cookies and language paths still
    take precedence after a visitor uses the visible selector.
    """
    def process_request(self, request):
        response = super().process_request(request)
        prefix = request.path_info.lstrip("/").split("/", 1)[0]
        supported = {code for code, _ in settings.LANGUAGES}
        if not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) and prefix not in supported:
            translation.activate(settings.LANGUAGE_CODE)
            request.LANGUAGE_CODE = translation.get_language()
        return response


class HostSurfaceMiddleware:
    """Expose either the fan site or the private management surface per host."""
    panel_prefixes = ("dashboard/", "admin/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":", 1)[0].lower()
        path = request.path_info.lstrip("/")
        first, _, remaining = path.partition("/")
        if first in {code for code, _ in settings.LANGUAGES}:
            path = remaining
        is_private = path.startswith(self.panel_prefixes)
        if host in settings.PUBLIC_HOSTS and is_private:
            raise Http404("Management is available only on the panel host.")
        if path.startswith("media/media/"):
            raise Http404("Private media is served through an authorised route.")
        if host in settings.PANEL_HOSTS and not is_private and not path.startswith(("i18n/", "static/", "media/")):
            raise Http404("The public site is available only on the public host.")
        return self.get_response(request)


class PanelMfaMiddleware:
    """An authenticated account still needs a verified OTP on panel/admin."""
    allowed = ("/dashboard/login/", "/dashboard/logout/", "/dashboard/two-factor/", "/dashboard/recover/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":", 1)[0].lower()
        path = request.path_info
        first, separator, rest = path.lstrip("/").partition("/")
        if separator and first in {code for code, _ in settings.LANGUAGES}:
            path = "/" + rest
        private = path.startswith("/dashboard/") or path.startswith("/admin/")
        if host in settings.PANEL_HOSTS and private and not path.startswith(self.allowed):
            if request.user.is_authenticated and not request.user.is_verified():
                return redirect("dashboard-two-factor")
        return self.get_response(request)
