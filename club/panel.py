"""What the panel can manage, declared once.

Adding an entry to RESOURCES gives a type its list, create, edit and delete
pages plus its menu item, with the right permissions.
"""
from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import Model, QuerySet
from django.forms import ModelForm
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .forms import panel as forms
from .models import (
    ClubStory,
    MediaAsset,
    Membership,
    Player,
    Season,
    Sponsor,
    Team,
    TrainingSession,
    Venue,
)
from .permissions import ANY_MANAGER, CONTENT_EDITORS, SPORT_EDITORS, has_role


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

    @property
    def list_url(self):
        return reverse("dashboard-resource", kwargs={"kind": self.slug})


def _session_summary(session):
    # U+2066/U+2069 isolate the time range so it is not reversed in Persian.
    return f"{session.get_weekday_display()} \u2066{session.hours}\u2069 · {session.venue}"


RESOURCES = {resource.slug: resource for resource in (
    Resource(
        "trainings", TrainingSession, forms.TrainingSessionForm, _("Training"), _("Add session"),
        _("Weekly sessions on the public timetable."), SPORT_EDITORS, _session_summary,
        lambda: TrainingSession.objects.select_related("venue"), "is_public",
    ),
    Resource(
        "players", Player, forms.PlayerForm, _("Players"), _("Add player"),
        _("Name, photo and short text. Then add the player to a season under Roster."), SPORT_EDITORS,
        lambda player: player.bio, lambda: Player.objects.order_by("name"),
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
