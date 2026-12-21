"""Read queries shared by views. Everything here is safe for the public site."""
from dataclasses import dataclass

from django.db.models import Q
from django.utils import timezone

from .models import ClubStory, Match, MediaAsset, Membership, Season, Sponsor, TrainingSession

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


def roster(season):
    if season is None:
        return Membership.objects.none()
    return (
        Membership.objects.filter(season=season, team__is_avg=True)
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


def club_gallery():
    """General club media, not tied to any match."""
    return MediaAsset.objects.filter(
        is_public=True, match__isnull=True, revision__isnull=True
    ).order_by("-uploaded_at")
