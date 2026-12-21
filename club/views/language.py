from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponseRedirect
from django.views.decorators.http import require_POST

from ..middleware import LANGUAGE_CODES

ONE_YEAR = 365 * 24 * 60 * 60


def translated_path(target, language):
    """Same page in another language, always a path on this site.

    Repeated slashes and backslashes are collapsed: browsers read "//host" and
    "/\\host" as a link to another site.
    """
    requested = urlsplit(target)
    path = "/" + requested.path.replace("\\", "/").lstrip("/")
    first, _, rest = path.lstrip("/").partition("/")
    if first in LANGUAGE_CODES:
        path = "/" + rest.lstrip("/")
    if language != settings.LANGUAGE_CODE:
        path = f"/{language}{path}"
    return path + (f"?{requested.query}" if requested.query else "")


@require_POST
def switch_language(request):
    language = request.POST.get("language")
    if language not in LANGUAGE_CODES:
        language = settings.LANGUAGE_CODE
    response = HttpResponseRedirect(translated_path(request.POST.get("next") or "/", language))
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME, language, max_age=ONE_YEAR, samesite="Lax", secure=settings.SESSION_COOKIE_SECURE
    )
    return response
