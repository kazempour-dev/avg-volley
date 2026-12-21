"""The panel's guide, written once: shown in full on the guide page, as cards on
the overview and beside the form each topic is about."""
from dataclasses import dataclass

from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .permissions import ADMINISTRATORS, ANY_MANAGER, CLUB_MANAGERS, CONTENT_EDITORS, SPORT_EDITORS, has_role


@dataclass(frozen=True)
class Topic:
    slug: str
    title: str
    steps: tuple
    roles: frozenset
    route: tuple = ()  # URL name and arguments of the page where it is done
    pages: tuple = ()  # where the topic is offered as help
    quick: bool = False  # a card on the overview
    query: str = ""

    @property
    def url(self):
        return reverse(self.route[0], args=self.route[1:]) + self.query if self.route else ""


TOPICS = (
    Topic("result", _("Publish a result"), (
        _("Open Matches and choose Enter result."),
        _("Type the points of each set. The total is counted for you."),
        _("Check the preview and choose Publish result. Until then only managers see it."),
    ), SPORT_EDITORS, ("dashboard-matches",), ("score",), True, "?show=waiting"),
    Topic("match", _("Announce a match"), (
        _("Add the opponent under Teams and the hall under Venues if they are new."),
        _("Open Matches, choose New match and fill in the form."),
        _("With “Visible on the public site” ticked, it appears immediately."),
    ), SPORT_EDITORS, ("dashboard-create-match",), ("match-new", "teams", "venues"), True),
    Topic("news", _("Write a news story"), (
        _("Choose Add story and give it a title."),
        _("Write the text and add a cover image if you like."),
        _("Tick “Visible on the public site” and save. Without the tick it stays a draft."),
    ), CONTENT_EDITORS, ("dashboard-resource-new", "stories"), ("stories",), True),
    Topic("photos", _("Add photos"), (
        _("Ask everyone recognisable in the picture for permission."),
        _("Choose the file, an album and a short description."),
        _("Tick “Visible on the public site” and save. Without the tick it stays a draft."),
    ), CONTENT_EDITORS, ("dashboard-resource-new", "media"), ("media", "albums"), True),
    Topic("player", _("Add a player"), (
        _("Create the player with a photo under Players."),
        _("Choose how the name appears. Without the player's consent nothing is shown."),
        _("Give the player a number and position for the season under Roster."),
    ), SPORT_EDITORS, ("dashboard-resource-new", "players"), ("players", "roster"), True),
    Topic("messages", _("Answer a message"), (
        _("Open Messages and choose the email address to write your reply."),
        _("Choose Mark as answered. The message is deleted by itself after 12 months."),
    ), SPORT_EDITORS, ("dashboard-inbox",), ("inbox",), True),
    Topic("training", _("Change the training times"), (
        _("Open Training and edit a session, or choose Add session."),
        _("Set the day, the times and the hall, then save."),
    ), SPORT_EDITORS, ("dashboard-resource", "trainings"), ("trainings",)),
    Topic("postpone", _("Postpone or cancel a match"), (
        _("Open Matches and choose Edit beside the match."),
        _("Change the status and save. Subscribed calendars update by themselves."),
    ), SPORT_EDITORS, ("dashboard-matches",), ("match-edit",)),
    Topic("league", _("Results and table from Swiss Volley"), (
        _("The site asks Swiss Volley every half hour. The overview shows when it last worked."),
        _("With the club's API key, results and the league table arrive too. Without it, only dates and halls."),
        _("A result you enter yourself is kept, even if Swiss Volley has a different one. The overview then tells you."),
    ), SPORT_EDITORS, ("dashboard-matches",), ("matches", "standings")),
    Topic("season", _("New season"), (
        _("Create it under Seasons and tick Current season. Earlier rosters and numbers are kept."),
    ), SPORT_EDITORS, ("dashboard-resource", "seasons"), ("seasons",)),
    Topic("applications", _("Handle a membership application"), (
        _("Open Applications and check the details."),
        _("Tick Dealt with once the member is registered. Delete what you no longer need."),
    ), CLUB_MANAGERS, ("dashboard-resource", "applications"), ("applications",)),
    Topic("documents", _("Publish a document"), (
        _("Open the document and replace every [placeholder] in all languages."),
        _("Tick “Visible on the public site” and save. Without the tick it stays a draft."),
    ), CLUB_MANAGERS, ("dashboard-resource", "documents"), ("documents",)),
    Topic("accounts", _("Give someone access"), (
        _("Open Accounts, choose a username and a role."),
        _("Send the link to that person only. It works once and expires after three days."),
        _("The person chooses a password and connects an authenticator app. Nobody else ever knows the password."),
    ), ADMINISTRATORS, ("dashboard-accounts",), ("accounts",)),
    Topic("languages", _("Languages"), (
        _("Only French is required. Where a translation is missing, visitors read the French text."),
    ), ANY_MANAGER, (), ("texts", "honours", "club")),
    Topic("mistakes", _("Correct a mistake"), (
        _("Open the item again, change it and save. The site changes immediately."),
        _("To hide something without deleting it, remove the tick “Visible on the public site”."),
    ), ANY_MANAGER),
)


def topics(user):
    return [topic for topic in TOPICS if has_role(user, topic.roles)]


def topic_for(page):
    return next((topic for topic in TOPICS if page in topic.pages), None)
