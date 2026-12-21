"""Read queries shared by views. Everything here is safe for the public site."""
from dataclasses import dataclass

from django.db.models import Prefetch, Q
from django.utils import timezone

from .models import (
    Album,
    ClubDocument,
    ClubStory,
    Honour,
    Match,
    MediaAsset,
    Membership,
    Player,
    Season,
    SiteText,
    Sponsor,
    StaffMember,
    TrainingSession,
)

FORM_LENGTH = 5


def published_matches():
    return (
        Match.objects.filter(published=True)
        .select_related("home_team", "away_team", "venue", "published_revision")
        .prefetch_related("sets")
    )


def next_match():
    """The match being played now, else the nearest one still on schedule."""
    return published_matches().filter(
        status=Match.Status.SCHEDULED, starts_at__gt=timezone.now() - Match.DURATION
    ).first()


def upcoming_matches():
    """Fixtures still ahead, including postponed and cancelled ones."""
    return published_matches().exclude(status=Match.Status.FINISHED).filter(starts_at__gt=timezone.now() - Match.DURATION)


def finished_matches():
    return published_matches().filter(status=Match.Status.FINISHED).order_by("-starts_at")


def current_season():
    return Season.objects.filter(active=True).first() or Season.objects.order_by("-starts_on").first()


@dataclass(frozen=True)
class SeasonRecord:
    wins: int
    losses: int
    form: list  # most recent last


def season_record(season):
    """Wins and losses of the club inside a season, or None without results."""
    if season is None:
        return None
    matches = finished_matches().filter(starts_at__date__gte=season.starts_on, starts_at__date__lte=season.ends_on)
    decided = [match for match in matches if match.avg_won is not None]
    if not decided:
        return None
    wins = sum(match.avg_won for match in decided)
    return SeasonRecord(wins, len(decided) - wins, decided[:FORM_LENGTH][::-1])


def standings(season):
    return season.standings.select_related("team") if season else []


def site_texts(language):
    """The club's short texts by key, without a season summary older than the latest result."""
    items = {item.key: item for item in SiteText.objects.all()}
    summary, latest = items.get(SiteText.Key.SEASON_SUMMARY), finished_matches().first()
    if summary and latest and timezone.localdate(latest.starts_at) > summary.updated_on:
        del items[summary.key]
    return {key: item.text(language) for key, item in items.items()}


def roster(season):
    """Players who agreed to appear on the site."""
    if season is None:
        return Membership.objects.none()
    return (
        Membership.objects.filter(season=season, team__is_avg=True)
        .exclude(player__show_as=Player.ShowAs.HIDDEN)
        .select_related("player", "team").order_by("team__name", "number")
    )


def public_trainings():
    return TrainingSession.objects.filter(is_public=True).select_related("venue")


def next_training():
    sessions = [(session.next_occurrence(), session) for session in public_trainings()]
    if not sessions:
        return None
    starts, session = min(sessions, key=lambda pair: pair[0])
    return {"session": session, "starts": starts}


def published_stories():
    return ClubStory.objects.filter(published=True)


def public_sponsors():
    return Sponsor.objects.filter(is_public=True).order_by("name")


def match_media(match):
    """Public media of this match only, plus media tied to its live revision."""
    linked = Q(match=match, revision__isnull=True)
    if match.published_revision_id:
        linked |= Q(revision=match.published_revision_id, revision__is_published=True)
    return MediaAsset.objects.filter(linked, is_public=True).order_by("uploaded_at")


def coaches():
    return StaffMember.objects.filter(is_public=True, role__in=StaffMember.COACHING)


def committee():
    return StaffMember.objects.filter(is_public=True).exclude(role__in=StaffMember.COACHING)


def honours():
    return Honour.objects.filter(is_public=True)


def _visible_media():
    return MediaAsset.objects.filter(Q(revision__isnull=True) | Q(revision__is_published=True), is_public=True)


def albums():
    """Albums with at least one public photo, as `album.photos`."""
    photos = _visible_media().order_by("-taken_on", "-uploaded_at")
    found = Album.objects.prefetch_related(Prefetch("assets", queryset=photos, to_attr="photos"))
    return [album for album in found if album.photos]


def home_photo():
    return _visible_media().filter(on_home=True, width__isnull=False).order_by("-pk").first()


def published_documents():
    """Published documents by slug, without their long texts."""
    fields = [f"body_{code}" for code in ("fr", "en", "de", "fa")]
    return {document.slug: document for document in ClubDocument.objects.filter(published=True).defer(*fields)}


def can_apply_online():
    """Nobody can accept rules that are not published."""
    return set(ClubDocument.NEEDED_TO_JOIN) <= set(published_documents())


def club_gallery():
    """General club media, not tied to any match."""
    return MediaAsset.objects.filter(
        is_public=True, match__isnull=True, revision__isnull=True
    ).order_by("-uploaded_at")
