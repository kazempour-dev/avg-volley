"""What the panel can manage, declared once.

Adding an entry to RESOURCES gives a type its list, create, edit and delete
pages plus its menu item, with the right permissions.
"""
from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import Model, QuerySet
from django.forms import ModelForm
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _

from .forms import panel as forms
from .models import (
    Album,
    ClubDocument,
    ClubStory,
    ContactRequest,
    Honour,
    MediaAsset,
    Membership,
    MembershipApplication,
    Player,
    Season,
    SiteText,
    Sponsor,
    StaffMember,
    Standing,
    Team,
    TrainingSession,
    Venue,
)
from .permissions import ADMINISTRATORS, CLUB_MANAGERS, CONTENT_EDITORS, SPORT_EDITORS, has_role


@dataclass(frozen=True)
class Resource:
    slug: str
    model: type[Model]
    form: type[ModelForm]
    title: str
    add_label: str
    hint: str
    roles: frozenset
    summary: Callable  # one line of detail under the item's name
    queryset: Callable[[], QuerySet]
    public_flag: str | None = None  # boolean field deciding visibility
    personal: bool = False  # keep names out of the permanent history
    section: str = "content"  # key of SECTIONS
    search: tuple = ()  # model fields searched by the list page

    def audit_name(self, item):
        return f"#{item.pk}" if self.personal else str(item)

    @property
    def list_url(self):
        return reverse("dashboard-resource", kwargs={"kind": self.slug})


def _session_summary(session):
    # U+2066/U+2069 isolate the time range so it is not reversed in Persian.
    return f"{session.get_weekday_display()} \u2066{session.hours}\u2069 · {session.venue}"


def _document_summary(document):
    missing = document.missing
    return f"{_("To fill in")}: {", ".join(dict.fromkeys(missing))}" if missing else document.body_fr[:90]


def _application_summary(application):
    state = "" if application.handled else f"{_("New application")} · "
    return f"{state}{application.get_category_display()} · {date_format(application.created_at)}"


def _standing_summary(row):
    return f"{row.season} · {_("Points")}: {row.points}"


RESOURCES = {resource.slug: resource for resource in (
    Resource(
        "players", Player, forms.PlayerForm, _("Players"), _("Add player"),
        _("Name, photo and short text. Then add the player to a season under Roster."), SPORT_EDITORS,
        lambda player: player.get_show_as_display(), lambda: Player.objects.order_by("name"),
        section="team", search=("name",),
    ),
    Resource(
        "roster", Membership, forms.MembershipForm, _("Roster"), _("Add to roster"),
        _("Shirt number and position of each player, per season."), SPORT_EDITORS,
        lambda item: f"{item.position} · {item.team} · {item.season}",
        lambda: Membership.objects.select_related("player", "team", "season").order_by("-season__starts_on", "number"),
        section="team", search=("player__name", "position", "season__name"),
    ),
    Resource(
        "staff", StaffMember, forms.StaffMemberForm, _("Coaches and committee"), _("Add person"),
        _("Coaches appear on the team page, the committee on the club page."), SPORT_EDITORS,
        lambda person: person.get_role_display(), lambda: StaffMember.objects.all(), "is_public",
        section="team", search=("name",),
    ),
    Resource(
        "trainings", TrainingSession, forms.TrainingSessionForm, _("Training"), _("Add session"),
        _("Weekly sessions on the public timetable."), SPORT_EDITORS, _session_summary,
        lambda: TrainingSession.objects.select_related("venue"), "is_public",
        section="team", search=("title", "venue__name"),
    ),
    Resource(
        "standings", Standing, forms.StandingForm, _("League table"), _("Add team to table"),
        _("Filled in by Swiss Volley once the API key is set. Until then, copy it by hand."), SPORT_EDITORS,
        _standing_summary,
        lambda: Standing.objects.select_related("season", "team").order_by("-season__starts_on", "rank"),
        section="matches", search=("team__name", "season__name"),
    ),
    Resource(
        "teams", Team, forms.TeamForm, _("Teams"), _("Add team"), _("Our team and our opponents."), SPORT_EDITORS,
        lambda team: _("Our team") if team.is_avg else "", lambda: Team.objects.order_by("-is_avg", "name"),
        section="matches", search=("name",),
    ),
    Resource(
        "venues", Venue, forms.VenueForm, _("Venues"), _("Add venue"),
        _("Addresses and map links. Changes are public immediately."), SPORT_EDITORS,
        lambda venue: venue.address, lambda: Venue.objects.order_by("name"),
        section="matches", search=("name", "address"),
    ),
    Resource(
        "seasons", Season, forms.SeasonForm, _("Seasons"), _("Add season"),
        _("The current season decides which roster and statistics are shown."), SPORT_EDITORS,
        lambda season: _("Current season") if season.active else "", lambda: Season.objects.order_by("-starts_on"),
        section="matches", search=("name",),
    ),
    Resource(
        "stories", ClubStory, forms.ClubStoryForm, _("News"), _("Add story"),
        _("Match reports and club life."), CONTENT_EDITORS, lambda story: story.body[:90],
        lambda: ClubStory.objects.order_by("-pk"), "published",
        section="content", search=("title", "body"),
    ),
    Resource(
        "media", MediaAsset, forms.MediaAssetForm, _("Media"), _("Add file"),
        _("Photos and videos for a match or for the club gallery."), CONTENT_EDITORS,
        lambda asset: asset.match or _("Club gallery"),
        lambda: MediaAsset.objects.select_related("match__home_team", "match__away_team").order_by("-pk"), "is_public",
        section="content", search=("title", "caption_fr", "alt_text"),
    ),
    Resource(
        "albums", Album, forms.AlbumForm, _("Albums"), _("Add album"),
        _("Groups of photos on the gallery page."), CONTENT_EDITORS,
        lambda album: album.slug, lambda: Album.objects.all(),
        section="content", search=("title_fr",),
    ),
    Resource(
        "honours", Honour, forms.HonourForm, _("Honours"), _("Add achievement"),
        _("Trophies and rankings on the club page."), CONTENT_EDITORS,
        lambda honour: honour.text, lambda: Honour.objects.all(), "is_public",
        section="content", search=("text_fr", "year"),
    ),
    Resource(
        "sponsors", Sponsor, forms.SponsorForm, _("Partners"), _("Add partner"),
        _("Logos and links of the club's partners."), CONTENT_EDITORS, lambda sponsor: sponsor.website,
        lambda: Sponsor.objects.order_by("name"), "is_public",
        section="content", search=("name",),
    ),
    Resource(
        "texts", SiteText, forms.SiteTextForm, _("Site texts"), _("Add text"),
        _("Tagline, season summary, invitation and thanks, in four languages."), CONTENT_EDITORS,
        lambda item: item.text_fr, lambda: SiteText.objects.order_by("pk"),
        section="content", search=("text_fr",),
    ),
    Resource(
        "documents", ClubDocument, forms.ClubDocumentForm, _("Documents"), _("Add document"),
        _("Statutes, rules and legal pages. Fill in the [placeholders], then publish."), CLUB_MANAGERS,
        _document_summary, lambda: ClubDocument.objects.order_by("pk"), "published",
        section="club", search=("slug", "body_fr"),
    ),
    Resource(
        "applications", MembershipApplication, forms.MembershipApplicationPanelForm, _("Applications"),
        _("Add application"), _("Membership forms sent from the site. Personal data: delete what you no longer need."),
        CLUB_MANAGERS, _application_summary, lambda: MembershipApplication.objects.all(), personal=True,
        section="messages", search=("first_name", "last_name", "email"),
    ),
)}


