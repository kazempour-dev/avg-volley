"""Public canonical and alternate-language URLs, never pointing at panel host."""
from django.conf import settings
from django.utils.translation import get_language


def seo(request):
    path = request.path
    codes = {code for code, _ in settings.LANGUAGES}
    bits = path.lstrip("/").split("/", 1)
    if bits[0] in codes:
        path = "/" + (bits[1] if len(bits) > 1 else "")
    suffix = "" if request.get_port() in ("80", "443") else f":{request.get_port()}"
    origin = f"{request.scheme}://{settings.PUBLIC_HOSTS[0]}{suffix}"
    language = get_language() or settings.LANGUAGE_CODE
    canonical_path = path if language == settings.LANGUAGE_CODE else f"/{language}{path}"
    alternates = [(code, origin + (path if code == settings.LANGUAGE_CODE else f"/{code}{path}")) for code, _ in settings.LANGUAGES]
    return {"seo": {"canonical": origin + canonical_path, "alternates": alternates}}
