"""Pages of the public fan site."""
from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from .. import selectors
from ..documents import render as render_markdown
from ..documents import title_of
from ..forms.public import ContactRequestForm, MembershipApplicationForm
from ..models import ClubDocument, ClubSettings, ContactRequest, Match
from ..origins import panel_url, public_url
from ..services.notifications import notify_application, notify_contact

CONTACT_LIMIT, CONTACT_WINDOW = 5, 60 * 60


def _introduction():
    return (ClubSettings.objects.first() or ClubSettings()).introduction(get_language())


def _club_structured_data(request):
    """schema.org data that tells search engines who the club is."""
    club = ClubSettings.objects.first() or ClubSettings()
    home = public_url(request, "/")
    logo = club.logo.url if club.logo else static("club/img/avg-logo.jpeg")
    team = {
        "@type": "SportsTeam", "@id": home + "#club", "name": club.name, "alternateName": club.short_name,
        "sport": "Volleyball", "url": home, "logo": public_url(request, logo),
        "description": _("Volleyball club in Geneva"),
        "address": {"@type": "PostalAddress", "addressLocality": "Genève", "addressCountry": "CH"},
        "memberOf": {"@type": "SportsOrganization", "name": "Swiss Volley Région Genève"},
    }
    if club.contact_email:
        team["email"] = club.contact_email
    if club.phone:
        team["telephone"] = club.phone
    links = [url for url in (club.facebook_url, club.instagram_url, club.swiss_volley_url) if url]
    if links:
        team["sameAs"] = links
    site = {"@type": "WebSite", "@id": home + "#website", "name": club.name, "alternateName": club.short_name,
            "url": home, "inLanguage": ["fr", "en", "de", "fa"], "publisher": {"@id": home + "#club"}}
    return {"@context": "https://schema.org", "@graph": [team, site]}


def home(request):
    season = selectors.current_season()
    return render(request, "club/public/home.html", {
        "structured_data": _club_structured_data(request),
        "intro": _introduction(),
        "next_match": selectors.next_match(),
        "results": selectors.finished_matches()[:3],
        "season": season,
        "photo": selectors.home_photo(),
        "standings": selectors.standings(season),
        "texts": selectors.site_texts(get_language()),
        "record": selectors.season_record(season),
        "training": selectors.next_training(),
        "squad": selectors.roster(season)[:4],
        "stories": selectors.published_stories()[:3],
        "sponsors": selectors.public_sponsors(),
    })


def match_list(request):
    season = selectors.current_season()
    return render(request, "club/public/match_list.html", {
        "upcoming": selectors.upcoming_matches(),
        "results": Paginator(selectors.finished_matches(), 20).get_page(request.GET.get("page")),
        "record": selectors.season_record(season),
        "feed_url": public_url(request, "/calendar.ics").replace("https://", "webcal://").replace("http://", "webcal://"),
    })


def standings(request):
    season = selectors.current_season()
    return render(request, "club/public/standings.html", {"season": season, "standings": selectors.standings(season)})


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
    return render(request, "club/public/players.html", {
        "season": season, "memberships": selectors.roster(season),
        "coaches": selectors.coaches(),
    })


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
        "intro": _introduction(), "texts": selectors.site_texts(get_language()),
        "gallery": selectors.club_gallery()[:6], "sponsors": selectors.public_sponsors(),
        "honours": selectors.honours(), "committee": selectors.committee(),
    })


def gallery(request):
    return render(request, "club/public/gallery.html", {
        "albums": selectors.albums(), "general": selectors.club_gallery().filter(album__isnull=True)[:60],
    })


def partners(request):
    return render(request, "club/public/partners.html", {
        "sponsors": selectors.public_sponsors(), "texts": selectors.site_texts(get_language()),
    })


def document(request, slug):
    item = get_object_or_404(ClubDocument, slug=slug, published=True)
    language, text = item.body(get_language())
    return render(request, "club/public/document.html", {
        "document": item, "title": title_of(text) or str(item), "body": render_markdown(text), "body_language": language,
    })


def _over_limit(request, purpose):
    # nginx always overwrites X-Real-IP, see deployment/avg-https.conf.
    address = request.headers.get("X-Real-IP") or request.META.get("REMOTE_ADDR", "")
    key = f"{purpose}:{address}"
    cache.add(key, 0, CONTACT_WINDOW)
    return cache.incr(key) > CONTACT_LIMIT


@require_http_methods(["GET", "POST"])
def contact(request):
    kind = request.GET.get("kind")
    initial = {"kind": kind} if kind in ContactRequest.Kind.values else {}
    form = ContactRequestForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        if not form.is_spam:
            if _over_limit(request, "contact"):
                form.add_error(None, _("Too many requests. Please try again in an hour or write to us by email."))
                return render(request, "club/public/contact.html", {"form": form}, status=429)
            notify_contact(form.save())
        messages.success(request, _("Thank you! We received your message and will reply by email."))
        return redirect("contact")
    return render(request, "club/public/contact.html", {"form": form})


@require_http_methods(["GET", "POST"])
def join(request):
    """Training times and the membership form, once its documents are public."""
    form = None
    if selectors.can_apply_online():
        form = MembershipApplicationForm(request.POST or None)
    status = 200
    if form and request.method == "POST" and form.is_valid():
        if form.is_spam or not _over_limit(request, "application"):
            if not form.is_spam:
                notify_application(form.save(), panel_url(request, "/dashboard/applications/"))
            messages.success(request, _("Thank you! We received your application and will reply by email."))
            return redirect("join")
        form.add_error(None, _("Too many requests. Please try again in an hour or write to us by email."))
        status = 429
    return render(request, "club/public/join.html", {
        "form": form, "sessions": selectors.public_trainings(), "next_training": selectors.next_training(),
        "texts": selectors.site_texts(get_language()),
    }, status=status)
