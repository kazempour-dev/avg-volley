from django.conf import settings
from django.utils.functional import SimpleLazyObject
from django.utils.translation import get_language

from .models import ClubSettings
from .origins import public_origin
from .selectors import published_documents


def club(request):
    """The club profile, loaded only by templates that use it."""
    return {"club": SimpleLazyObject(lambda: ClubSettings.objects.first() or ClubSettings())}


def documents(request):
    """Published club documents by slug, for the footer and the forms."""
    return {"documents": SimpleLazyObject(published_documents)}


LOCALES = {"fr": "fr_CH", "en": "en_GB", "de": "de_CH", "fa": "fa_IR"}


def seo(request):
    """Canonical and alternate-language URLs, never pointing at the panel host."""
    path = request.path
    codes = [code for code, _ in settings.LANGUAGES]
    first, _, rest = path.lstrip("/").partition("/")
    if first in codes:
        path = "/" + rest
    origin = public_origin(request)

    def localized(code):
        return origin + (path if code == settings.LANGUAGE_CODE else f"/{code}{path}")

    return {"seo": {
        "origin": origin,
        "canonical": localized(get_language() or settings.LANGUAGE_CODE),
        "alternates": [(code, localized(code)) for code in codes],
        "default": localized(settings.LANGUAGE_CODE),
        "locale": LOCALES.get(get_language(), "fr_CH"),
    }}
