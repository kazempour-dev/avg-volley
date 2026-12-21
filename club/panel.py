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
from .permissions import ANY_MANAGER, CLUB_MANAGERS, CONTENT_EDITORS, SPORT_EDITORS, has_role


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
        "trainings", TrainingSession, forms.TrainingSessionForm, _("Training"), _("Add session"),
        _("Weekly sessions on the public timetable."), SPORT_EDITORS, _session_summary,
        lambda: TrainingSession.objects.select_related("venue"), "is_public",
    ),
    Resource(
        "players", Player, forms.PlayerForm, _("Players"), _("Add player"),
        _("Name, photo and short text. Then add the player to a season under Roster."), SPORT_EDITORS,
        lambda player: player.get_show_as_display(), lambda: Player.objects.order_by("name"),
    ),
    Resource(
        "staff", StaffMember, forms.StaffMemberForm, _("Coaches and committee"), _("Add person"),
        _("Coaches appear on the team page, the committee on the club page."), SPORT_EDITORS,
        lambda person: person.get_role_display(), lambda: StaffMember.objects.all(), "is_public",
    ),
    Resource(
        "roster", Membership, forms.MembershipForm, _("Roster"), _("Add to roster"),
        _("Shirt number and position of each player, per season."), SPORT_EDITORS,
        lambda item: f"{item.position} · {item.team} · {item.season}",
        lambda: Membership.objects.select_related("player", "team", "season").order_by("-season__starts_on", "number"),
    ),
    Resource(
        "seasons", Season, forms.SeasonForm, _("Seasons"), _("Add season"),
        _("The current season decides which roster and statistics are shown."), SPORT_EDITORS,
        lambda season: _("Current season") if season.active else "", lambda: Season.objects.order_by("-starts_on"),
    ),
    Resource(
        "standings", Standing, forms.StandingForm, _("League table"), _("Add team to table"),
        _("Copy the table from Swiss Volley, then set its date under Seasons."), SPORT_EDITORS,
        _standing_summary,
        lambda: Standing.objects.select_related("season", "team").order_by("-season__starts_on", "rank"),
    ),
    Resource(
        "teams", Team, forms.TeamForm, _("Teams"), _("Add team"), _("Our team and our opponents."), SPORT_EDITORS,
        lambda team: _("Our team") if team.is_avg else "", lambda: Team.objects.order_by("-is_avg", "name"),
    ),
    Resource(
        "venues", Venue, forms.VenueForm, _("Venues"), _("Add venue"),
        _("Addresses and map links. Changes are public immediately."), SPORT_EDITORS,
        lambda venue: venue.address, lambda: Venue.objects.order_by("name"),
    ),
    Resource(
        "stories", ClubStory, forms.ClubStoryForm, _("News"), _("Add story"),
        _("Match reports and club life."), CONTENT_EDITORS, lambda story: story.body[:90],
        lambda: ClubStory.objects.order_by("-pk"), "published",
    ),
    Resource(
        "media", MediaAsset, forms.MediaAssetForm, _("Media"), _("Add file"),
        _("Photos and videos for a match or for the club gallery."), CONTENT_EDITORS,
        lambda asset: asset.match or _("Club gallery"),
        lambda: MediaAsset.objects.select_related("match__home_team", "match__away_team").order_by("-pk"), "is_public",
    ),
    Resource(
        "albums", Album, forms.AlbumForm, _("Albums"), _("Add album"),
        _("Groups of photos on the gallery page."), CONTENT_EDITORS,
        lambda album: album.slug, lambda: Album.objects.all(),
    ),
    Resource(
        "honours", Honour, forms.HonourForm, _("Honours"), _("Add achievement"),
        _("Trophies and rankings on the club page."), CONTENT_EDITORS,
        lambda honour: honour.text, lambda: Honour.objects.all(), "is_public",
    ),
    Resource(
        "documents", ClubDocument, forms.ClubDocumentForm, _("Documents"), _("Add document"),
        _("Statutes, rules and legal pages. Fill in the [placeholders], then publish."), CLUB_MANAGERS,
        _document_summary, lambda: ClubDocument.objects.order_by("pk"), "published",
    ),
    Resource(
        "applications", MembershipApplication, forms.MembershipApplicationPanelForm, _("Applications"),
        _("Add application"), _("Membership forms sent from the site. Personal data: delete what you no longer need."),
        CLUB_MANAGERS, _application_summary, lambda: MembershipApplication.objects.all(), personal=True,
    ),
    Resource(
        "texts", SiteText, forms.SiteTextForm, _("Site texts"), _("Add text"),
        _("Tagline, season summary, invitation and thanks, in four languages."), CONTENT_EDITORS,
        lambda item: item.text_fr, lambda: SiteText.objects.order_by("pk"),
    ),
    Resource(
        "sponsors", Sponsor, forms.SponsorForm, _("Partners"), _("Add partner"),
        _("Logos and links of the club's partners."), CONTENT_EDITORS, lambda sponsor: sponsor.website,
        lambda: Sponsor.objects.order_by("name"), "is_public",
    ),
)}


def navigation(user):
    """Menu entries this user may open: (label, url)."""
    items = [(_("Overview"), reverse("dashboard"), ANY_MANAGER), (_("Matches"), reverse("dashboard-matches"), SPORT_EDITORS)]
    items += [(resource.title, resource.list_url, resource.roles) for resource in RESOURCES.values()]
    items += [
        (_("Club profile"), reverse("dashboard-club-edit"), CONTENT_EDITORS),
        (_("Inbox"), reverse("dashboard-inbox"), SPORT_EDITORS), (_("Guide"), reverse("dashboard-help"), ANY_MANAGER),
    ]
    return [(label, url) for label, url, roles in items if has_role(user, roles)]