SECTIONS = {
    "matches": _("Matches"), "team": _("Team"), "content": _("Content"), "messages": _("Messages"), "club": _("Club"),
}


@dataclass(frozen=True)
class Page:
    section: str
    title: str
    url: str
    roles: frozenset


def _pages():
    """Every page of the menu, in the order of the tabs."""
    before = [
        Page("matches", _("Matches"), reverse("dashboard-matches"), SPORT_EDITORS),
        Page("messages", _("Inbox"), reverse("dashboard-inbox"), SPORT_EDITORS),
        Page("club", _("Club profile"), reverse("dashboard-club-edit"), CONTENT_EDITORS),
    ]
    resources = [Page(item.section, item.title, item.list_url, item.roles) for item in RESOURCES.values()]
    after = [
        Page("club", _("Accounts"), reverse("dashboard-accounts"), ADMINISTRATORS),
        Page("club", _("Recent changes"), reverse("dashboard-history"), CLUB_MANAGERS),
    ]
    return before + resources + after


def open_items(user):
    """Messages and applications waiting for an answer that this user may see."""
    return {
        "requests": ContactRequest.objects.filter(handled=False).count() if has_role(user, SPORT_EDITORS) else 0,
        "applications": MembershipApplication.objects.filter(handled=False).count() if has_role(user, CLUB_MANAGERS) else 0,
    }


def menu(user, path):
    """The sections this user may open, and the tabs of the section on screen."""
    pages = [page for page in _pages() if has_role(user, page.roles)]
    here = next((page for page in pages if path.startswith(page.url)), None)
    waiting = sum(open_items(user).values())
    sections = []
    for key, title in SECTIONS.items():
        first = next((page for page in pages if page.section == key), None)
        if first:
            sections.append({
                "title": title, "url": first.url, "current": bool(here) and here.section == key,
                "count": waiting if key == "messages" else 0,
            })
    tabs = [{"title": page.title, "url": page.url, "current": page is here}
            for page in pages if here and page.section == here.section]
    return {"sections": sections, "tabs": tabs if len(tabs) > 1 else []}


ACTIONS = {
    "create": _("Added"), "update": _("Changed"), "delete": _("Deleted"), "draft": _("Draft saved"),
    "publish": _("Published"), "sync": _("Read from Swiss Volley"), "link": _("New access link"),
    "disable": _("Switched off"), "enable": _("Switched on"), "password": _("Password changed"),
    "codes": _("New recovery codes"), "recovered": _("Recovered with a code"),
    "two_factor_setup": _("Authenticator connected"),
}
SUBJECTS = {"match": _("Matches"), "score": _("Result"), "club": _("Club profile"), "account": _("Account")}


def describe(entry):
    """An audit entry in plain words, such as "Players · Added"."""
    subject, _dot, action = entry.action.partition(".")
    name = RESOURCES[subject].title if subject in RESOURCES else SUBJECTS.get(subject, subject)
    return f"{name} · {ACTIONS.get(action, action)}"
