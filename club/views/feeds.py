"""Non-HTML responses: calendars, posters, media files and crawler files."""
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.translation import get_language

from .. import selectors
from ..middleware import hostname
from ..models import MediaAsset
from ..origins import public_origin, public_url
from ..permissions import ANY_MANAGER, has_role
from ..services import calendar as calendar_service
from ..services.posters import render_poster

POSTER_KINDS = ("invitation", "result")


def _calendar_response(request, matches, filename):
    body = calendar_service.render(matches, lambda path: public_url(request, path))
    response = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}.ics"'
    return response


def match_calendar(request, slug):
    match = get_object_or_404(selectors.published_matches(), slug=slug)
    return _calendar_response(request, [match], f"avg-{match.slug}")


def season_calendar(request):
    """Subscribable feed: phones refresh it when a fixture changes."""
    return _calendar_response(request, selectors.published_matches(), "avg-matches")


def poster(request, slug, kind):
    match = get_object_or_404(selectors.published_matches(), slug=slug)
    if kind not in POSTER_KINDS or (kind == "result" and match.result is None):
        raise Http404
    language = get_language()
    # Everything printed on the poster is part of the key, so an edited team
    # or venue name produces a new image instead of a stale one.
    content = (match.pk, match.version, match.status, match.starts_at, match.home_team, match.away_team,
               match.venue.name, match.venue.address, match.published_revision_id, kind, language)
    key = "poster:" + hashlib.sha256("|".join(map(str, content)).encode()).hexdigest()
    image = cache.get_or_set(key, lambda: render_poster(match, kind, language), 24 * 60 * 60)
    response = HttpResponse(image, content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="{match.slug}-{kind}-{language}.png"'
    return response


def media_asset_file(request, pk):
    """Serve media after publication, or to a verified manager on the panel."""
    asset = get_object_or_404(MediaAsset.objects.select_related("revision"), pk=pk)
    is_editor = (
        hostname(request) in settings.PANEL_HOSTS and has_role(request.user, ANY_MANAGER) and request.user.is_verified()
    )
    if not (asset.is_visible or is_editor) or not asset.file:
        raise Http404
    try:
        handle = asset.file.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    # Unknown types are downloaded, never rendered, so HTML or SVG cannot run.
    inline = asset.content_type
    response = FileResponse(handle, as_attachment=inline is None, content_type=inline or "application/octet-stream")
    response["X-Content-Type-Options"] = "nosniff"
    return response


def sitemap(request):
    return render(request, "club/sitemap.xml", {
        "origin": public_origin(request), "matches": selectors.published_matches(),
        "stories": selectors.published_stories(),
        "pages": ("home", "match-list", "public-roster", "trainings", "story-list", "club", "contact",
                  "standings", "gallery", "partners", "join"),
        "documents": selectors.published_documents().values(),
        "languages": ("fr", "en", "de", "fa"),
    }, content_type="application/xml")


def robots(request):
    body = f"User-agent: *\nAllow: /\nSitemap: {public_url(request, '/sitemap.xml')}\n"
    return HttpResponse(body, content_type="text/plain")
