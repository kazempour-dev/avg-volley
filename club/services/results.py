"""Score drafts and their publication, with optimistic locking."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from ..models import Match, MatchRevision, SetScore
from .audit import record

SETS_TO_WIN = 3


def validate_score_rows(rows):
    """Check [[home, away], ...] against the rules; return sets won per side."""
    if not 3 <= len(rows) <= 5:
        raise ValidationError(_("A completed volleyball match has three to five sets."))
    home_sets = away_sets = 0
    for number, (home, away) in enumerate(rows, 1):
        if SETS_TO_WIN in (home_sets, away_sets):
            raise ValidationError(_("The match ends as soon as one team has won three sets."))
        SetScore(number=number, home_score=home, away_score=away).full_clean(exclude=["match"])
        if home > away:
            home_sets += 1
        else:
            away_sets += 1
    if SETS_TO_WIN not in (home_sets, away_sets):
        raise ValidationError(_("One team must win three sets (3–0, 3–1 or 3–2)."))
    return home_sets, away_sets


def lock_match(pk, expected_version):
    """Lock the match row and refuse to work from a stale browser tab."""
    match = Match.objects.select_for_update().get(pk=pk)
    if match.version != expected_version:
        raise ValidationError(_("This match was changed by another manager. Reload the page and try again."))
    return match


@transaction.atomic
def create_revision(match, rows, user, expected_version):
    match = lock_match(match.pk, expected_version)
    home_sets, away_sets = validate_score_rows(rows)
    latest = match.revisions.order_by("-number").first()
    revision = MatchRevision.objects.create(
        match=match, number=latest.number + 1 if latest else 1, base_version=match.version,
        scores=rows, computed_home_sets=home_sets, computed_away_sets=away_sets, created_by=user,
    )
    match.version += 1
    match.save(update_fields=["version", "updated_at"])
    record(user, "score.draft", f"{match} {home_sets}-{away_sets}", match)
    return revision


@transaction.atomic
def publish_revision(revision, expected_version, user=None):
    match = lock_match(revision.match_id, expected_version)
    revision.is_published = True
    revision.save(update_fields=["is_published"])
    match.published_revision = revision
    match.published = True
    match.status = Match.Status.FINISHED
    match.version += 1
    match.save(update_fields=["published_revision", "published", "status", "version", "updated_at"])
    record(user, "score.publish", f"{match} {revision.computed_home_sets}-{revision.computed_away_sets}", match)
    return match
