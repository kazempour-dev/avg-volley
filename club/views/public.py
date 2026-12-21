"""Pages of the public fan site."""
from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from .. import selectors
from ..forms.public import ContactRequestForm
from ..models import ClubSettings, ContactRequest, Match
from ..origins import public_url
from ..services.notifications import notify_contact

CONTACT_LIMIT, CONTACT_WINDOW = 5, 60 * 60


def _introduction():
    return (ClubSettings.objects.first() or ClubSettings()).introduction(get_language())


def home(request):
    season = selectors.current_season()
    return render(request, "club/public/home.html", {
        "intro": _introduction(),
        "next_match": selectors.next_match(),
        "latest": selectors.finished_matches().first(),
        "record": selectors.season_record(season),
        "training": selectors.next_training(),
        "squad": selectors.roster(season)[:4],
        "stories": selectors.published_stories()[:3],
        "sponsors": selectors.public_sponsors(),
    })


def match_list(request):
    return render(request, "club/public/match_list.html", {
        "upcoming": selectors.upcoming_matches(),
        "results": Paginator(selectors.finished_matches(), 20).get_page(request.GET.get("page")),
        "record": selectors.season_record(selectors.current_season()),
        "feed_url": public_url(request, "/calendar.ics").replace("https://", "webcal://").replace("http://", "webcal://"),
    })


def _structured_data(request, match):
    status = {
        Match.Status.CANCELLED: "EventCancelled", Match.Status.POSTPONED: "EventPostponed",
    }.get(match.status, "EventScheduled")
    return {
        "@context": "https://schema.org", "@type": "SportsEvent", "sport": "Volleyball", "name": str(match),
        "startDate": match.starts_at.isoformat(), "endDate": match.ends_at.isoformat(),
        "eventStatus": f"https://schema.org/{status}", "url": public_url(request, match.get_absolute_url()),
        "homeTeam": {"@type": "SportsTeam", "name": match.home_team.name},
        "awayTeam": {"@type": "SportsTeam", "name": match.away_team.name},
        "location": {"@type": "Place", "name": match.venue.name, "address": match.venue.address},
    }


def match_detail(request, slug):
    match = get_object_or_404(selectors.published_matches(), slug=slug)
    return render(request, "club/public/match_detail.html", {
        "match": match, "assets": selectors.match_media(match), "structured_data": _structured_data(request, match),
        "poster_kind": "result" if match.result else "invitation",
    })


def players(request):
    season = selectors.current_season()
    return render(request, "club/public/players.html", {"season": season, "memberships": selectors.roster(season)})


def trainings(request):
    return render(request, "club/public/trainings.html", {
        "sessions": selectors.public_trainings(), "next_training": selectors.next_training(),
    })


def story_list(request):
    page = Paginator(selectors.published_stories(), 12).get_page(request.GET.get("page"))
    return render(request, "club/public/story_list.html", {"stories": page})


def story_detail(request, pk):
    return render(request, "club/public/story_detail.html", {
        "story": get_object_or_404(selectors.published_stories(), pk=pk),
    })


def club(request):
    return render(request, "club/public/club.html", {
        "intro": _introduction(), "gallery": selectors.club_gallery()[:24], "sponsors": selectors.public_sponsors(),
    })


def _over_contact_limit(request):
    # nginx always overwrites X-Real-IP, see deployment/avg-https.conf.
    address = request.headers.get("X-Real-IP") or request.META.get("REMOTE_ADDR", "")
    key = f"contact:{address}"
    cache.add(key, 0, CONTACT_WINDOW)
    return cache.incr(key) > CONTACT_LIMIT


@require_http_methods(["GET", "POST"])
def contact(request):
    kind = request.GET.get("kind")
    initial = {"kind": kind} if kind in ContactRequest.Kind.values else {}
    form = ContactRequestForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        if not form.is_spam:
            if _over_contact_limit(request):
                form.add_error(None, _("Too many requests. Please try again in an hour or write to us by email."))
                return render(request, "club/public/contact.html", {"form": form}, status=429)
            notify_contact(form.save())
        messages.success(request, _("Thank you! We received your message and will reply by email."))
        return redirect("contact")
    return render(request, "club/public/contact.html", {"form": form})
